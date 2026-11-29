"""Estimativa de dano sem efeitos colaterais, usada pela heurística e pelas features da IA. Só motor."""


def expected_damage_fraction(battle, attacker, defender, move):
    """Fração do HP máximo do alvo que o golpe tira em média (sem rolar dados e sem efeitos).

    Fórmula do dano com STAB, efetividade, estágios (via `get_stat`), precisão e Tera; ignora
    clima, itens de dano, abilities e críticos. Serve só para comparar golpes.
    """
    if move.category == "Status" or defender.fainted:
        return 0.0
    bp = move.base_power or 60                        # golpes de poder variável: valor médio
    if move.damage_fixed:
        dmg = attacker.level if move.damage_fixed == "level" else int(move.damage_fixed)
    elif move.ohko:
        dmg = defender.hp * 0.3
    else:
        if move.category == "Physical":
            atk = battle.get_stat(attacker, "atk")
            dfn = battle.get_stat(defender, "def")
        else:
            atk = battle.get_stat(attacker, "spa")
            dfn = battle.get_stat(defender, "spd")
        if move.override_defensive_stat:
            dfn = battle.get_stat(defender, move.override_defensive_stat)
        level = attacker.level
        base = ((2 * level // 5 + 2) * bp * atk // max(1, dfn)) // 50 + 2
        dmg = base * battle.get_stab(attacker, move) * battle.type_effectiveness(
            move.type, defender, attacker, move) * 0.925        # rolagem média (85..100)
    dmg = min(dmg, defender.hp)
    accuracy = 1.0 if move.accuracy is True else (move.accuracy or 100) / 100
    return dmg / defender.max_hp * accuracy
