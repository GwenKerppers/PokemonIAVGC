import vgc_ai.engine.abilities  # noqa: F401  (registra as abilities)
from vgc_ai.engine.battle import Battle
from vgc_ai.engine.move import Move
from vgc_ai.engine.pokemon import BattlePokemon
from vgc_ai.engine.registry import to_id


class FixedRng:
    """RNG determinístico: value=0 faz todo sorteio 'dar certo'; value grande, 'falhar'."""

    def __init__(self, value=0, roll=None):
        self.value = value
        self.roll = roll          # valor usado só na rolagem de dano (randrange(16))

    def randrange(self, n):
        if n == 16 and self.roll is not None:
            return self.roll
        return min(self.value, n - 1)

    def randint(self, a, b):
        return a

    def choice(self, seq):
        return seq[0]


def mk(name="Mon", types=("Normal",), ability="", item="", **stats):
    base = dict(hp=200, atk=100, **{"def": 100}, spa=100, spd=100, spe=100)
    base.update(stats)
    return BattlePokemon(name, types, base, ability=ability, item=item)


def battle(p1, p2, rng=None, active=1):
    p1 = p1 if isinstance(p1, list) else [p1]
    p2 = p2 if isinstance(p2, list) else [p2]
    return Battle(p1, p2, active_count=active, rng=rng or FixedRng(0))


def move(name="Tackle", type_="Normal", cat="Physical", bp=40, flags=None, **kw):
    return Move(id=to_id(name), name=name, type=type_, category=cat,
                base_power=bp, flags=flags or {}, **kw)
