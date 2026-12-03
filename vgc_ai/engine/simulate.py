"""Batalhas completas com política aleatória: serve de teste de fumaça (fuzz) do motor.

`play_random_battle` monta dois times pelo gerador de times, escolhe golpes (e às vezes trocas e
Tera) ao acaso e joga até alguém vencer ou o limite de turnos. Qualquer exceção do motor sobe.
"""
import random
from dataclasses import dataclass

from vgc_ai.engine import catalog
from vgc_ai.engine.actions import legal_actions
from vgc_ai.engine.battle import Battle
from vgc_ai.engine.teams import battle_data, new_generator
from vgc_ai.engine.turn import Action, run_turn


@dataclass
class Outcome:
    seed: int
    finished: bool
    turns: int
    winner: object        # 0, 1, -1 (empate) ou None (não terminou)


def random_actions(battle, rng, tera_chance=0.15, switch_chance=0.1):
    """Uma ação legal aleatória por Pokémon em campo (trocas, Tera e Mega mais raras que golpes)."""
    actions = []
    for side in battle.sides:
        taken, start = [], len(actions)
        for p in side.active:
            if p is None or p.fainted or not p.moves:
                continue
            options = legal_actions(battle, p, taken_switches=taken, mega_taken=any(a.mega for a in actions[start:]))
            switches = [a for a in options if a.kind == "switch"]
            plain = [a for a in options if a.kind == "move" and not a.terastallize and not a.mega]
            tera = [a for a in options if a.kind == "move" and (a.terastallize or a.mega)]     # Tera ou Mega
            if switches and rng.random() < switch_chance:
                choice = rng.choice(switches)
                taken.append(choice.switch_to)
            elif tera and rng.random() < tera_chance:
                choice = rng.choice(tera)
            else:
                choice = rng.choice(plain)
            actions.append(choice)
    return actions


def _refill(battle, rng, result):
    for si, slot in result.needs_switch:
        side = battle.sides[si]
        options = battle.available_switches(side)
        current = side.active[slot]
        if options and (current is None or current.fainted):
            battle.replace_fainted(side, slot, rng.choice(options))


def play_random_battle(seed, active_count=1, team_size=4, max_turns=150, moves=None, items=None,
                       generator=None):
    """`generator` (TeamGenerator) pode ser reaproveitado entre batalhas para não reler o catálogo."""
    rng = random.Random(seed)
    gen = generator or new_generator(rng)
    gen.rng = rng
    rules, moves, items = battle_data(gen, moves, items)
    battle = Battle(gen.team(team_size), gen.team(team_size), active_count=active_count,
                    rng=random.Random(seed + 1000), rules=rules)
    battle.catalog_moves = moves
    battle.catalog_items = items if items is not None else _load_items()
    battle.start()
    for turn in range(1, max_turns + 1):
        battle.begin_turn()
        result = run_turn(battle, random_actions(battle, rng))
        if result.winner is not None:
            return Outcome(seed, True, turn, result.winner)
        _refill(battle, rng, result)
    return Outcome(seed, False, max_turns, None)


def _load_items():
    try:
        return catalog.load_items()
    except FileNotFoundError:
        return {}
