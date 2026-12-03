"""Joga N batalhas aleatórias (times do gerador, política aleatória) e lista as exceções do motor.

Uso:  python scripts/fuzz_battles.py [N=200] [ACTIVE=1|2] [SEED_INICIAL=0]
Sai com código 1 se alguma batalha lançar exceção. Batalhas que não terminam em 150 turnos
(empates por enrolação) só são contadas.
"""
import collections
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import vgc_ai.engine.abilities  # noqa: E402,F401
from vgc_ai.engine import catalog  # noqa: E402
from vgc_ai.engine.simulate import _load_items, play_random_battle  # noqa: E402
from vgc_ai.engine.teams import new_generator  # noqa: E402


def run(n, active, start):
    generator = new_generator()
    moves, items = (generator.moves, generator.catalog_items or _load_items()) if generator.rules is not None \
        else (catalog.load_moves(), _load_items())
    finished = stalled = 0
    errors, first_seed = collections.Counter(), {}
    for seed in range(start, start + n):
        try:
            out = play_random_battle(seed, active_count=active, moves=moves, items=items,
                                     generator=generator)
        except Exception as exc:  # noqa: BLE001
            tb = traceback.extract_tb(exc.__traceback__)[-1]
            key = (f"{type(exc).__name__}: {str(exc)[:80]} "
                   f"@ {tb.filename.split('PokemonIAVGC/')[-1]}:{tb.lineno}")
            errors[key] += 1
            first_seed.setdefault(key, seed)
            continue
        finished += out.finished
        stalled += not out.finished
    return finished, stalled, errors, first_seed


def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 200
    active = int(sys.argv[2]) if len(sys.argv) > 2 else 1
    start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    finished, stalled, errors, first_seed = run(n, active, start)
    print(f"{n} batalhas ({active} em campo por lado): {finished} terminaram, {stalled} sem fim, "
          f"{sum(errors.values())} com erro")
    for key, count in errors.most_common(20):
        print(f"  {count}x {key}  (primeira semente: {first_seed[key]})")
    sys.exit(1 if errors else 0)


if __name__ == "__main__":
    main()
