"""Codificação para aprendizado: espaço de ações discreto com máscara de legalidade e vetor de
observação (floats) do ponto de vista de um Pokémon. Só motor; independe do algoritmo de IA.

Espaço de ações **por Pokémon** (`ACTION_SIZE` = 37):
    índice = slot_do_golpe * 8 + alvo * 2 + especial    (slot 0..3, alvo 0..3, especial 0/1)  -> 0..31
    (o bit especial é a Terastalização no jogo base e a Mega Evolução no Champions; cada Pokémon só tem uma das duas)
    índice = 32 + posição da reserva entre os não-ativos do time                           -> 32..36
alvo: 0 = adversário do slot 0, 1 = adversário do slot 1, 2 = aliado, 3 = sem escolha/si mesmo.
Struggle usa o slot 0. Em duplas a IA decide um Pokémon por vez (passando `taken_switches`).

Observação (`OBS_SIZE` floats, quase todos em 0..1; estágios em -1..1): campo, o Pokémon que age,
o aliado, os dois adversários, os 4 golpes de quem age (com o que cada um faz: dano esperado, nocaute,
cura, boost, status, campo, Tera) e as reservas. **Informação perfeita:** os
stats dos adversários aparecem; item e ability não.
"""
from vgc_ai.engine.actions import legal_actions, pp_left
from vgc_ai.engine.estimate import expected_damage_fraction
from vgc_ai.engine.teams import TYPES

N_SLOTS = 4
N_TARGETS = 4
MOVE_ACTIONS = N_SLOTS * N_TARGETS * 2
MAX_RESERVES = 5
ACTION_SIZE = MOVE_ACTIONS + MAX_RESERVES

STATUSES = ("par", "slp", "frz", "brn", "psn", "tox")
BOOST_KEYS = ("atk", "def", "spa", "spd", "spe", "accuracy", "evasion")
STAT_KEYS = ("hp", "atk", "def", "spa", "spd", "spe")
WEATHERS = ("sunnyday", "raindance", "sandstorm", "snow", "hail")
TERRAINS = ("electricterrain", "grassyterrain", "mistyterrain", "psychicterrain")
SIDE_CONDS = ("reflect", "lightscreen", "auroraveil", "tailwind", "safeguard", "mist")
HAZARDS = (("stealthrock", 1), ("spikes", 3), ("toxicspikes", 2), ("stickyweb", 1))
CATEGORIES = ("Physical", "Special", "Status")


# ---------------------------------------------------------------------------- ações
def reserve_list(side):
    """Reservas na ordem do time (inclui desmaiadas, para o índice ficar estável)."""
    return [q for q in side.team if q not in side.active]


def target_code(p, target):
    if target is None or target is p:
        return 3
    if target.side is p.side:
        return 2
    return min(target.side.active.index(target), 1) if target in target.side.active else 0


def encode_action(battle, p, action):
    """Índice (0..ACTION_SIZE-1) de uma `Action` legal de `p`."""
    if action.kind == "switch":
        idx = reserve_list(p.side).index(action.switch_to)
        if idx >= MAX_RESERVES:
            raise ValueError("reservas demais para o espaço de ações")
        return MOVE_ACTIONS + idx
    slot = next((i for i, m in enumerate(p.moves) if m.id == action.move.id), 0)
    if slot >= N_SLOTS:
        raise ValueError("golpes demais para o espaço de ações")
    return slot * 8 + target_code(p, action.target) * 2 + int(bool(action.terastallize or action.mega))


def legal_mask(battle, p, taken_switches=(), include_tera=True, include_mega=True, mega_taken=False):
    """(máscara 0/1 de tamanho ACTION_SIZE, dict índice -> Action) das ações legais de `p`."""
    mask = [0] * ACTION_SIZE
    by_index = {}
    for a in legal_actions(battle, p, include_tera=include_tera, include_mega=include_mega,
                           taken_switches=taken_switches, mega_taken=mega_taken):
        i = encode_action(battle, p, a)
        mask[i] = 1
        by_index.setdefault(i, a)
    return mask, by_index


def replacement_mask(battle, side):
    """Máscara de troca forçada (depois de um desmaio): só os índices de reserva vivos.

    Devolve (máscara, dict índice -> Pokémon). Use `observe` com o Pokémon desmaiado para
    descrever o estado (o bloco "ativo" fica vazio e os golpes zerados).
    """
    mask = [0] * ACTION_SIZE
    by_index = {}
    reserves = reserve_list(side)
    for q in battle.available_switches(side):
        i = MOVE_ACTIONS + reserves.index(q)
        if i < ACTION_SIZE:
            mask[i] = 1
            by_index[i] = q
    return mask, by_index


def decode_action(by_index, index):
    """A `Action` do índice escolhido (KeyError se o índice não for legal)."""
    return by_index[index]


# ------------------------------------------------------------------------ observação
def _onehot(value, options):
    return [1.0 if value == o else 0.0 for o in options]


def _types_vec(types):
    return [1.0 if t in types else 0.0 for t in TYPES]


def _mon_block(battle, p, own):
    """Features de um Pokémon em campo; zeros se o slot está vazio."""
    if p is None or p.fainted:
        return [0.0] * _MON_LEN
    stats = [min(1.0, battle.get_stat(p, s) / 400) for s in ("atk", "def", "spa", "spd", "spe")]
    vec = [1.0, p.hp / p.max_hp]
    vec += _types_vec(p.current_types())
    vec += [1.0 if p.terastallized else 0.0]
    vec += _types_vec([p.tera_type] if own and p.tera_type and not p.terastallized else [])
    vec += [1.0 if p.mega_evolved else 0.0,
            1.0 if p.mega is not None and not p.mega_evolved and p.item == p.mega.stone else 0.0]   # já evoluiu | tem a pedra
    vec += [max(-6, min(6, p.boosts.get(k, 0))) / 6 for k in BOOST_KEYS]
    vec += _onehot(p.status, STATUSES)
    vec += stats
    return vec


_MON_LEN = 2 + len(TYPES) + 1 + len(TYPES) + 2 + len(BOOST_KEYS) + len(STATUSES) + 5


def _mon_names(prefix):
    n = [f"{prefix}.presente", f"{prefix}.hp"]
    n += [f"{prefix}.tipo.{t}" for t in TYPES]
    n += [f"{prefix}.terastalizado"]
    n += [f"{prefix}.tera_tipo.{t}" for t in TYPES]
    n += [f"{prefix}.mega_evoluido", f"{prefix}.mega_pedra"]
    n += [f"{prefix}.estagio.{k}" for k in BOOST_KEYS]
    n += [f"{prefix}.status.{s}" for s in STATUSES]
    n += [f"{prefix}.stat.{s}" for s in ("atk", "def", "spa", "spd", "spe")]
    return n


def _side_vec(side):
    vec = [1.0 if c in side.conditions else 0.0 for c in SIDE_CONDS]
    for hazard, top in HAZARDS:
        st = side.conditions.get(hazard)
        vec.append(min(1.0, st.get("layers", 1) / top) if st is not None else 0.0)
    return vec


def _side_names(prefix):
    return [f"{prefix}.{c}" for c in SIDE_CONDS] + [f"{prefix}.{h}" for h, _ in HAZARDS]


def _boosts_of(effect):
    """Dict de estágios de um efeito (`boosts` direto ou `{"boosts": {...}}` do `self_boost`)."""
    if not effect:
        return {}
    return effect.get("boosts", effect) if isinstance(effect.get("boosts", effect), dict) else {}


def raises_own_stats(m):
    """O golpe sobe estágios de quem usa (Swords Dance, Shell Smash, Scale Shot...)."""
    own = _boosts_of(m.boosts) if m.target == "self" else {}
    return any(v > 0 for v in own.values()) or any(v > 0 for v in _boosts_of(m.self_boost).values())


def lowers_target_stats(m):
    """O golpe baixa estágios do alvo (Growl, Screech...); golpes de dano com efeito secundário não contam."""
    return m.category == "Status" and m.target != "self" and any(v < 0 for v in _boosts_of(m.boosts).values())


def changes_field(m):
    """Clima, terreno, condição de lado (barreiras, hazards) ou efeito de campo (Trick Room)."""
    return bool(m.weather or m.terrain or m.side_condition or m.pseudo_weather)


def _move_block(battle, p, slot, foes):
    """Golpe `slot` de `p`: usável, tipo, poder, categoria, precisão, prioridade, PP, dano esperado e nocaute
    contra cada adversário, e o que o golpe faz (cura, boost, status, campo) e se combina com o Tera."""
    if slot >= len(p.moves):
        return [0.0] * _MOVE_LEN
    m = p.moves[slot]
    usable = pp_left(p, m) > 0 and not battle.is_move_disabled(p, m)
    acc = 1.0 if m.accuracy is True else (m.accuracy or 100) / 100
    vec = [1.0 if usable else 0.0]
    vec += _types_vec([m.type])
    vec += [min(1.0, (m.base_power or 0) / 150)]
    vec += _onehot(m.category, CATEGORIES)
    vec += [acc, max(-1.0, min(1.0, m.priority / 3)), pp_left(p, m) / max(1, m.pp)]
    fractions = [expected_damage_fraction(battle, p, f, m) if f is not None and not f.fainted else 0.0 for f in foes]
    vec += [min(1.0, frac) for frac in fractions]
    # nocaute: o dano esperado (com precisão) chega a 95% do HP atual do alvo (mesmo critério da heurística)
    vec += [1.0 if f is not None and not f.fainted and frac * f.max_hp >= f.hp * 0.95 else 0.0
            for f, frac in zip(foes, fractions)]
    tera_ready = battle.can_terastallize(p)
    vec += [1.0 if m.heal else 0.0, 1.0 if raises_own_stats(m) else 0.0, 1.0 if lowers_target_stats(m) else 0.0,
            1.0 if m.status else 0.0, 1.0 if changes_field(m) else 0.0,
            1.0 if tera_ready and m.type == p.tera_type else 0.0]
    return vec


_MOVE_LEN = 1 + len(TYPES) + 1 + len(CATEGORIES) + 3 + 2 + 2 + 6


def _move_names(slot):
    n = [f"golpe{slot}.usavel"] + [f"golpe{slot}.tipo.{t}" for t in TYPES] + [f"golpe{slot}.poder"]
    n += [f"golpe{slot}.cat.{c}" for c in CATEGORIES] + [f"golpe{slot}.precisao", f"golpe{slot}.prioridade",
                                                          f"golpe{slot}.pp", f"golpe{slot}.dano_foe0",
                                                          f"golpe{slot}.dano_foe1", f"golpe{slot}.nocaute_foe0",
                                                          f"golpe{slot}.nocaute_foe1"]
    n += [f"golpe{slot}.{k}" for k in ("cura", "boost_proprio", "reduz_alvo", "status_alvo", "campo", "tipo_tera")]
    return n


def _reserve_block(battle, r, foe0):
    if r is None:
        return [0.0] * (2 + len(TYPES) + 1)
    best = 0.0
    if foe0 is not None and not foe0.fainted and not r.fainted:
        best = max((expected_damage_fraction(battle, r, foe0, m) for m in r.moves), default=0.0)
    return [0.0 if r.fainted else 1.0, r.hp / r.max_hp] + _types_vec(r.current_types()) + [min(1.0, best)]


def _reserve_names(i):
    return [f"reserva{i}.viva", f"reserva{i}.hp"] + [f"reserva{i}.tipo.{t}" for t in TYPES] + [f"reserva{i}.dano_foe0"]


def observe(battle, side_index, p):
    """Vetor de observação (lista de floats, tamanho OBS_SIZE) para o Pokémon `p` do lado dado."""
    own_side, foe_side = battle.sides[side_index], battle.sides[1 - side_index]
    allies = [q for q in own_side.active if q is not None and q is not p]
    ally = allies[0] if allies else None
    foes = (list(foe_side.active) + [None, None])[:2]
    weather = battle.weather()
    vec = _onehot(weather, WEATHERS)
    vec += _onehot(battle.terrain, TERRAINS)
    vec += [1.0 if "trickroom" in battle.pseudo_weather else 0.0]
    vec += _side_vec(own_side) + _side_vec(foe_side)
    vec += [1.0 if battle.rules.terastallization and not own_side.tera_used else 0.0,
            1.0 if battle.rules.terastallization and not foe_side.tera_used else 0.0]
    vec += [1.0 if battle.rules.mega_evolution and not own_side.mega_used else 0.0,
            1.0 if battle.rules.mega_evolution and not foe_side.mega_used else 0.0]
    vec += [len(battle.available_switches(foe_side)) / MAX_RESERVES]
    for mon, own in ((p, True), (ally, True), (foes[0], False), (foes[1], False)):
        vec += _mon_block(battle, mon, own)
    for slot in range(N_SLOTS):                         # quem desmaiou (troca forçada) não tem golpes
        vec += [0.0] * _MOVE_LEN if p.fainted else _move_block(battle, p, slot, foes)
    reserves = (reserve_list(own_side) + [None] * MAX_RESERVES)[:MAX_RESERVES]
    for r in reserves:
        vec += _reserve_block(battle, r, foes[0])
    return vec


def feature_names():
    names = [f"clima.{w}" for w in WEATHERS]
    names += [f"terreno.{t}" for t in TERRAINS] + ["trickroom"]
    names += _side_names("meu_lado") + _side_names("lado_adv")
    names += ["tera_disponivel.meu", "tera_disponivel.adv", "mega_disponivel.meu", "mega_disponivel.adv", "reservas_adv_vivas"]
    for prefix in ("ativo", "aliado", "adv0", "adv1"):
        names += _mon_names(prefix)
    for slot in range(N_SLOTS):
        names += _move_names(slot)
    for i in range(MAX_RESERVES):
        names += _reserve_names(i)
    return names


OBS_SIZE = len(feature_names())
