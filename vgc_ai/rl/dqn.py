"""Agente DQN (Double DQN) com máscara de ações, em numpy."""
import json

import numpy as np

from vgc_ai.rl.nn import MLP, Adam
from vgc_ai.rl.replay import ReplayBuffer


class DQNAgent:
    def __init__(self, obs_size, action_size, *, hidden=(256, 128), lr=5e-4, gamma=0.99, batch_size=64,
                 buffer_size=20000, min_buffer=1000, target_every=500, eps_start=1.0, eps_end=0.05,
                 eps_decay_steps=20000, double=True, grad_clip=10.0, demo_ratio=0.25, margin=0.8,
                 margin_weight=1.0, demo_capacity=20000, seed=0):
        self.cfg = dict(obs_size=obs_size, action_size=action_size, hidden=list(hidden), lr=lr, gamma=gamma,
                        batch_size=batch_size, buffer_size=buffer_size, min_buffer=min_buffer,
                        target_every=target_every, eps_start=eps_start, eps_end=eps_end,
                        eps_decay_steps=eps_decay_steps, double=double, grad_clip=grad_clip, demo_ratio=demo_ratio,
                        margin=margin, margin_weight=margin_weight, demo_capacity=demo_capacity, seed=seed)
        self.obs_size, self.action_size = obs_size, action_size
        self.gamma, self.batch_size, self.min_buffer = gamma, batch_size, min_buffer
        self.target_every, self.double = target_every, double
        self.eps_start, self.eps_end, self.eps_decay_steps = eps_start, eps_end, eps_decay_steps
        self.rng = np.random.default_rng(seed)
        sizes = (obs_size, *hidden, action_size)
        self.online = MLP(sizes, self.rng)
        self.target = MLP(sizes, self.rng)
        self.target.copy_from(self.online)
        self.opt = Adam(self.online.params(), lr=lr, clip=grad_clip)
        self.buffer = ReplayBuffer(buffer_size, obs_size, action_size)
        self.demo = ReplayBuffer(demo_capacity, obs_size, action_size)     # demonstrações (heurística)
        self.demo_ratio, self.margin, self.margin_weight = demo_ratio, margin, margin_weight
        self.act_steps = 0          # decisões tomadas (conta para a exploração)
        self.learn_steps = 0

    # ------------------------------------------------------------------ política
    @property
    def epsilon(self):
        frac = min(1.0, self.act_steps / max(1, self.eps_decay_steps))
        return self.eps_start + (self.eps_end - self.eps_start) * frac

    def q_values(self, obs):
        return self.online.forward(np.asarray(obs, dtype=np.float32)[None, :])[0]

    def act(self, obs, mask, greedy=False):
        """Índice de uma ação legal (`mask` 0/1): ε-gulosa, ou gulosa com `greedy=True`."""
        legal = np.flatnonzero(np.asarray(mask))
        if legal.size == 0:
            raise ValueError("máscara sem ações legais")
        if not greedy:
            explore = self.rng.random() < self.epsilon
            self.act_steps += 1
            if explore:
                return int(self.rng.choice(legal))
        q = self.q_values(obs)
        return int(legal[np.argmax(q[legal])])

    # ----------------------------------------------------------------- aprendizado
    def remember(self, obs, mask, action, reward, next_obs, next_mask, done):
        self.buffer.add(obs, mask, action, reward, next_obs, next_mask, done)

    def add_demo(self, obs, mask, action, reward, next_obs, next_mask, done):
        """Transição de um especialista (a heurística): entra no buffer de demonstrações."""
        self.demo.add(obs, mask, action, reward, next_obs, next_mask, done)

    def ready(self):
        return len(self.buffer) + len(self.demo) >= max(self.min_buffer, self.batch_size)

    def targets(self, reward, next_obs, next_mask, done):
        """Alvo de Bellman (Double DQN): ação escolhida pela rede online, valor da rede alvo."""
        q_target = self.target.forward(next_obs)
        if self.double:
            q_online = np.where(next_mask, self.online.forward(next_obs), -np.inf)
            best = q_online.argmax(axis=1)
            value = q_target[np.arange(len(best)), best]
        else:
            value = np.where(next_mask, q_target, -np.inf).max(axis=1)
        value = np.where(next_mask.any(axis=1), value, 0.0)          # estado terminal: sem ações
        return reward + self.gamma * (1.0 - done) * value

    def _sample(self, n_demo=None):
        """Lote misto: `demo_ratio` do lote vem das demonstrações (se houver)."""
        if n_demo is None:
            n_demo = int(self.batch_size * self.demo_ratio) if len(self.demo) else 0
        n_demo = min(n_demo, self.batch_size) if len(self.demo) else 0
        n_agent = self.batch_size - n_demo if len(self.buffer) else 0
        if n_agent == 0:
            n_demo = self.batch_size
        parts = []
        if n_demo:
            parts.append((self.demo.sample(n_demo, self.rng), np.ones(n_demo, dtype=bool)))
        if n_agent:
            parts.append((self.buffer.sample(n_agent, self.rng), np.zeros(n_agent, dtype=bool)))
        cols = [np.concatenate([p[0][k] for p in parts]) for k in range(7)]
        return cols, np.concatenate([p[1] for p in parts])

    def learn(self):
        """Um passo de gradiente (TD + margem nas demonstrações); None se ainda não há dados."""
        if not self.ready():
            return None
        cols, is_demo = self._sample()
        return self.learn_on(*cols, is_demo=is_demo)

    def pretrain(self, steps):
        """Treina só com as demonstrações (TD + margem): arranque a partir da heurística."""
        losses = []
        for _ in range(steps):
            cols, is_demo = self._sample(self.batch_size)
            losses.append(self.learn_on(*cols, is_demo=is_demo))
        return losses

    def learn_on(self, obs, mask, act, rew, next_obs, next_mask, done, is_demo=None):
        target = self.targets(rew, next_obs, next_mask, done)
        q, cache = self.online.forward(obs, keep=True)
        n = len(act)
        rows = np.arange(n)
        td = q[rows, act] - target
        loss = float(np.where(np.abs(td) <= 1.0, 0.5 * td ** 2, np.abs(td) - 0.5).mean())   # Huber
        dq = np.zeros_like(q)
        dq[rows, act] = np.clip(td, -1.0, 1.0) / n
        if is_demo is not None and is_demo.any() and self.margin_weight:
            d = np.flatnonzero(is_demo)
            aug = np.where(mask[d], q[d] + self.margin, -np.inf)       # margem grande: Q(a) + l(a_E, a)
            aug[np.arange(len(d)), act[d]] -= self.margin               # a ação do especialista não leva margem
            worst = aug.argmax(axis=1)
            gap = aug[np.arange(len(d)), worst] - q[d, act[d]]
            loss += self.margin_weight * float(gap.mean())
            wrong = worst != act[d]
            scale = self.margin_weight / n
            np.add.at(dq, (d[wrong], worst[wrong]), scale)
            np.add.at(dq, (d[wrong], act[d][wrong]), -scale)
        self.opt.step(self.online.backward(cache, dq))
        self.learn_steps += 1
        if self.learn_steps % self.target_every == 0:
            self.target.copy_from(self.online)
        return loss

    # --------------------------------------------------------------- persistência
    def save(self, path):
        arrays = {f"p{i}": p for i, p in enumerate(self.online.params())}
        np.savez(path, cfg=np.array(json.dumps(self.cfg)), act_steps=self.act_steps, **arrays)

    @classmethod
    def load(cls, path):
        data = np.load(path, allow_pickle=False)
        cfg = json.loads(str(data["cfg"]))
        agent = cls(cfg.pop("obs_size"), cfg.pop("action_size"), **cfg)
        for i, p in enumerate(agent.online.params()):
            p[...] = data[f"p{i}"]
        agent.target.copy_from(agent.online)
        agent.act_steps = int(data["act_steps"])
        return agent
