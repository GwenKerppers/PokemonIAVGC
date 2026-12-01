"""Classifica os golpes do catálogo: o que o executor cobre e o que ainda falta."""
from vgc_ai.engine.catalog import is_current
from vgc_ai.engine.registry import to_id

# campos do Showdown que o executor interpreta
SUPPORTED_KEYS = {
    "accuracy", "basePower", "category", "name", "pp", "priority", "flags", "secondary",
    "secondaries", "target", "type", "critRatio", "multihit", "drain", "recoil", "heal",
    "boosts", "self", "status", "volatileStatus", "sideCondition", "weather", "terrain",
    "pseudoWeather", "ignoreImmunity", "hasCrashDamage", "ohko", "damage",
    "overrideOffensiveStat", "overrideDefensiveStat", "overrideOffensivePokemon",
    "ignoreDefensive", "ignoreOffensive", "willCrit", "selfdestruct", "selfSwitch", "forceSwitch",
    "stallingMove", "breaksProtect", "thawsTarget", "ignoreEvasion", "ignoreAbility",
    "tracksTarget", "multiaccuracy", "selfBoost", "sleepUsable", "mindBlownRecoil",
    "chloroblastRecoil", "struggleRecoil",
}

# campos só descritivos (não mudam a batalha)
DESCRIPTIVE_KEYS = {
    "num", "id", "fullname", "desc", "shortDesc", "contestType", "isNonstandard", "gen",
    "realMove", "isZ", "isMax", "zMove", "maxMove", "noSketch", "noMetronome", "viable",
    "noPPBoosts", "maxpp", "baseMove", "exists", "effectType", "kind", "inherit", "isViable",
}

# condições resolvidas pelo próprio núcleo (sem objeto em CONDITIONS)
CORE_CONDITIONS = {"tailwind", "safeguard", "gravity", "trickroom", "fairylock", "echoedvoice",
                   "magicroom", "wonderroom"}   # Magic/Wonder Room: o núcleo consulta pseudo_weather

# golpes que dependem de regra própria mesmo quando os dados não mostram (lista manual;
# o catálogo JSON não traz as funções do Showdown)
SPECIAL_BY_ID = {
    "fakeout", "firstimpression", "suckerpunch", "thunderclap", "knockoff", "trick", "switcheroo",
    "substitute", "bellydrum", "rest", "sleeptalk", "snore", "metronome", "mefirst", "copycat",
    "mirrormove", "transform", "haze", "clearsmog", "acupressure", "psychup", "topsyturvy",
    "reflecttype", "painsplit", "endeavor", "superfang", "naturesmadness", "ruination",
    "counter", "mirrorcoat", "metalburst", "bide", "focuspunch", "beakblast", "shelltrap",
    "electroball", "gyroball", "lowkick", "grassknot", "heavyslam", "heatcrash", "hex", "venoshock",
    "brine", "facade", "acrobatics", "weatherball", "terrainpulse", "judgment", "hiddenpower",
    "return", "frustration", "flail", "reversal", "wringout", "crushgrip", "eruption", "waterspout",
    "dragonenergy", "storedpower", "powertrip", "punishment", "round", "payback", "revenge",
    "avalanche", "assurance", "retaliate", "fusionbolt", "fusionflare", "triplekick", "tripleaxel",
    "populationbomb", "beatup",
    "synthesis", "moonlight", "morningsun", "shoreup", "shedtail", "healingwish", "lunardance", "finalgambit", "struggle", "pursuit",
    "futuresight", "doomdesire", "wish", "perishsong", "grudge", "spite",
    "snatch", "magiccoat", "allyswitch",
    "afteryou", "quash", "instruct", "growth", "geomancy", "solarbeam", "solarblade", "skullbash",
    "razorwind", "skyattack", "meteorbeam", "fly", "dig", "dive", "bounce", "phantomforce",
    "shadowforce", "skydrop", "freezeshock", "iceburn", "uproar", "sketch", "mimic", "tidyup",
    "rapidspin", "defog", "courtchange", "mortalspin", "magneticflux", "gearup", "aromatherapy",
    "healbell", "refresh", "guardswap", "powerswap", "heartswap",
    "skillswap", "roleplay", "entrainment", "simplebeam", "worryseed", "coreenforcer",
    "thief", "covet", "bugbite", "pluck", "incinerate", "recycle", "poltergeist", "stuffcheeks",
    "teatime", "belch", "fling",
    "soak", "forestscurse", "trickortreat", "burnup", "doubleshock", "terastarstorm", "terablast",
}


def _condition_refs(raw):
    """Ids de condições (voláteis, de lado, de campo...) que o golpe aplica."""
    refs = set()

    def collect(d):
        if not isinstance(d, dict):
            return
        for key in ("volatileStatus", "sideCondition", "slotCondition", "pseudoWeather"):
            if d.get(key):
                refs.add(to_id(d[key]))
        collect(d.get("self"))

    collect(raw)
    collect(raw.get("secondary"))
    for s in raw.get("secondaries") or []:
        collect(s)
    return refs


def classify_moves(moves, conditions=None, specials=None):
    """moves: dict id -> dados do Showdown. Retorna o que está pronto e o que falta (com motivos)."""
    from vgc_ai.engine import special_moves as _special  # noqa: F401  (registra golpes e condições deles)
    if conditions is None:
        from vgc_ai.engine import volatiles  # noqa: F401  (registra os voláteis)
        from vgc_ai.engine.conditions import CONDITIONS
        conditions = set(CONDITIONS)
    if specials is None:
        from vgc_ai.engine.special_moves import SPECIAL_MOVES
        specials = set(SPECIAL_MOVES)
    ready_data, ready_special, pending = [], [], {}
    for mid, raw in moves.items():
        if not is_current(raw):
            continue
        name = raw.get("name", mid)
        mid = to_id(name)
        has_handler = mid in specials
        reasons = []
        for k in raw if not has_handler else ():
            if k in SUPPORTED_KEYS or k in DESCRIPTIVE_KEYS:
                continue
            if k == "basePowerCallback" and has_handler:
                continue
            if k == "condition":
                continue                      # avaliado pelas condições referenciadas abaixo
            reasons.append(f"campo `{k}`")
        for ref in sorted(_condition_refs(raw)):
            if ref not in conditions and ref not in CORE_CONDITIONS and not has_handler:
                reasons.append(f"condição `{ref}`")
        if "condition" in raw and not has_handler and not _condition_refs(raw) and not reasons \
                and not any(k in raw for k in ("terrain", "weather")):
            reasons.append("campo `condition` sem condição conhecida")
        if not reasons and mid in SPECIAL_BY_ID and not has_handler:
            reasons.append("regra própria (lista manual)")
        if reasons:
            pending[name] = reasons
        elif has_handler:
            ready_special.append(name)
        else:
            ready_data.append(name)
    by_reason = {}
    for name, rs in pending.items():
        for r in rs:
            by_reason.setdefault(r, []).append(name)
    total = len(ready_data) + len(ready_special) + len(pending)
    return {"total": total, "ready_data": sorted(ready_data), "ready_special": sorted(ready_special),
            "pending": pending, "by_reason": by_reason}


def render_markdown(cls):
    rd, rs, pe = len(cls["ready_data"]), len(cls["ready_special"]), len(cls["pending"])
    lines = ["# Cobertura de golpes", "",
             "Gerado por `python scripts/moves_report.py`. Não edite à mão.", "",
             f"- Golpes no catálogo (Gen 9): **{cls['total']}**",
             f"- Prontos só com os dados: **{rd}**",
             f"- Prontos com regra própria implementada: **{rs}**",
             f"- Pendentes: **{pe}**", ""]
    lines += ["`Prontos só com os dados` assume que o catálogo descreve o golpe por inteiro; golpes com "
              "regra escondida (funções do Showdown) só são detectados pela lista manual.", ""]
    if cls["by_reason"]:
        lines += ["## Pendências por motivo", ""]
        for reason, names in sorted(cls["by_reason"].items(), key=lambda kv: (-len(kv[1]), kv[0])):
            sample = ", ".join(sorted(names)[:15]) + ("..." if len(names) > 15 else "")
            lines.append(f"- {reason} ({len(names)}): {sample}")
        lines.append("")
    return "\n".join(lines)
