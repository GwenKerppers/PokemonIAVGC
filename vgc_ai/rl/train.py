"""Laço de treino e avaliação do agente DQN."""
import math
import random

from vgc_ai.rl.env import BattleEnv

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


def train(agent, env, episodes, *, seed=0, train_every=4, log_every=100, on_log=None, on_episode=None):
    """Treina `episodes` episódios; devolve o histórico (retorno e vitória de cada um).
    `on_episode(n)` é chamado ao fim de cada episódio (n = 1, 2, ...), por exemplo para validar."""
    returns, wins, losses = [], [], []
    for ep in range(episodes):
        obs, mask = env.reset(seed=seed + ep)
        done, total, steps = False, 0.0, 0
        while not done:
            action = agent.act(obs, mask)
            next_obs, next_mask, reward, done, info = env.step(action)
            agent.remember(obs, mask, action, reward, next_obs, next_mask, done)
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


def evaluate(agent, opponent, n, *, format="singles", seed=EVAL_SEED):
    """Joga `n` partidas completas (lados alternados) do agente guloso contra `opponent`.
    Mesmo agente + mesma semente = mesmas partidas (a avaliação é determinística)."""
    from vgc_ai.bridge.dqn_policy import DQNPolicy
    from vgc_ai.bridge.policy import make_policy
    from vgc_ai.bridge.runner import run_series
    return run_series(lambda rng: DQNPolicy(agent), lambda rng: make_policy(opponent, rng), n,
                      seed=seed, format=format)


def make_env(format, opponents, **kw):
    """Ambiente cujo adversário é sorteado a cada episódio entre os nomes de `opponents`."""
    from vgc_ai.bridge.policy import make_policy
    names = list(opponents)
    if len(names) == 1:
        return BattleEnv(format=format, opponent=names[0], **kw)
    return BattleEnv(format=format, opponent=lambda rng: make_policy(rng.choice(names), rng), **kw)
