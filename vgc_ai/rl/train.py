"""Laço de treino e avaliação do agente DQN."""
import random

from vgc_ai.rl.env import BattleEnv


def train(agent, env, episodes, *, seed=0, train_every=4, log_every=100, on_log=None):
    """Treina `episodes` episódios; devolve o histórico (retorno e vitória de cada um)."""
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


def evaluate(agent, opponent, n, *, format="singles", seed=10_000):
    """Joga `n` partidas completas (lados alternados) do agente guloso contra `opponent`."""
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
