"""Laço de treino e avaliação do agente DQN."""
import math
import random

from vgc_ai.rl.env import BattleEnv
from vgc_ai.rl.replay import NStepAccumulator

# Faixas de sementes das partidas de avaliação. Ficam longe das sementes de treino (episódios 0..,
# demonstrações 500.000.., DAgger 700.000..) porque a semente também define os times: semente igual
# = times iguais aos do treino (vazamento). VALID escolhe o checkpoint; EVAL dá o número final, numa
# amostra que não participou da escolha (escolher o melhor e reportar na mesma amostra infla o resultado).
VALID_SEED = 900_000_000
EVAL_SEED = 700_000_000


def wilson_interval(wins, n, z=1.96):
    """(taxa, mínimo, máximo): intervalo de Wilson (95% por padrão) para `wins` vitórias em `n` partidas."""
    if n <= 0:
        return 0.0, 0.0, 1.0
    p = wins / n
    denom = 1 + z * z / n
    center = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return p, max(0.0, center - half), min(1.0, center + half)


def describe_tally(tally):
    """Texto de um resultado de `evaluate`: '44/200 (22%, IC95% 17%–28%)', com empates/sem fim se houver."""
    n = tally["matches"]
    rate, lo, hi = wilson_interval(tally["a"], n)
    text = f"{tally['a']}/{n} ({rate:.0%}, IC95% {lo:.0%}–{hi:.0%})"
    extra = [f"{tally[k]} {name}" for k, name in (("draws", "empates"), ("unfinished", "sem fim")) if tally.get(k)]
    return text + (f" [{', '.join(extra)}]" if extra else "")


class BestModel:
    """Guarda em memória os pesos do melhor checkpoint (maior pontuação de validação; empate fica com o mais antigo)."""

    def __init__(self):
        self.score = None
        self.label = None
        self.weights = None

    def consider(self, agent, score, label):
        """Guarda o agente atual se `score` supera o melhor até aqui. True se guardou."""
        if self.score is not None and score <= self.score:
            return False
        self.score, self.label, self.weights = score, label, agent.get_weights()
        return True

    def restore(self, agent):
        if self.weights is None:
            raise ValueError("nenhum checkpoint guardado")
        agent.set_weights(self.weights)


def train(agent, env, episodes, *, seed=0, train_every=4, log_every=100, on_log=None, on_episode=None, n_step=1):
    """Treina `episodes` episódios; devolve o histórico (retorno e vitória de cada um).
    `on_episode(n)` é chamado ao fim de cada episódio (n = 1, 2, ...), por exemplo para validar.
    Com `n_step > 1` o agente aprende com retornos de n passos (`NStepAccumulator`): a recompensa
    esparsa do fim do jogo chega mais rápido aos estados anteriores."""
    returns, wins, losses = [], [], []
    for ep in range(episodes):
        obs, mask = env.reset(seed=seed + ep)
        done, total, steps = False, 0.0, 0
        acc = NStepAccumulator(n_step, agent.gamma) if n_step > 1 else None
        while not done:
            action = agent.act(obs, mask)
            next_obs, next_mask, reward, done, info = env.step(action)
            if acc is None:
                agent.remember(obs, mask, action, reward, next_obs, next_mask, done)
            else:
                for transition in acc.push(obs, mask, action, reward, next_obs, next_mask, done):
                    agent.remember(*transition)
            total += reward
            steps += 1
            if steps % train_every == 0 or done:
                loss = agent.learn()
                if loss is not None:
                    losses.append(loss)
            obs, mask = next_obs, next_mask
        returns.append(total)
        wins.append(1.0 if env.winner == 0 else 0.0)
        if on_episode:
            on_episode(ep + 1)
        if on_log and (ep + 1) % log_every == 0:
            recent = slice(-log_every, None)
            on_log({"episode": ep + 1, "win_rate": sum(wins[recent]) / log_every,
                    "avg_return": sum(returns[recent]) / log_every, "epsilon": agent.epsilon,
                    "loss": (sum(losses[-200:]) / max(1, len(losses[-200:]))) if losses else None})
    return {"returns": returns, "wins": wins, "losses": losses}


def collect_demos(agent, env, episodes, *, seed=500_000):
    """A heurística joga `episodes` episódios no lugar do agente; as transições vão para o buffer
    de demonstrações do agente. Devolve a taxa de vitória da heurística nesses episódios."""
    wins = 0
    for ep in range(episodes):
        obs, mask = env.reset(seed=seed + ep)
        done = False
        while not done:
            action = env.expert_index()
            next_obs, next_mask, reward, done, info = env.step(action)
            agent.add_demo(obs, mask, action, reward, next_obs, next_mask, done)
            obs, mask = next_obs, next_mask
        wins += env.winner == 0
    return wins / max(1, episodes)


def collect_dagger(agent, env, episodes, *, beta=0.0, seed=700_000):
    """DAgger: o agente joga `episodes` episódios e a heurística rotula cada estado visitado.

    Em cada decisão, com probabilidade `beta` a ação executada é a da heurística; senão é a do
    agente (gulosa). A heurística sempre diz qual teria sido a ação certa:
    - se o agente executou essa ação, a transição completa vai para as demonstrações;
    - se não, só (estado, máscara, ação certa) vai para os rótulos (recompensa e próximo estado não
      valem para a ação rotulada).
    Devolve `win_rate` do episódio (misturado, se `beta > 0`), `agreement` (fração das decisões
    tomadas pelo agente em que ele escolheu o mesmo que a heurística; None se não houve nenhuma),
    `decisions` e `labels`.
    """
    rng = random.Random(seed)
    wins = decisions = agent_decisions = agreed = labels = 0
    for ep in range(episodes):
        obs, mask = env.reset(seed=seed + ep)
        done = False
        while not done:
            expert = env.expert_index()
            if beta and rng.random() < beta:
                action = expert
            else:
                action = agent.act(obs, mask, greedy=True)
                agent_decisions += 1
                agreed += action == expert
            next_obs, next_mask, reward, done, info = env.step(action)
            if action == expert:
                agent.add_demo(obs, mask, expert, reward, next_obs, next_mask, done)
            else:
                agent.add_label(obs, mask, expert)
                labels += 1
            decisions += 1
            obs, mask = next_obs, next_mask
        wins += env.winner == 0
    return {"win_rate": wins / max(1, episodes), "decisions": decisions, "labels": labels,
            "agreement": (agreed / agent_decisions) if agent_decisions else None}


def collect_greedy(agent, env, episodes, *, seed=800_000, n_step=1):
    """O agente joga `episodes` episódios de forma gulosa (sem exploração) e as transições vão para o
    buffer normal: dados da própria política, usados no aquecimento do crítico (`agent.warmup`).
    Devolve `win_rate` e o número de `transitions`."""
    wins = transitions = 0
    for ep in range(episodes):
        obs, mask = env.reset(seed=seed + ep)
        done = False
        acc = NStepAccumulator(n_step, agent.gamma) if n_step > 1 else None
        while not done:
            action = agent.act(obs, mask, greedy=True)
            next_obs, next_mask, reward, done, info = env.step(action)
            batch = [(obs, mask, action, reward, next_obs, next_mask, done)] if acc is None else \
                acc.push(obs, mask, action, reward, next_obs, next_mask, done)
            for transition in batch:
                agent.remember(*transition)
                transitions += 1
            obs, mask = next_obs, next_mask
        wins += env.winner == 0
    return {"win_rate": wins / max(1, episodes), "transitions": transitions}


def evaluate(agent, opponent, n, *, format="singles", seed=EVAL_SEED, regulation=None):
    """Joga `n` partidas completas (lados alternados) do agente guloso contra `opponent`.
    Mesmo agente + mesma semente = mesmas partidas (a avaliação é determinística)."""
    from vgc_ai.bridge.dqn_policy import DQNPolicy
    from vgc_ai.bridge.policy import make_policy
    from vgc_ai.bridge.runner import run_series
    return run_series(lambda rng: DQNPolicy(agent), lambda rng: make_policy(opponent, rng), n,
                      seed=seed, format=format, regulation=regulation)


class OpponentPool:
    """Adversário sorteado a cada episódio: uma política-base (`random`, `heuristic`...) ou, com
    probabilidade `self_play` (quando já existe alguma), uma versão antiga congelada do próprio agente.

    Jogar contra versões antigas evita que o agente se ajuste só à heurística; as bases continuam
    no sorteio como âncora. Guarda no máximo `max_snapshots` versões (as mais recentes).
    É chamável (`rng -> Policy`), então vale como `opponent` do `BattleEnv`.
    """

    def __init__(self, base_names, self_play=0.5, max_snapshots=8):
        if not 0.0 <= self_play <= 1.0:
            raise ValueError("self_play deve estar entre 0 e 1")
        self.base_names = list(base_names)
        self.self_play = self_play
        self.max_snapshots = max_snapshots
        self.snapshots = []

    def add_snapshot(self, agent):
        self.snapshots.append(agent.snapshot())
        del self.snapshots[:-self.max_snapshots]

    def __call__(self, rng):
        from vgc_ai.bridge.dqn_policy import DQNPolicy
        from vgc_ai.bridge.policy import make_policy
        if self.snapshots and rng.random() < self.self_play:
            return DQNPolicy(rng.choice(self.snapshots))
        return make_policy(rng.choice(self.base_names), rng)


def make_env(format, opponents, **kw):
    """Ambiente cujo adversário é sorteado a cada episódio entre os nomes de `opponents`
    (ou o próprio `opponents`, se for chamável, como um `OpponentPool`)."""
    from vgc_ai.bridge.policy import make_policy
    if callable(opponents):
        return BattleEnv(format=format, opponent=opponents, **kw)
    names = list(opponents)
    if len(names) == 1:
        return BattleEnv(format=format, opponent=names[0], **kw)
    return BattleEnv(format=format, opponent=lambda rng: make_policy(rng.choice(names), rng), **kw)
