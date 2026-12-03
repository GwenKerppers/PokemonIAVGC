"""Treina o agente DQN contra políticas simples e avalia por partidas completas.

Exemplos:
    python scripts/train_dqn.py --episodes 3000 --format singles --opponent random
    python scripts/train_dqn.py --episodes 5000 --opponent random,heuristic --out models_saved/dqn.npz
    python main.py --p1 dqn:models_saved/dqn.npz --p2 heuristic          # joga o modelo salvo

Reforço a partir de um clone, com retornos de n passos e adversários com versões antigas do agente
(treine o clone uma vez com --out e depois rode o reforço longo com --init):
    python scripts/train_dqn.py --init models_saved/clone.npz --demo-episodes 1200 --pretrain-steps 0 \\
        --episodes 20000 --eps-start 0.1 --hp-weight 0.5 --n-step 3 --self-play 0.5 --snapshot-every 1000 \\
        --opponent random,heuristic --checkpoint --checkpoint-every 1000 --out models_saved/rl.npz

Checkpoint (guarda o melhor modelo em vez do último; escolhe por vitórias contra a heurística numa
amostra de validação separada da avaliação final):
    python scripts/train_dqn.py --demo-episodes 1200 --pretrain-steps 6000 --dagger-iters 8 --episodes 0 \\
        --checkpoint --valid-n 300 --eval-n 300

DAgger (corrige o desvio da cópia pura da heurística; precisa de --demo-episodes para o arranque):
    python scripts/train_dqn.py --demo-episodes 1200 --pretrain-steps 6000 --dagger-iters 8 \\
        --dagger-episodes 400 --dagger-steps 3000 --episodes 0 --opponent random,heuristic
"""
import argparse
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vgc_ai.engine.abilities  # noqa: E402,F401
from vgc_ai.engine.observe import ACTION_SIZE, OBS_SIZE  # noqa: E402
from vgc_ai.engine import catalog  # noqa: E402
from vgc_ai.engine.teams import new_generator  # noqa: E402
from vgc_ai.rl.dqn import DQNAgent  # noqa: E402
from vgc_ai.rl.train import (VALID_SEED, BestModel, OpponentPool, collect_dagger, collect_demos,  # noqa: E402
                             collect_greedy, describe_tally, evaluate, make_env, train)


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
    ap.add_argument("--dagger-iters", type=int, default=0, help="rodadas de DAgger depois do arranque (0 = sem)")
    ap.add_argument("--dagger-episodes", type=int, default=300, help="episódios jogados por rodada")
    ap.add_argument("--dagger-steps", type=int, default=2000, help="passos de gradiente por rodada")
    ap.add_argument("--dagger-beta", type=float, default=0.5,
                    help="prob. de seguir a heurística na rodada 0; cai pela metade a cada rodada")
    ap.add_argument("--demo-capacity", type=int, default=20000, help="transições de demonstração guardadas")
    ap.add_argument("--label-capacity", type=int, default=60000, help="rótulos do DAgger guardados")
    ap.add_argument("--init", help="parte dos pesos de um modelo salvo (use --demo-episodes e --pretrain-steps 0 "
                                   "para recolher demonstrações novas sem repetir o arranque)")
    ap.add_argument("--n-step", type=int, default=1, help="retornos de n passos no reforço (1 = Q-learning clássico)")
    ap.add_argument("--self-play", type=float, default=0.0,
                    help="fração dos episódios de reforço contra versões antigas do agente (0 = só os --opponent)")
    ap.add_argument("--snapshot-every", type=int, default=500, help="episódios entre cópias congeladas do agente")
    ap.add_argument("--max-snapshots", type=int, default=8, help="versões antigas guardadas (as mais recentes)")
    ap.add_argument("--warmup-episodes", type=int, default=0,
                    help="episódios gulosos do clone para o aquecimento do crítico (precisa de --warmup-steps)")
    ap.add_argument("--warmup-steps", type=int, default=0,
                    help="passos de aquecimento do crítico (avalia a política do clone sem mudá-la) antes do reforço")
    ap.add_argument("--expert-decay", type=int, default=0,
                    help="episódios de reforço em que o peso do especialista (demonstrações e margem) cai até --expert-floor (0 = fixo)")
    ap.add_argument("--expert-floor", type=float, default=0.0, help="peso mínimo do especialista ao fim do --expert-decay (0 a 1)")
    ap.add_argument("--ruleset", choices=("gen9", "champions"),
                    help="regras e catálogo dos times e das batalhas (padrão: VGC_RULESET ou gen9). Modelos treinados em um não valem no outro")
    ap.add_argument("--regulation", help="regulação do Champions (M-B, M-C, M-D...); padrão a mais recente")
    ap.add_argument("--eval-n", type=int, default=200, help="partidas de avaliação final por adversário (0 = pula)")
    ap.add_argument("--checkpoint", action="store_true",
                    help="valida durante o treino e salva o melhor modelo (não o último)")
    ap.add_argument("--valid-n", type=int, default=300,
                    help="partidas de validação contra a heurística por checkpoint (100 é ruído demais: ±5 pontos)")
    ap.add_argument("--checkpoint-every", type=int, default=500, help="episódios de reforço entre validações")
    args = ap.parse_args(argv)
    if args.ruleset:
        catalog.set_ruleset(args.ruleset)
    if args.regulation and catalog.get_ruleset() != "champions":
        ap.error("--regulation só existe no ruleset champions (use --ruleset champions)")
    if args.n_step < 1 or not 0.0 <= args.self_play <= 1.0 or args.snapshot_every < 1 or args.max_snapshots < 1:
        ap.error("--n-step e --snapshot-every precisam ser >= 1, --self-play entre 0 e 1 e --max-snapshots >= 1")
    if args.warmup_steps < 0 or args.warmup_episodes < 0 or args.expert_decay < 0 or not 0.0 <= args.expert_floor <= 1.0:
        ap.error("--warmup-* e --expert-decay precisam ser >= 0 e --expert-floor entre 0 e 1")
    if args.warmup_steps and not args.warmup_episodes:
        ap.error("--warmup-steps precisa de --warmup-episodes (as transições gulosas do clone)")
    if args.warmup_steps and not (args.init or args.demo_episodes):
        ap.error("o aquecimento precisa de um agente que já saiba jogar: use --init ou --demo-episodes")
    if args.checkpoint and (args.valid_n < 1 or args.checkpoint_every < 1):
        ap.error("--valid-n e --checkpoint-every precisam ser >= 1")
    if args.dagger_iters and not args.demo_episodes:
        ap.error("--dagger-iters precisa de --demo-episodes (o DAgger parte do arranque pela heurística)")

    hidden = tuple(int(x) for x in args.hidden.split(","))
    start = None
    if args.init:
        start = DQNAgent.load(args.init)
        if (start.obs_size, start.action_size) != (OBS_SIZE, ACTION_SIZE):
            ap.error(f"--init: o modelo foi treinado com observação de {start.obs_size} floats e {start.action_size} ações, "
                     f"mas o motor atual usa {OBS_SIZE} e {ACTION_SIZE}: retreine o modelo")
        hidden = tuple(start.cfg["hidden"])
    pool = OpponentPool(args.opponent.split(","), self_play=args.self_play, max_snapshots=args.max_snapshots) \
        if args.self_play > 0 else None
    try:
        generator = new_generator(random.Random(0), regulation=args.regulation)
    except ValueError as e:
        ap.error(str(e))
    env = make_env(args.format, pool or args.opponent.split(","), ko_bonus=args.ko_bonus, hp_weight=args.hp_weight,
                   generator=generator)
    agent = DQNAgent(OBS_SIZE, ACTION_SIZE, hidden=hidden,
                     lr=args.lr, gamma=args.gamma, eps_decay_steps=args.eps_decay, eps_start=args.eps_start,
                     demo_capacity=args.demo_capacity, label_capacity=args.label_capacity, seed=args.seed)
    if start is not None:
        agent.set_weights(start.get_weights())
    t0 = time.time()

    def report(label):
        if args.eval_n:
            for opp in ("random", "heuristic"):
                r = evaluate(agent, opp, args.eval_n, format=args.format, regulation=args.regulation)
                print(f"  {label}, contra {opp}: {describe_tally(r)}")

    best, last_validated = BestModel(), [None]

    def validate(label):
        """Joga `--valid-n` partidas contra a heurística (sementes de validação) e guarda se for o melhor."""
        if not args.checkpoint:
            return
        r = evaluate(agent, "heuristic", args.valid_n, format=args.format, seed=VALID_SEED, regulation=args.regulation)
        improved = best.consider(agent, r["a"] / r["matches"], label)
        last_validated[0] = label
        print(f"  validação [{label}]: {describe_tally(r)}{'  ← melhor até aqui' if improved else ''}")

    if args.demo_episodes:
        rate = collect_demos(agent, env, args.demo_episodes, seed=args.seed * 1_000_003 + 500_000)
        print(f"Demonstrações: {len(agent.demo)} transições (a heurística venceu {rate:.0%} dos episódios)")
        if args.pretrain_steps:
            losses = agent.pretrain(args.pretrain_steps)
            print(f"Arranque: {args.pretrain_steps} passos, perda {losses[0]:.3f} -> {losses[-1]:.3f} ({time.time() - t0:.0f}s)")
            report("após o arranque")
            validate("arranque")
    if start is not None:
        report("modelo inicial")
        validate("inicial")
    if args.dagger_iters:
        print(f"DAgger: {args.dagger_iters} rodadas de {args.dagger_episodes} episódios, {args.dagger_steps} passos cada")
        for it in range(args.dagger_iters):
            beta = args.dagger_beta * 0.5 ** it
            seed = args.seed * 1_000_003 + 700_000 + it * args.dagger_episodes
            info = collect_dagger(agent, env, args.dagger_episodes, beta=beta, seed=seed)
            losses = agent.pretrain(args.dagger_steps)
            agree = "-" if info["agreement"] is None else f"{info['agreement']:.0%}"
            print(f"  rodada {it + 1:>2}  β {beta:.3f}  concordância {agree}  rótulos novos {info['labels']}  "
                  f"(total {len(agent.labels)})  perda {sum(losses[-200:]) / len(losses[-200:]):.3f}  ({time.time() - t0:.0f}s)")
            validate(f"DAgger {it + 1}")
        report("após o DAgger")
    extra = f", n-step {args.n_step}" if args.n_step > 1 else ""
    extra += f", {args.self_play:.0%} contra versões antigas do agente" if pool is not None else ""
    extra += f", especialista cai até {args.expert_floor:.0%} em {args.expert_decay} episódios" if args.expert_decay else ""
    print(f"Treinando {args.episodes} episódios ({args.format}) contra {args.opponent}{extra}...")

    def log(row):
        loss = "-" if row["loss"] is None else f"{row['loss']:.4f}"
        print(f"  ep {row['episode']:>6}  vitórias {row['win_rate']:.0%}  retorno {row['avg_return']:+.2f}  "
              f"ε {row['epsilon']:.2f}  perda {loss}  ({time.time() - t0:.0f}s)")

    if args.warmup_steps:
        clone = agent.snapshot()                       # a política a avaliar: não muda durante o aquecimento
        info = collect_greedy(agent, env, args.warmup_episodes, seed=args.seed * 1_000_003 + 800_000, n_step=args.n_step)
        losses = agent.warmup(args.warmup_steps, clone)
        print(f"Aquecimento do crítico: {info['transitions']} transições de {args.warmup_episodes} episódios gulosos "
              f"({info['win_rate']:.0%} de vitórias), {args.warmup_steps} passos, perda {losses[0]:.3f} -> "
              f"{sum(losses[-100:]) / len(losses[-100:]):.3f} ({time.time() - t0:.0f}s)")
        report("após o aquecimento")
        validate("aquecimento")
    if pool is not None and (start is not None or args.demo_episodes):      # o agente já sabe jogar: vira o 1º adversário
        pool.add_snapshot(agent)

    def on_episode(n):
        if args.expert_decay:
            agent.set_expert_scale(max(args.expert_floor, 1.0 - n / args.expert_decay))
        if pool is not None and n % args.snapshot_every == 0:
            pool.add_snapshot(agent)
            print(f"  cópia do agente no episódio {n} (versões antigas: {len(pool.snapshots)})")
        if args.checkpoint and (n % args.checkpoint_every == 0 or n == args.episodes):
            validate(f"reforço {n}")

    train(agent, env, args.episodes, seed=args.seed * 1_000_003, train_every=args.train_every, log_every=args.log_every,
          on_log=log, on_episode=on_episode if (args.checkpoint or pool is not None or args.expert_decay) else None, n_step=args.n_step)
    final_label = "último modelo"
    if args.checkpoint and best.weights is not None:
        if best.label != last_validated[0]:
            report("último modelo")                  # para ver se a escolha do checkpoint valeu a pena
        best.restore(agent)
        final_label = f"melhor modelo ({best.label}, validação {best.score:.0%})"
        print(f"Checkpoint escolhido: {best.label} (validação {best.score:.0%} contra a heurística)")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    agent.save(out)
    print(f"Modelo salvo em {out}")
    report(f"avaliação final, {final_label}" if args.checkpoint else "avaliação final")
    return agent


if __name__ == "__main__":
    main(sys.argv[1:])
