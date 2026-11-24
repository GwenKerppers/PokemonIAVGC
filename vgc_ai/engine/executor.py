"""Execução de um golpe: alvos, precisão, dano, efeitos e custos.

Cobre tudo que é guiado pelos dados do catálogo (campos do Showdown). Golpes com
regra própria (Protect, Fake Out, Knock Off...) entram em um registro de casos
especiais em uma etapa seguinte; `scripts/moves_report.py` lista quais são.
"""
from dataclasses import dataclass, field

from vgc_ai.engine.damage import calc_damage
from vgc_ai.engine.modifiers import modify
from vgc_ai.engine.registry import to_id
from vgc_ai.engine.special_moves import SPECIAL_MOVES

FIELD_TARGETS = ("allySide", "foeSide", "all", "allyTeam", "foeTeam")

# golpes de dois turnos: carga no 1º turno, ataque no 2º
#   invuln: volátil de semi-invulnerabilidade; skip: climas que pulam a carga; boost: ganho na carga
CHARGE_MOVES = {
    "solarbeam": {"skip": ("sunnyday", "desolateland")},
    "solarblade": {"skip": ("sunnyday", "desolateland")},
    "skyattack": {}, "razorwind": {}, "freezeshock": {}, "iceburn": {}, "geomancy": {},
    "skullbash": {"boost": {"def": 1}},
    "meteorbeam": {"boost": {"spa": 1}},
    "electroshot": {"skip": ("raindance", "primordialsea"), "boost": {"spa": 1}},
    "fly": {"invuln": "fly"}, "bounce": {"invuln": "bounce"}, "dig": {"invuln": "dig"},
    "dive": {"invuln": "dive"}, "phantomforce": {"invuln": "phantomforce"},
    "shadowforce": {"invuln": "shadowforce"},
}
INVULNERABLE = ("fly", "bounce", "dig", "dive", "phantomforce", "shadowforce")


def _skip_charge(battle, charge):
    return bool(charge.get("skip")) and battle.weather() in charge["skip"]


def _power_herb(battle, attacker):
    """Power Herb pula o turno de carga (e é gasto)."""
    if battle.has_item(attacker, "powerherb"):
        battle.use_item(attacker)
        return True
    return False


def _start_charge(battle, attacker, move, charge, targets):
    attacker.volatiles["twoturnmove"] = {"move": move.id, "turns": None, "source": attacker,
                                         "target": targets[0] if targets else None}
    if charge.get("invuln"):
        attacker.volatiles[charge["invuln"]] = {"turns": None, "source": attacker}
    battle.log(f"{attacker.name} começou a carregar {move.name}.")


def _cancel_charge(attacker):
    attacker.volatiles.pop("twoturnmove", None)
    for v in INVULNERABLE:
        attacker.volatiles.pop(v, None)
CRIT_DENOM = {1: 24, 2: 8, 3: 2}


@dataclass
class HitResult:
    target: object
    damage: int = 0
    hits: int = 0
    crit: bool = False
    type_mod: int = 0
    missed: bool = False
    immune: bool = False
    blocked: bool = False
    success: bool = False


@dataclass
class MoveResult:
    move: object
    attacker: object
    hits: list = field(default_factory=list)
    failed: bool = False
    reason: str = ""
    self_switch: bool = False
    force_switch: list = field(default_factory=list)

    @property
    def total_damage(self):
        return sum(h.damage for h in self.hits)


def _round_half_up(x):
    return int(x + 0.5)


# --------------------------------------------------------------------------- alvos
def resolve_targets(battle, attacker, move, chosen=None):
    t = move.target
    foes, allies = battle.foes(attacker), battle.allies(attacker)
    if t == "self":
        return [attacker]
    if t == "allAdjacentFoes":
        return foes
    if t == "allAdjacent":
        return foes + allies
    if t in FIELD_TARGETS:
        return []
    if t == "scripted":
        h = SPECIAL_MOVES.get(move.id)
        target = h.scripted_target(battle, attacker, move) if h and hasattr(h, "scripted_target") else None
        return [target] if target is not None else []
    if t == "adjacentAlly":
        return [chosen] if chosen in allies else allies[:1]
    if t == "adjacentAllyOrSelf":
        return [chosen] if chosen in allies + [attacker] else [attacker]
    if t == "allies":
        return [attacker] + allies
    if t in ("normal", "any", "adjacentFoe", "randomNormal", "scripted"):
        pool = foes + (allies if t in ("normal", "any") else [])
        if t == "randomNormal" or chosen is None or chosen.fainted or chosen not in pool + [attacker]:
            if not foes:
                return []
            chosen = battle.rng.choice(foes)
        if t in ("normal", "any", "adjacentFoe") and not move.tracks_target:
            aab = battle.ability_of(attacker)
            if not (aab and getattr(aab, "ignores_redirect", False)):
                chosen = battle.run_event("redirect_target", attacker=attacker, defender=chosen,
                                          move=move, relay=chosen)
        return [chosen]
    return foes[:1]


def _deduct_pp(battle, attacker, move, targets):
    if not attacker.pp:
        attacker.pp = {m.id: m.pp for m in attacker.moves}
    if move.id not in attacker.pp:
        return
    amount = 1
    for t in targets:
        if t is not attacker and t.side is not attacker.side:
            ab = battle.ability_of(t)
            amount += getattr(ab, "extra_pp_use", 0) if ab else 0
    attacker.pp[move.id] = max(0, attacker.pp[move.id] - amount)


# ------------------------------------------------------------------------ principal
def run_move(battle, attacker, move, chosen_target=None):
    """Tenta agir: confere sono, paralisia, confusão, flinch, Taunt... e então usa o golpe."""
    attacker.move_actions += 1
    if not battle.before_move(attacker, move):
        _cancel_charge(attacker)
        res = MoveResult(move, attacker)
        battle.run_event("after_move", subject=attacker, attacker=attacker, move=move)
        return _fail(res, "before_move")
    return use_move(battle, attacker, move, chosen_target)


def _stall_ok(battle, attacker):
    """Protect e afins: 1/3 de chance a cada uso seguido (1/9, 1/27...)."""
    st = attacker.volatiles.get("stall")
    if st is not None:
        counter = st.get("counter", 3)
        if counter < 729 and not battle.chance(1, counter):
            attacker.volatiles.pop("stall", None)
            return False
        st["counter"] = min(counter * 3, 729)
        st["turns"] = 2
    else:
        attacker.volatiles["stall"] = {"counter": 3, "turns": 2, "source": attacker}
    return True


def use_move(battle, attacker, move, chosen_target=None, deduct_pp=True):
    move = battle.prepare_move(attacker, move)
    handler = SPECIAL_MOVES.get(move.id)
    if handler is not None and hasattr(handler, "on_modify_move"):
        handler.on_modify_move(battle, attacker, move)
    battle.get_priority(attacker, move)          # marca Prankster/Gale Wings/Triage no golpe
    if move.ignore_ability:
        battle.move_ignores_ability = attacker
    try:
        res = _use_move(battle, attacker, move, handler, chosen_target, deduct_pp)
    finally:
        battle.move_ignores_ability = None
    attacker.moved_this_turn = True
    attacker.last_move_failed = res.failed
    battle.turn_moves.append(move.id)
    battle.last_move_used = move.id
    if res.failed and handler is not None and hasattr(handler, "on_fail"):
        handler.on_fail(battle, attacker, move)
    elif not res.failed and handler is not None and hasattr(handler, "on_success"):
        handler.on_success(battle, attacker, move, res)
    if not attacker.fainted or res.hits:
        battle.run_event("after_move", subject=attacker, attacker=attacker, move=move,
                         damage=res.total_damage, hits=res.hits)
    battle.update_all()
    return res


def _use_move(battle, attacker, move, handler, chosen_target, deduct_pp):
    res = MoveResult(move, attacker)
    if attacker.fainted:
        return _fail(res, "attacker fainted")
    if battle.run_event("try_move", attacker=attacker, move=move, relay=True) is False:
        return _fail(res, "try_move")
    w = battle.weather()
    if move.category != "Status" and (
            (w == "desolateland" and move.type == "Water")
            or (w == "primordialsea" and move.type == "Fire")):
        return _fail(res, "weather")

    charge = CHARGE_MOVES.get(move.id)
    stored = attacker.volatiles.get("twoturnmove")
    second_turn = bool(charge and stored and stored.get("move") == move.id)
    if second_turn and chosen_target is None:
        chosen_target = stored.get("target")
    targets = [t for t in resolve_targets(battle, attacker, move, chosen_target) if not t.fainted]
    if deduct_pp and not second_turn:
        _deduct_pp(battle, attacker, move, targets)
    attacker.last_move = move.id
    if handler is not None and not handler.on_try(battle, attacker, move, targets):
        _cancel_charge(attacker)
        return _fail(res, "on_try")
    if move.stalling_move and not _stall_ok(battle, attacker):
        return _fail(res, "stall")
    if charge:
        if second_turn:
            _cancel_charge(attacker)
        else:
            if charge.get("boost"):                   # o ganho da carga vale mesmo se ela for pulada
                battle.boost(attacker, charge["boost"], attacker, move.id)
            if not _skip_charge(battle, charge) and not _power_herb(battle, attacker):
                _start_charge(battle, attacker, move, charge, targets)
                return res                            # turno de carga: sem dano nem falha
    if handler is not None and hasattr(handler, "deferred"):
        ok = handler.deferred(battle, attacker, move, targets)
        res.failed = not ok
        return res
    if handler is not None and hasattr(handler, "calls_move"):
        called = handler.calls_move(battle, attacker, move)
        if called is None:
            return _fail(res, "calls_move")
        inner = use_move(battle, attacker, called, chosen_target, deduct_pp=False)
        res.hits, res.failed, res.reason = inner.hits, inner.failed, inner.reason
        res.self_switch, res.force_switch = inner.self_switch, inner.force_switch
        return res
    battle.run_event("prepare_hit", subject=attacker, attacker=attacker, move=move)

    any_success = False
    if move.target in FIELD_TARGETS:
        any_success = _field_effect(battle, attacker, move, handler)
        if not any_success:
            res.failed = True
    else:
        if not targets:
            return _fail(res, "no target")
        spread = len(targets) > 1 and move.target in ("allAdjacent", "allAdjacentFoes")
        for t in targets:
            hr = _hit_target(battle, attacker, t, move, spread, handler)
            res.hits.append(hr)
            any_success = any_success or hr.success
        if move.force_switch:
            res.force_switch = [h.target for h in res.hits if h.success]
        if not any_success:
            res.failed = True

    if any_success and move.self_effect:
        se = move.self_effect
        if "chance" not in se or battle.chance(se["chance"], 100):
            _apply_self(battle, attacker, se, move)
    if any_success and move.self_boost:
        _apply_self(battle, attacker, move.self_boost, move)
    if any_success and move.self_switch:
        res.self_switch = move.self_switch if isinstance(move.self_switch, str) else True
    total = res.total_damage
    if move.recoil and total and not attacker.fainted:
        amount = max(1, _round_half_up(total * move.recoil[0] / move.recoil[1]))
        battle.damage(attacker, amount, source=attacker, effect="recoil", effect_type="other")
    if (move.mind_blown_recoil or move.chloroblast_recoil) and not attacker.fainted:
        battle.damage(attacker, _round_half_up(attacker.max_hp / 2), source=attacker,
                      effect=move.id, effect_type="move")
    if move.struggle_recoil and not attacker.fainted:
        battle.damage(attacker, _round_half_up(attacker.max_hp / 4), source=attacker,
                      effect="struggle", effect_type="other")
    if not any_success and move.has_crash_damage and not attacker.fainted:
        battle.damage(attacker, attacker.max_hp // 2, source=attacker, effect="crash",
                      effect_type="other")
    if move.selfdestruct == "always" or (move.selfdestruct == "ifHit" and any_success):
        if not attacker.fainted:
            battle.faint(attacker, source=attacker, effect_type="move")
    return res


def _fail(res, reason):
    res.failed = True
    res.reason = reason
    return res


# ------------------------------------------------------------------------- um alvo
def _substitute_blocks(battle, attacker, target, move):
    """O Substitute do alvo intercepta o golpe? (som, bypasssub e Infiltrator passam)"""
    if target is attacker or "substitute" not in target.volatiles:
        return False
    if move.flags.get("bypasssub"):
        return False
    aab = battle.ability_of(attacker)
    return not (aab and getattr(aab, "ignores_screens", False))


def _hit_target(battle, attacker, target, move, spread, handler=None):
    hr = HitResult(target)
    if target is not attacker:
        if battle.run_event("try_hit", attacker=attacker, defender=target, move=move) is False:
            hr.blocked = True
            return hr
        if not battle.check_move_immunity(move, attacker, target):
            hr.immune = True
            return hr
        if move.ohko and target.level > attacker.level:
            hr.immune = True
            return hr
        acc = _accuracy(battle, attacker, target, move)
        if acc is not True and not battle.chance(acc, 100):
            hr.missed = True
            battle.run_event("miss", subject=attacker, attacker=attacker, defender=target, move=move)
            return hr

    if move.category == "Status":
        if _substitute_blocks(battle, attacker, target, move):
            hr.blocked = True
            return hr
        hr.success = _apply_status_move(battle, attacker, target, move, handler)
        return hr

    total_hits = _hit_count(battle, move, attacker)
    for i in range(total_hits):
        if target.fainted or attacker.fainted:
            break
        if i > 0 and move.multiaccuracy and target is not attacker:
            acc = _accuracy(battle, attacker, target, move)
            if acc is not True and not battle.chance(acc, 100):
                break
        move.hit_number = i + 1
        crit = False if (move.ohko or move.damage_fixed) else _is_crit(battle, attacker, target, move)
        dmg, tm = _damage(battle, attacker, target, move, spread, crit, handler)
        if dmg is None:                                   # golpe com cálculo próprio falhou
            hr.blocked = hr.hits == 0
            break
        if handler is not None and hasattr(handler, "cap_damage"):
            dmg = handler.cap_damage(battle, attacker, target, move, dmg)
            if dmg <= 0:                                  # False Swipe com o alvo em 1 HP
                hr.hits += 1
                continue
        if _substitute_blocks(battle, attacker, target, move):
            sub = target.volatiles["substitute"]
            dealt = min(dmg, sub["hp"])
            sub["hp"] -= dmg
            hr.hits += 1
            hr.damage += dealt
            hr.type_mod = tm
            battle.record_hit(attacker, target, move, dealt)
            if sub["hp"] <= 0:
                del target.volatiles["substitute"]
                battle.log(f"O substituto de {target.name} quebrou.")
            if move.drain:
                amount = max(1, -(-dealt * move.drain[0] // move.drain[1]))      # arredonda para cima
                battle.heal(attacker, amount, source=target, effect="drain")
            continue
        hp_before = target.hp
        actual = battle.damage(target, dmg, source=attacker, effect=move.id, effect_type="move",
                               move=move)
        if not actual:
            break
        hr.hits += 1
        hr.damage += actual
        hr.crit = hr.crit or crit
        hr.type_mod = tm
        battle.record_hit(attacker, target, move, actual)
        battle.run_event("damaging_hit", attacker=attacker, defender=target, move=move,
                         damage=actual, crit=crit, hp_before=hp_before, type_mod=tm)
        if move.drain:
            amount = max(1, _round_half_up(actual * move.drain[0] / move.drain[1]))
            battle.heal(attacker, amount, source=target, effect="drain")
        _secondaries(battle, attacker, target, move)
    hr.success = hr.hits > 0
    if hr.success and not target.fainted and "substitute" not in target.volatiles:
        _apply_move_effects(battle, attacker, target, move, handler)
    return hr


def _damage(battle, attacker, target, move, spread, crit, handler=None):
    if handler is not None and hasattr(handler, "damage_callback"):
        return handler.damage_callback(battle, attacker, target, move), 0
    if move.ohko:
        return target.hp, 0
    if move.damage_fixed == "level":
        return attacker.level, 0
    if move.damage_fixed:
        return int(move.damage_fixed), 0
    return calc_damage(battle, attacker, target, move, crit=crit, spread=spread)


def _is_crit(battle, attacker, target, move):
    if not battle.can_crit(move, attacker, target):
        return False
    if move.will_crit:
        return True
    ratio = battle.get_crit_ratio(move, attacker, target)
    denom = 1 if ratio >= 4 else CRIT_DENOM.get(ratio, 24)
    return battle.chance(1, denom)


def _hit_count(battle, move, attacker=None):
    mh = move.multihit
    if not mh:
        return 1
    if isinstance(mh, int):
        return mh
    lo, hi = mh
    if (lo, hi) == (2, 5):
        if attacker is not None and battle.has_item(attacker, "loadeddice"):
            return battle.rng.choice([4, 5])          # Loaded Dice: no mínimo 4 acertos
        return battle.rng.choice([2, 2, 2, 3, 3, 3, 4, 5])
    return battle.rng.randint(lo, hi)


def _accuracy(battle, attacker, target, move):
    if move.ohko:
        base = 20 if (move.ohko == "Ice" and not attacker.has_type("Ice")) else 30
        base += attacker.level - target.level
        return battle.run_event("accuracy", attacker=attacker, defender=target, move=move, relay=base)
    return battle.get_accuracy(move, attacker, target)


# ---------------------------------------------------------------------------- efeitos
def _secondaries(battle, attacker, target, move):
    secs = battle.run_event("modify_secondaries", attacker=attacker, defender=target,
                            move=move, relay=list(move.get_secondaries()))
    for s in secs:
        ch = s.get("chance")
        if ch is not None and not battle.chance(ch, 100):
            continue
        if s.get("self"):
            _apply_self(battle, attacker, s["self"], move)
        if target.fainted:
            continue
        if s.get("boosts"):
            battle.boost(target, s["boosts"], source=attacker, effect=move.id, move=move)
        if s.get("status"):
            battle.set_status(target, s["status"], source=attacker, effect=move.id, move=move)
        if s.get("volatileStatus"):
            battle.add_volatile(target, s["volatileStatus"], source=attacker, effect=move.id, move=move)


def _apply_self(battle, attacker, eff, move):
    if eff.get("boosts"):
        battle.boost(attacker, eff["boosts"], source=attacker, effect=move.id)
    if eff.get("volatileStatus"):
        battle.add_volatile(attacker, eff["volatileStatus"], source=attacker, effect=move.id)


def _apply_move_effects(battle, attacker, target, move, handler=None):
    """Efeitos fixos de um golpe que causa dano (status/volátil/boosts no alvo)."""
    if handler is not None and hasattr(handler, "on_hit"):
        handler.on_hit(battle, attacker, target, move)
    if handler is not None and handler.skip_generic:
        return
    if move.boosts:
        battle.boost(target, move.boosts, source=attacker, effect=move.id, move=move)
    if move.status:
        battle.set_status(target, move.status, source=attacker, effect=move.id, move=move)
    if move.volatile_status:
        battle.add_volatile(target, move.volatile_status, source=attacker, effect=move.id, move=move)


def _apply_status_move(battle, attacker, target, move, handler=None):
    ok = False
    if handler is not None and hasattr(handler, "on_hit"):
        ok |= bool(handler.on_hit(battle, attacker, target, move))
        if handler.skip_generic:
            return ok
    if move.boosts:
        mv = None if target is attacker else move
        ok |= bool(battle.boost(target, move.boosts, source=attacker, effect=move.id, move=mv))
    if move.status:
        ok |= battle.set_status(target, move.status, source=attacker, effect=move.id, move=move)
    if move.volatile_status:
        ok |= battle.add_volatile(target, move.volatile_status, source=attacker,
                                  effect=move.id, move=move)
    if move.heal:
        amount = modify(target.max_hp, move.heal[0], move.heal[1])
        ok |= bool(battle.heal(target, amount, source=attacker, effect=move.id))
    if move.self_switch and battle.available_switches(attacker.side):
        ok = True                                  # Baton Pass, Teleport: só falham sem reserva
    return ok


def _field_effect(battle, attacker, move, handler=None):
    ok = False
    if handler is not None and hasattr(handler, "on_hit_field"):
        ok |= bool(handler.on_hit_field(battle, attacker, move))
    if move.weather:
        ok |= battle.set_weather(to_id(move.weather), attacker, move.id)
    if move.terrain:
        ok |= battle.set_terrain(to_id(move.terrain), attacker, move.id)
    if move.pseudo_weather:
        ok |= battle.add_pseudo_weather(to_id(move.pseudo_weather), attacker)
    if move.side_condition:
        cond = to_id(move.side_condition)
        if cond == "auroraveil" and battle.weather() not in ("snow", "hail"):
            return ok
        if move.target == "foeSide":
            sides = [s for s in battle.sides if s is not attacker.side]
        else:
            sides = [attacker.side]
        for s in sides:
            ok |= battle.add_side_condition(s, cond, attacker)
    return ok
