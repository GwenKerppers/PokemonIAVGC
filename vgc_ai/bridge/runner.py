"""Runner de partidas: dois `Policy` jogando uma batalha completa pelo motor novo."""
import random
from dataclasses import dataclass, field

from vgc_ai.engine import catalog
from vgc_ai.engine.battle import Battle
from vgc_ai.engine.teams import battle_data, new_generator
from vgc_ai.engine.turn import run_turn

FORMATS = {"singles": 1, "doubles": 2}


@dataclass
class MatchResult:
    seed: int
    finished: bool
    turns: int
    winner: object                 # 0, 1, -1 (empate) ou None (não terminou)
    teams: tuple = field(default_factory=tuple)      # nomes levados por cada lado


def _load_items():
    try:
        return catalog.load_items()
    except FileNotFoundError:
        return {}


def play_match(policies, *, seed=0, format="doubles", pool_size=6, bring=4, max_turns=150,
               generator=None, moves=None, items=None):
    """Joga uma partida. `policies` = (política do lado 0, política do lado 1).

    Cada lado recebe `pool_size` Pokémon do gerador e a política escolhe `bring` deles.
    `generator` (TeamGenerator) pode ser reaproveitado entre partidas.
    """
    rng = random.Random(seed)
    gen = generator or new_generator(rng)
    gen.rng = rng
    pools = (gen.team(pool_size), gen.team(pool_size))
    teams = tuple(p.select_team(pool, bring) for p, pool in zip(policies, pools))
    rules, moves, items = battle_data(gen, moves, items)
    battle = Battle(teams[0], teams[1], active_count=FORMATS[format], rng=random.Random(seed + 1000), rules=rules)
    battle.catalog_moves = moves
    battle.catalog_items = items if items is not None else _load_items()
    battle.start()

    def side_of(pokemon):
        return 0 if pokemon.side is battle.sides[0] else 1

    def choose_replacement(bt, pokemon):
        si = side_of(pokemon)
        options = bt.available_switches(bt.sides[si])
        if not options:
            return None
        slot = bt.sides[si].active.index(pokemon) if pokemon in bt.sides[si].active else 0
        return policies[si].choose_replacement(bt, si, slot, options)

    names = tuple([p.name for p in t] for t in teams)
    for turn in range(1, max_turns + 1):
        battle.begin_turn()
        actions = policies[0].choose_actions(battle, 0) + policies[1].choose_actions(battle, 1)
        result = run_turn(battle, actions, choose_replacement=choose_replacement)
        if result.winner is not None:
            return MatchResult(seed, True, turn, result.winner, names)
        for si, slot in result.needs_switch:
            side = battle.sides[si]
            options = battle.available_switches(side)
            current = side.active[slot]
            if options and (current is None or current.fainted):
                battle.replace_fainted(side, slot, policies[si].choose_replacement(battle, si, slot, options))
    return MatchResult(seed, False, max_turns, None, names)


def run_series(make_policy_a, make_policy_b, n, *, seed=0, format="doubles", regulation=None, **kw):
    """Joga `n` partidas trocando de lado a cada uma (tira o viés de lado).

    `make_policy_*` são funções `rng -> Policy`. Devolve dict com vitórias de A e B, empates e
    partidas sem fim. `regulation`: regulação do Champions dos times (padrão a mais recente).
    """
    gen = None
    tally = {"a": 0, "b": 0, "draws": 0, "unfinished": 0, "matches": n}
    for i in range(n):
        s = seed + i
        a, b = make_policy_a(random.Random(s * 2 + 1)), make_policy_b(random.Random(s * 2 + 2))
        swap = i % 2 == 1
        policies = (b, a) if swap else (a, b)
        if gen is None:
            gen = new_generator(random.Random(s), regulation=regulation)
        res = play_match(policies, seed=s, format=format, generator=gen, **kw)
        if not res.finished:
            tally["unfinished"] += 1
        elif res.winner == -1:
            tally["draws"] += 1
        else:
            winner_is_a = (res.winner == 1) if swap else (res.winner == 0)
            tally["a" if winner_is_a else "b"] += 1
    return tally
