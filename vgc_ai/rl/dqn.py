"""Agente DQN (Double DQN) com máscara de ações, em numpy."""
import copy
import json

import numpy as np

from vgc_ai.rl.nn import MLP, Adam
from vgc_ai.rl.replay import LabelBuffer, ReplayBuffer


class FrozenAgent:
    """Cópia congelada da rede online, só para jogar (gulosa): serve de adversário no self-play.
    Não tem buffers nem otimizador, então é leve; treinar o agente depois não a altera."""

    def __init__(self, net):
        self.net = net

    def act(self, obs, mask, greedy=True):
        legal = np.flatnonzero(np.asarray(mask))
        if legal.size == 0:
            raise ValueError("máscara sem ações legais")
        q = self.net.forward(np.asarray(obs, dtype=np.float32)[None, :])[0]
        return int(legal[np.argmax(q[legal])])

    def greedy_actions(self, obs, mask):
        """Ação gulosa de cada linha de um lote (estados sem ações legais devolvem 0)."""
        return np.where(mask, self.net.forward(obs), -np.inf).argmax(axis=1)


class DQNAgent:
    def __init__(self, obs_size, action_size, *, hidden=(256, 128), lr=5e-4, gamma=0.99, batch_size=64,
                 buffer_size=20000, min_buffer=1000, target_every=500, eps_start=1.0, eps_end=0.05,
                 eps_decay_steps=20000, double=True, grad_clip=10.0, demo_ratio=0.25, margin=0.8,
                 margin_weight=1.0, demo_capacity=20000, label_capacity=60000, seed=0):
        self.cfg = dict(obs_size=obs_size, action_size=action_size, hidden=list(hidden), lr=lr, gamma=gamma,
                        batch_size=batch_size, buffer_size=buffer_size, min_buffer=min_buffer,
                        target_every=target_every, eps_start=eps_start, eps_end=eps_end,
                        eps_decay_steps=eps_decay_steps, double=double, grad_clip=grad_clip, demo_ratio=demo_ratio,
                        margin=margin, margin_weight=margin_weight, demo_capacity=demo_capacity,
                        label_capacity=label_capacity, seed=seed)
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
        self.labels = LabelBuffer(label_capacity, obs_size, action_size)   # rótulos do DAgger (só obs/máscara/ação)
        self.demo_ratio, self.margin, self.margin_weight = demo_ratio, margin, margin_weight
        self.expert_scale = 1.0        # 1 = peso cheio do especialista; cai para 0 no reforço (veja `set_expert_scale`)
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

    def add_label(self, obs, mask, action):
        """Rótulo do especialista para um estado visitado pelo agente (DAgger): a ação que a heurística
        teria escolhido ali. Sem recompensa nem próximo estado, entra só na perda de margem."""
        self.labels.add(obs, mask, action)

    def n_expert(self):
        return len(self.demo) + len(self.labels)

    def ready(self):
        return len(self.buffer) + self.n_expert() >= max(self.min_buffer, self.batch_size)

    def set_expert_scale(self, scale):
        """Peso do especialista (0 a 1): multiplica a fração de demonstrações no lote e o peso da margem.
        Reduzi-lo aos poucos tira o apoio da heurística conforme o reforço assume."""
        self.expert_scale = float(min(1.0, max(0.0, scale)))

    def targets(self, reward, next_obs, next_mask, done, policy=None):
        """Alvo de Bellman. Padrão (Double DQN): ação escolhida pela rede online, valor da rede alvo.
        Com `policy` (um `FrozenAgent`) é avaliação de política: a ação seguinte é a da `policy`."""
        q_target = self.target.forward(next_obs)
        if policy is not None:
            best = policy.greedy_actions(next_obs, next_mask)
            value = q_target[np.arange(len(best)), best]
        elif self.double:
            q_online = np.where(next_mask, self.online.forward(next_obs), -np.inf)
            best = q_online.argmax(axis=1)
            value = q_target[np.arange(len(best)), best]
        else:
            value = np.where(next_mask, q_target, -np.inf).max(axis=1)
        value = np.where(next_mask.any(axis=1), value, 0.0)          # estado terminal: sem ações
        return reward + self.gamma * (1.0 - done) * value

    def _expert_parts(self, n):
        """`n` amostras do especialista: demonstrações completas e rótulos do DAgger, na proporção em
        que cada buffer tem dados. Devolve [(colunas, máscara TD)]; rótulos têm máscara TD 0."""
        n_demo_buf, n_lab_buf = len(self.demo), len(self.labels)
        n_lab = int(round(n * n_lab_buf / (n_demo_buf + n_lab_buf))) if n_lab_buf else 0
        if not n_demo_buf:
            n_lab = n
        n_dem = n - n_lab
        parts = []
        if n_dem:
            parts.append((self.demo.sample(n_dem, self.rng), np.ones(n_dem, dtype=np.float32)))
        if n_lab:
            obs, mask, act = self.labels.sample(n_lab, self.rng)
            cols = (obs, mask, act, np.zeros(n_lab, dtype=np.float32), np.zeros_like(obs),
                    np.zeros_like(mask), np.ones(n_lab, dtype=np.float32))
            parts.append((cols, np.zeros(n_lab, dtype=np.float32)))
        return parts

    def _sample(self, n_demo=None, with_td=False):
        """Lote misto: `demo_ratio` do lote vem do especialista (demonstrações e rótulos, se houver).
        Devolve (colunas, é_especialista) ou, com `with_td=True`, (colunas, é_especialista, máscara TD)."""
        has_expert = self.n_expert() > 0
        if n_demo is None:
            n_demo = int(self.batch_size * self.demo_ratio * self.expert_scale) if has_expert else 0
        n_demo = min(n_demo, self.batch_size) if has_expert else 0
        n_agent = self.batch_size - n_demo if len(self.buffer) else 0
        if n_agent == 0:
            n_demo = self.batch_size
        parts = []
        if n_demo:
            parts += [(cols, td, True) for cols, td in self._expert_parts(n_demo)]
        if n_agent:
            parts.append((self.buffer.sample(n_agent, self.rng), np.ones(n_agent, dtype=np.float32), False))
        cols = [np.concatenate([p[0][k] for p in parts]) for k in range(7)]
        is_demo = np.concatenate([np.full(len(p[1]), p[2], dtype=bool) for p in parts])
        td = np.concatenate([p[1] for p in parts])
        return (cols, is_demo, td) if with_td else (cols, is_demo)

    def learn(self):
        """Um passo de gradiente (TD + margem nas demonstrações); None se ainda não há dados."""
        if not self.ready():
            return None
        cols, is_demo, td = self._sample(with_td=True)
        return self.learn_on(*cols, is_demo=is_demo, td_mask=td)

    def pretrain(self, steps):
        """Treina só com o especialista (demonstrações e rótulos do DAgger; TD + margem)."""
        losses = []
        for _ in range(steps):
            cols, is_demo, td = self._sample(self.batch_size, with_td=True)
            losses.append(self.learn_on(*cols, is_demo=is_demo, td_mask=td))
        return losses

    def warmup(self, steps, policy):
        """Aquece o crítico: treina Q para **avaliar** a política `policy` (o clone), sem mudá-la.

        Usa só `self.buffer`, que deve conter transições de episódios jogados de forma gulosa pela
        própria `policy` (`collect_greedy`): o alvo é `R + g^n * Q_alvo(s', policy(s'))` e a margem
        mantém a ação tomada (a da `policy`) acima das outras, então a ordem das ações não muda; só a
        escala dos valores Q passa a refletir retornos. Devolve a perda de cada passo."""
        if len(self.buffer) < self.batch_size:
            raise ValueError("buffer sem transições suficientes para o aquecimento")
        losses = []
        for _ in range(steps):
            cols = self.buffer.sample(self.batch_size, self.rng)
            losses.append(self.learn_on(*cols, is_demo=np.ones(self.batch_size, dtype=bool), policy=policy))
        return losses

    def learn_on(self, obs, mask, act, rew, next_obs, next_mask, done, is_demo=None, td_mask=None, policy=None):
        target = self.targets(rew, next_obs, next_mask, done, policy=policy)
        q, cache = self.online.forward(obs, keep=True)
        n = len(act)
        rows = np.arange(n)
        td = q[rows, act] - target
        weight = np.ones(n, dtype=np.float32) if td_mask is None else np.asarray(td_mask, dtype=np.float32)
        loss = float((weight * np.where(np.abs(td) <= 1.0, 0.5 * td ** 2, np.abs(td) - 0.5)).mean())   # Huber
        dq = np.zeros_like(q)
        dq[rows, act] = weight * np.clip(td, -1.0, 1.0) / n
        margin_weight = self.margin_weight * self.expert_scale
        if is_demo is not None and is_demo.any() and margin_weight:
            d = np.flatnonzero(is_demo)
            aug = np.where(mask[d], q[d] + self.margin, -np.inf)       # margem grande: Q(a) + l(a_E, a)
            aug[np.arange(len(d)), act[d]] -= self.margin               # a ação do especialista não leva margem
            worst = aug.argmax(axis=1)
            gap = aug[np.arange(len(d)), worst] - q[d, act[d]]
            loss += margin_weight * float(gap.mean())
            wrong = worst != act[d]
            scale = margin_weight / n
            np.add.at(dq, (d[wrong], worst[wrong]), scale)
            np.add.at(dq, (d[wrong], act[d][wrong]), -scale)
        self.opt.step(self.online.backward(cache, dq))
        self.learn_steps += 1
        if self.learn_steps % self.target_every == 0:
            self.target.copy_from(self.online)
        return loss

    def snapshot(self):
        """`FrozenAgent` com os pesos atuais."""
        return FrozenAgent(copy.deepcopy(self.online))

    # ------------------------------------------------------------------- pesos
    def get_weights(self):
        """Cópia dos pesos da rede online (para guardar um checkpoint em memória)."""
        return [p.copy() for p in self.online.params()]

    def set_weights(self, weights):
        """Restaura pesos de `get_weights` (rede online e rede alvo)."""
        for p, w in zip(self.online.params(), weights):
            p[...] = w
        self.target.copy_from(self.online)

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
