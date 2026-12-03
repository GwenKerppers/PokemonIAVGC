"""Cálculo de stats (fórmula dos jogos) e tabela de naturezas. Só motor: sem dependências externas."""

STAT_IDS = ("hp", "atk", "def", "spa", "spd", "spe")
BATTLE_STATS = STAT_IDS[1:]

# natureza -> (stat que sobe 10%, stat que cai 10%); as neutras não mudam nada
NATURES = {
    "Hardy": (None, None), "Docile": (None, None), "Serious": (None, None),
    "Bashful": (None, None), "Quirky": (None, None),
    "Lonely": ("atk", "def"), "Brave": ("atk", "spe"), "Adamant": ("atk", "spa"), "Naughty": ("atk", "spd"),
    "Bold": ("def", "atk"), "Relaxed": ("def", "spe"), "Impish": ("def", "spa"), "Lax": ("def", "spd"),
    "Timid": ("spe", "atk"), "Hasty": ("spe", "def"), "Jolly": ("spe", "spa"), "Naive": ("spe", "spd"),
    "Modest": ("spa", "atk"), "Mild": ("spa", "def"), "Quiet": ("spa", "spe"), "Rash": ("spa", "spd"),
    "Calm": ("spd", "atk"), "Gentle": ("spd", "def"), "Sassy": ("spd", "spe"), "Careful": ("spd", "spa"),
}

MAX_EV = 252
MAX_TOTAL_EV = 510
MAX_IV = 31


def calc_hp(base, iv=MAX_IV, ev=0, level=50):
    if base == 1:                       # Shedinja
        return 1
    return (2 * base + iv + ev // 4) * level // 100 + level + 10


def calc_stat(base, iv=MAX_IV, ev=0, level=50, nature_tenths=10):
    """`nature_tenths`: 11 (sobe), 10 (neutra) ou 9 (cai). Aritmética inteira, como o jogo."""
    raw = (2 * base + iv + ev // 4) * level // 100 + 5
    return raw * nature_tenths // 10


def validate_spread(ivs, evs):
    for stat, v in ivs.items():
        if not 0 <= v <= MAX_IV:
            raise ValueError(f"IV fora de 0..{MAX_IV}: {stat}={v}")
    for stat, v in evs.items():
        if not 0 <= v <= MAX_EV:
            raise ValueError(f"EV fora de 0..{MAX_EV}: {stat}={v}")
    if sum(evs.values()) > MAX_TOTAL_EV:
        raise ValueError(f"EVs somam mais que {MAX_TOTAL_EV}")


def compute_stats(base_stats, ivs=None, evs=None, nature="Hardy", level=50):
    """Stats finais {hp, atk, def, spa, spd, spe} a partir dos stats base da espécie.

    `base_stats`, `ivs` e `evs` usam as chaves hp/atk/def/spa/spd/spe (formato do Showdown).
    IV padrão 31 e EV padrão 0.
    """
    if nature not in NATURES:
        raise ValueError(f"Natureza desconhecida: {nature}")
    ivs = {s: MAX_IV for s in STAT_IDS} | dict(ivs or {})
    evs = {s: 0 for s in STAT_IDS} | dict(evs or {})
    validate_spread(ivs, evs)
    up, down = NATURES[nature]
    out = {"hp": calc_hp(base_stats["hp"], ivs["hp"], evs["hp"], level)}
    for s in BATTLE_STATS:
        tenths = 11 if s == up else 9 if s == down else 10
        out[s] = calc_stat(base_stats[s], ivs[s], evs[s], level, tenths)
    return out


# ---------------------------------------------------------------- Pokémon Champions: Stat Points
STAT_POINTS_TOTAL = 66       # Stat Points por Pokémon
STAT_POINTS_MAX = 32         # máximo em um mesmo stat


def validate_stat_points(stat_points):
    for stat, v in stat_points.items():
        if stat not in STAT_IDS:
            raise ValueError(f"Stat desconhecido: {stat}")
        if not 0 <= v <= STAT_POINTS_MAX:
            raise ValueError(f"Stat Points fora de 0..{STAT_POINTS_MAX}: {stat}={v}")
    if sum(stat_points.values()) > STAT_POINTS_TOTAL:
        raise ValueError(f"Stat Points somam mais que {STAT_POINTS_TOTAL}")


def compute_stats_sp(base_stats, stat_points=None, nature="Hardy"):
    """Stats finais do Champions (nível 50, IV fixo): cada Stat Point soma 1 ao stat.

    HP = base + SP + 75; os outros = base + SP + 20 e depois a natureza (+10% / -10%, truncado),
    como o `statModify` do mod `champions` do Showdown.
    """
    if nature not in NATURES:
        raise ValueError(f"Natureza desconhecida: {nature}")
    sp = {s: 0 for s in STAT_IDS} | dict(stat_points or {})
    validate_stat_points(sp)
    up, down = NATURES[nature]
    out = {"hp": base_stats["hp"] + sp["hp"] + 75}
    for s in BATTLE_STATS:
        raw = base_stats[s] + sp[s] + 20
        out[s] = raw * 11 // 10 if s == up else raw * 9 // 10 if s == down else raw
    return out
