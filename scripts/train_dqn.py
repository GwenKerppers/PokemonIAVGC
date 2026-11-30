"""Treina o agente DQN contra políticas simples e avalia por partidas completas.

Exemplos:
    python scripts/train_dqn.py --episodes 3000 --format singles --opponent random
    python scripts/train_dqn.py --episodes 5000 --opponent random,heuristic --out models_saved/dqn.npz
    python main.py --p1 dqn:models_saved/dqn.npz --p2 heuristic          # joga o modelo salvo
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vgc_ai.engine.abilities  # noqa: E402,F401
from vgc_ai.engine.observe import ACTION_SIZE, OBS_SIZE  # noqa: E402
from vgc_ai.rl.dqn import DQNAgent  # noqa: E402
from vgc_ai.rl.train import collect_demos, evaluate, make_env, train  # noqa: E402


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--episodes", type=int, default=2000)
    ap.add_argument("--format", choices=("singles", "doubles"), default="singles")
    ap.add_argument("--opponent", default="random", help="nomes separados por vírgula (sorteado a cada episódio)")
    ap.add_argument("--out", default="models_saved/dqn.npz")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--lr", type=float, default=5e-4)
    ap.add_argument("--hidden", default="256,128")
    ap.add_argument("--eps-decay", type=int, default=20000, help="passos de exploração até ε mínimo")
    ap.add_argument("--ko-bonus", type=float, default=0.1)
    ap.add_argument("--demo-episodes", type=int, default=0, help="episódios da heurística para o arranque (0 = sem)")
    ap.add_argument("--pretrain-steps", type=int, default=2000)
    ap.add_argument("--eps-start", type=float, default=1.0)
    ap.add_argument("--hp-weight", type=float, default=0.0, help="recompensa densa por diferença de HP")
    ap.add_argument("--gamma", type=float, default=0.99)
    ap.add_argument("--train-every", type=int, default=4)
    ap.add_argument("--log-every", type=int, default=100)
    ap.add_argument("--eval-n", type=int, default=40, help="partidas de avaliação por adversário (0 = pula)")
    args = ap.parse_args(argv)

    env = make_env(args.format, args.opponent.split(","), ko_bonus=args.ko_bonus, hp_weight=args.hp_weight)
    agent = DQNAgent(OBS_SIZE, ACTION_SIZE, hidden=tuple(int(x) for x in args.hidden.split(",")),
                     lr=args.lr, gamma=args.gamma, eps_decay_steps=args.eps_decay, eps_start=args.eps_start,
                     seed=args.seed)
    t0 = time.time()
    if args.demo_episodes:
        rate = collect_demos(agent, env, args.demo_episodes, seed=args.seed * 1_000_003 + 500_000)
        print(f"Demonstrações: {len(agent.demo)} transições (a heurística venceu {rate:.0%} dos episódios)")
        losses = agent.pretrain(args.pretrain_steps)
        print(f"Arranque: {args.pretrain_steps} passos, perda {losses[0]:.3f} -> {losses[-1]:.3f} ({time.time() - t0:.0f}s)")
        if args.eval_n:
            for opp in ("random", "heuristic"):
                r = evaluate(agent, opp, args.eval_n, format=args.format)
                print(f"  após o arranque, contra {opp}: {r['a']} vitórias, {r['b']} derrotas em {r['matches']} partidas")
    print(f"Treinando {args.episodes} episódios ({args.format}) contra {args.opponent}...")

    def log(row):
        loss = "-" if row["loss"] is None else f"{row['loss']:.4f}"
        print(f"  ep {row['episode']:>6}  vitórias {row['win_rate']:.0%}  retorno {row['avg_return']:+.2f}  "
              f"ε {row['epsilon']:.2f}  perda {loss}  ({time.time() - t0:.0f}s)")

    train(agent, env, args.episodes, seed=args.seed * 1_000_003, train_every=args.train_every, log_every=args.log_every, on_log=log)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    agent.save(out)
    print(f"Modelo salvo em {out}")
    if args.eval_n:
        for opp in ("random", "heuristic"):
            r = evaluate(agent, opp, args.eval_n, format=args.format)
            print(f"  avaliação contra {opp}: {r['a']} vitórias, {r['b']} derrotas em {r['matches']} partidas")
    return agent


if __name__ == "__main__":
    main(sys.argv[1:])
