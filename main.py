"""Ponto de entrada.

Padrão: simula partidas pelo motor novo (`vgc_ai.engine`), sem internet, TensorFlow nem Firebase.
`--legacy` roda o fluxo antigo (PokéAPI + Firestore + redes por Pokémon).

Exemplos:
    python main.py                                  # 20 partidas em duplas: heurística x aleatória
    python main.py --battles 100 --format singles --p1 heuristic --p2 heuristic
    python main.py --ruleset champions              # Pokémon Champions (Mega Evolution, Stat Points), regulação mais recente
    python main.py --ruleset champions --regulation M-C
    python main.py --legacy                         # fluxo antigo
"""
import argparse
import sys


def legacy_main():
    """Fluxo antigo: times pela PokéAPI/Firestore, 80 batalhas e treino das redes."""
    from concurrent.futures import ThreadPoolExecutor

    from vgc_ai.battle.battle import Battle
    from vgc_ai.battle.rules import BattleRules
    from vgc_ai.battle.trainer import Trainer
    from vgc_ai.data.team_builder import select_team

    def train_pokemon_model(pokemon):
        pokemon.train_model()

    print("Iniciando simulação de batalha...")

    battle_rules = BattleRules()

    # Criar treinadores
    trainer1 = Trainer("Ash")
    trainer2 = Trainer("Gary")

    # Selecionar Pokémon para os times
    print(f"Selecionando time de Pokémon para {trainer1.name}...")
    select_team(trainer1, battle_rules)  # Passa o battle_rules
    print(f"Selecionando time de Pokémon para {trainer2.name}...")
    select_team(trainer2, battle_rules)  # Passa o battle_rules

    # Garantir que cada treinador tenha ao menos 2 Pokémon ativos
    if len(trainer1.pokemon_team) < 2 or len(trainer2.pokemon_team) < 2:
        print("Ambos os treinadores devem ter ao menos 4 Pokémon para batalhas em dupla!")
        return

    # Iniciar a batalha em dupla
    battle = Battle(trainer1, trainer2, battle_rules, battle_type="double")
    battle.start_battle(num_battles=80)

    # Treinar modelos para ambos os treinadores após coleta de dados
    print("Treinando modelos para Ash e Gary...")
    pokemons = trainer1.pokemon_team + trainer2.pokemon_team
    with ThreadPoolExecutor() as executor:
        executor.map(train_pokemon_model, pokemons)

    # Carregar os modelos treinados antes da batalha final
    print("Carregando modelos treinados para a batalha final...")

    # Batalha final após treinamento
    print("Iniciando batalha final após treinamento...")
    battle.start_battle(num_battles=1)


def engine_main(args):
    from vgc_ai.bridge.policy import make_policy
    from vgc_ai.bridge.runner import run_series
    from vgc_ai.engine import catalog
    from vgc_ai.engine.teams import new_generator

    if args.ruleset:
        catalog.set_ruleset(args.ruleset)
    ruleset = catalog.get_ruleset()
    if args.regulation:
        try:
            new_generator(regulation=args.regulation)          # valida o ruleset e a regulação antes de simular
        except ValueError as e:
            sys.exit(f"erro: {e}")
    print(f"Simulando {args.battles} partidas ({args.format}, {ruleset}"
          f"{', ' + args.regulation if args.regulation else ''}): "
          f"{args.p1} (A) x {args.p2} (B), semente {args.seed}...")
    tally = run_series(lambda rng: make_policy(args.p1, rng), lambda rng: make_policy(args.p2, rng),
                       args.battles, seed=args.seed, format=args.format, regulation=args.regulation)
    n = max(1, tally["matches"])
    print(f"  A ({args.p1}): {tally['a']} vitórias ({tally['a'] / n:.0%})")
    print(f"  B ({args.p2}): {tally['b']} vitórias ({tally['b'] / n:.0%})")
    print(f"  empates: {tally['draws']}, sem fim: {tally['unfinished']}")
    return tally


def build_parser():
    parser = argparse.ArgumentParser(description="PokemonIAVGC: simulador de batalhas VGC")
    parser.add_argument("--legacy", action="store_true",
                        help="roda o fluxo antigo (PokéAPI + Firestore + TensorFlow)")
    parser.add_argument("--battles", type=int, default=20, help="número de partidas (padrão 20)")
    parser.add_argument("--format", choices=("singles", "doubles"), default="doubles")
    parser.add_argument("--p1", default="heuristic",
                        help="política do lado A: random, heuristic ou dqn:caminho/modelo.npz")
    parser.add_argument("--p2", default="random", help="política do lado B: random ou heuristic")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--ruleset", choices=("gen9", "champions"),
                        help="regras e catálogo: gen9 (jogo base, com Tera) ou champions (Mega Evolution); padrão: VGC_RULESET ou gen9")
    parser.add_argument("--regulation", help="regulação do Champions (M-B, M-C, M-D...); padrão a mais recente")
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    if args.legacy:
        legacy_main()
        return None
    return engine_main(args)


if __name__ == "__main__":
    main(sys.argv[1:])
