"""Cálculo de dano (Gen 9), na mesma ordem de passos do Pokémon Showdown."""
import math

from vgc_ai.engine.modifiers import modify
from vgc_ai.engine.special_moves import SPECIAL_MOVES


def type_mod_exponent(effectiveness):
    """2x -> 1, 4x -> 2, 0.5x -> -1 ... (0 e 1 -> 0)."""
    if effectiveness in (0, 1):
        return 0
    return int(round(math.log2(effectiveness)))


def calc_damage(battle, attacker, defender, move, *, crit=False, spread=False):
    """Retorna (dano, type_mod). Dano 0 = imune."""
    eff = battle.type_effectiveness(move.type, defender, attacker, move)
    if eff == 0:
        return 0, 0
    tm = type_mod_exponent(eff)

    base_bp = move.base_power
    handler = SPECIAL_MOVES.get(move.id)
    if handler is not None and hasattr(handler, "base_power"):
        base_bp = handler.base_power(battle, attacker, defender, move)
    bp = battle.run_event("base_power", attacker=attacker, defender=defender,
                          move=move, relay=base_bp)
    bp = max(1, bp)
    if attacker.terastallized and move.type == attacker.terastallized and bp < 60 \
            and move.priority <= 0 and not move.multihit \
            and not (handler is not None and hasattr(handler, "base_power")):
        bp = 60                                         # Tera: golpes fracos do tipo Tera valem 60

    physical = move.category == "Physical"
    atk_stat = move.override_offensive_stat or ("atk" if physical else "spa")
    def_stat = move.override_defensive_stat or ("def" if physical else "spd")
    off_mon = defender if move.override_offensive_pokemon == "target" else attacker

    off_filter = def_filter = None
    if move.ignore_offensive or (crit and off_mon.boosts[atk_stat] < 0):
        off_filter = "ignore_all"
    if move.ignore_defensive or (crit and defender.boosts[def_stat] > 0):
        def_filter = "ignore_all"
    attack = battle.get_stat(off_mon, atk_stat, attacker=attacker, defender=defender,
                             move=move, boost_filter=off_filter)
    defense = battle.get_stat(defender, def_stat, attacker=attacker, defender=defender,
                              move=move, boost_filter=def_filter)

    level = attacker.level
    base = (2 * level // 5 + 2) * bp * attack // defense // 50
    base += 2

    if spread:
        base = modify(base, 3, 4)

    weather = battle.weather()
    if weather and not battle.has_item(defender, "utilityumbrella"):
        if weather in ("sunnyday", "desolateland"):
            if move.type == "Fire":
                base = modify(base, 3, 2)
            elif move.type == "Water":
                base = modify(base, 1, 2)
        elif weather in ("raindance", "primordialsea"):
            if move.type == "Water":
                base = modify(base, 3, 2)
            elif move.type == "Fire":
                base = modify(base, 1, 2)

    if crit:
        base = int(base * 1.5)

    base = base * (100 - battle.rng.randrange(16)) // 100          # rolagem 85%..100%

    stab = battle.get_stab(attacker, move)
    if stab != 1:
        base = modify(base, stab)

    if tm > 0:
        base *= 2 ** tm
    elif tm < 0:
        for _ in range(-tm):
            base //= 2

    if attacker.status == "brn" and physical and move.id != "facade":
        ab = battle.ability_of(attacker)
        if not (ab and ab.ignores_burn_penalty):
            base = modify(base, 1, 2)

    base = battle.run_event("modify_damage", attacker=attacker, defender=defender,
                            move=move, relay=base, crit=crit, type_mod=tm)
    return max(1, base), tm


def confusion_damage(battle, p):
    """Dano do golpe sem tipo (40 de poder) que o Pokémon confuso causa a si mesmo."""
    attack = battle.get_stat(p, "atk", modified=False)
    defense = battle.get_stat(p, "def", modified=False)
    base = (2 * p.level // 5 + 2) * 40 * attack // defense // 50 + 2
    return max(1, base * (100 - battle.rng.randrange(16)) // 100)
