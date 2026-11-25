"""Golpes com regra própria (o que os dados do catálogo não descrevem).

Um golpe é registrado com @special_move("Nome") numa classe `MoveHandler`. Ganchos
opcionais (todos recebem `battle` primeiro):

- on_try(battle, attacker, move, targets) -> False faz o golpe falhar
- on_modify_move(battle, attacker, move)  -> altera a cópia do golpe (tipo, poder...)
- base_power(battle, attacker, target, move) -> poder base calculado
- damage_callback(battle, attacker, target, move) -> dano fixo (None = falha)
- on_hit(battle, attacker, target, move) -> efeito extra no alvo (True/False = sucesso)
- on_hit_field(battle, attacker, move) -> efeito de campo (golpes com alvo `all`)
- skip_generic = True ignora os efeitos genéricos dos dados (status/boosts/volátil)
"""
from vgc_ai.engine.modifiers import modify
from vgc_ai.engine.registry import to_id

SPECIAL_MOVES = {}


class MoveHandler:
    skip_generic = False

    def on_try(self, battle, attacker, move, targets):
        return True


def special_move(*names):
    def deco(cls):
        obj = cls()
        for n in names:
            SPECIAL_MOVES[to_id(n)] = obj
        return cls
    return deco


HAZARDS = ("spikes", "toxicspikes", "stealthrock", "stickyweb")
SCREENS = ("reflect", "lightscreen", "auroraveil", "safeguard", "mist")


# ------------------------------------------------------------------ primeiro turno
@special_move("Fake Out", "First Impression", "Mat Block")
class FirstTurnOnly(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        return attacker.move_actions <= 1


# ---------------------------------------------------------------------- Substitute
@special_move("Substitute")
class SubstituteMove(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        cost = attacker.max_hp // 4
        return "substitute" not in attacker.volatiles and attacker.hp > cost and attacker.max_hp > 1

    def on_hit(self, battle, attacker, target, move):
        cost = attacker.max_hp // 4
        battle.direct_damage(attacker, cost)
        attacker.volatiles["substitute"] = {"hp": cost, "source": attacker, "turns": None}
        battle.log(f"{attacker.name} criou um substituto.")
        return True


# ------------------------------------------------------------------ stats / cura
@special_move("Belly Drum")
class BellyDrum(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return attacker.hp * 2 > attacker.max_hp and attacker.boosts["atk"] < 6 and attacker.max_hp > 1

    def on_hit(self, battle, attacker, target, move):
        battle.direct_damage(attacker, attacker.max_hp // 2)
        battle.boost(attacker, {"atk": 12}, attacker, "bellydrum")
        return True


@special_move("Acupressure")
class Acupressure(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        stats = [s for s, v in target.boosts.items() if v < 6]
        if not stats:
            return False
        battle.boost(target, {battle.rng.choice(stats): 2}, attacker, "acupressure")
        return True


@special_move("Haze")
class Haze(MoveHandler):
    def on_hit_field(self, battle, attacker, move):
        for p in battle.active_pokemon():
            p.boosts = {k: 0 for k in p.boosts}
        battle.log("Todas as mudanças de estágio foram eliminadas.")
        return True


@special_move("Clear Smog")
class ClearSmog(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        if not target.fainted:
            target.boosts = {k: 0 for k in target.boosts}


@special_move("Rest")
class Rest(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        ab = battle.ability_of(attacker)
        return attacker.status != "slp" and not (ab and ab.id == "comatose")

    def on_hit(self, battle, attacker, target, move):
        if attacker.hp == attacker.max_hp:
            return False
        old_status, old_state = attacker.status, attacker.status_state
        attacker.status, attacker.status_state = None, {}          # Rest substitui qualquer status
        if not battle.set_status(attacker, "slp", source=attacker, effect="rest"):
            attacker.status, attacker.status_state = old_status, old_state
            return False
        attacker.status_state["turns"] = 3
        battle.heal(attacker, attacker.max_hp, effect="rest")
        return True


@special_move("Pain Split")
class PainSplit(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        avg = max(1, (attacker.hp + target.hp) // 2)
        attacker.hp = min(avg, attacker.max_hp)
        target.hp = min(avg, target.max_hp)
        return True


def _weather_heal(factors):
    class _H(MoveHandler):
        def on_hit(self, battle, attacker, target, move):
            f = factors.get(battle.weather(), factors["default"])
            return bool(battle.heal(attacker, modify(attacker.max_hp, f), effect=move.id))
    return _H


special_move("Moonlight", "Morning Sun", "Synthesis")(_weather_heal(
    {"default": 0.5, "sunnyday": 0.667, "desolateland": 0.667, "raindance": 0.25,
     "primordialsea": 0.25, "sandstorm": 0.25, "hail": 0.25, "snow": 0.25}))
special_move("Shore Up")(_weather_heal({"default": 0.5, "sandstorm": 0.667}))


@special_move("Growth")
class Growth(MoveHandler):
    def on_modify_move(self, battle, attacker, move):
        if battle.weather() in ("sunnyday", "desolateland"):
            move.boosts = {"atk": 2, "spa": 2}


# ---------------------------------------------------------------- dano calculado
@special_move("Super Fang", "Nature's Madness", "Ruination")
class HalfHp(MoveHandler):
    def damage_callback(self, battle, attacker, target, move):
        return max(1, target.hp // 2)


@special_move("Endeavor")
class Endeavor(MoveHandler):
    def damage_callback(self, battle, attacker, target, move):
        return target.hp - attacker.hp if target.hp > attacker.hp else None


@special_move("Final Gambit")
class FinalGambit(MoveHandler):
    def damage_callback(self, battle, attacker, target, move):
        return attacker.hp


# ------------------------------------------------------------------ hazards / Defog
def _clear_conditions(battle, side, ids):
    removed = False
    for cid in ids:
        removed |= battle.remove_side_condition(side, cid)
    return removed


@special_move("Defog")
class Defog(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        foe_side = target.side
        removed = _clear_conditions(battle, foe_side, SCREENS + HAZARDS)
        removed |= _clear_conditions(battle, attacker.side, HAZARDS)
        if battle.terrain:
            battle.clear_terrain()
            removed = True
        return removed


@special_move("Rapid Spin", "Mortal Spin")
class RapidSpin(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        _clear_conditions(battle, attacker.side, HAZARDS)
        for v in ("leechseed", "partiallytrapped"):
            attacker.volatiles.pop(v, None)


# ------------------------------------------------------------------ poder base
def _hp_scaled(bp, p):
    a = p.hp * 4096 // p.max_hp
    return max(1, ((bp * (100 * a) + 2047) // 4096) // 100)


@special_move("Facade")
class Facade(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if attacker.status and attacker.status != "slp" else move.base_power


@special_move("Venoshock")
class Venoshock(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if target.status in ("psn", "tox") else move.base_power


@special_move("Hex")
class Hex(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        ab = battle.ability_of(target)
        asleep = target.status or (ab and ab.id == "comatose")
        return move.base_power * 2 if asleep else move.base_power


@special_move("Brine")
class Brine(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if target.hp * 2 <= target.max_hp else move.base_power


@special_move("Acrobatics")
class Acrobatics(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if not attacker.item or battle.ignoring_item(attacker) else move.base_power


@special_move("Low Kick", "Grass Knot")
class WeightBased(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        w = battle.get_weight(target)
        for limit, bp in ((100, 20), (250, 40), (500, 60), (1000, 80), (2000, 100)):
            if w < limit:
                return bp
        return 120


@special_move("Heavy Slam", "Heat Crash")
class WeightRatio(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        a, t = battle.get_weight(attacker), max(1, battle.get_weight(target))
        ratio = a / t
        if ratio >= 5:
            return 120
        if ratio >= 4:
            return 100
        if ratio >= 3:
            return 80
        if ratio >= 2:
            return 60
        return 40


@special_move("Gyro Ball")
class GyroBall(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        a, t = battle.get_stat(attacker, "spe"), battle.get_stat(target, "spe")
        return min(150, int(25 * t / a) + 1)


@special_move("Electro Ball")
class ElectroBall(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        ratio = battle.get_stat(attacker, "spe") // max(1, battle.get_stat(target, "spe"))
        return {0: 40, 1: 60, 2: 80, 3: 120}.get(ratio, 150)


@special_move("Eruption", "Water Spout", "Dragon Energy")
class HpScaled150(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return _hp_scaled(150, attacker)


@special_move("Wring Out", "Crush Grip")
class HpScaled120(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return _hp_scaled(120, target)


@special_move("Flail", "Reversal")
class Flail(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        ratio = attacker.hp * 48 // attacker.max_hp
        for limit, bp in ((1, 200), (4, 150), (9, 100), (16, 80), (32, 40)):
            if ratio <= limit:
                return bp
        return 20


@special_move("Stored Power", "Power Trip")
class StoredPower(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return 20 + 20 * sum(v for v in attacker.boosts.values() if v > 0)


@special_move("Punishment")
class Punishment(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return min(200, 60 + 20 * sum(v for v in target.boosts.values() if v > 0))


@special_move("Return", "Frustration")
class FriendshipMoves(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return 102                                     # amizade máxima (Return) / mínima (Frustration)


@special_move("Weather Ball")
class WeatherBall(MoveHandler):
    TYPES = {"sunnyday": "Fire", "desolateland": "Fire", "raindance": "Water",
             "primordialsea": "Water", "sandstorm": "Rock", "hail": "Ice", "snow": "Ice"}

    def on_modify_move(self, battle, attacker, move):
        t = self.TYPES.get(battle.weather())
        if t:
            move.type = t
            move.base_power *= 2


@special_move("Terrain Pulse")
class TerrainPulse(MoveHandler):
    TYPES = {"electricterrain": "Electric", "grassyterrain": "Grass", "mistyterrain": "Fairy",
             "psychicterrain": "Psychic"}

    def on_modify_move(self, battle, attacker, move):
        t = self.TYPES.get(battle.terrain)
        if t and battle.is_grounded(attacker):
            move.type = t
            move.base_power *= 2


@special_move("Triple Axel")
class TripleAxel(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return 20 * getattr(move, "hit_number", 1)


@special_move("Triple Kick")
class TripleKick(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return 10 * getattr(move, "hit_number", 1)


# ============================================================ histórico do turno
def _recent_damage_from_foe(attacker, categories):
    for src, cat, dmg, _mid in reversed(attacker.attacked_by):
        if cat in categories and src.side is not attacker.side and not src.fainted:
            return src, dmg
    return None, 0


@special_move("Sucker Punch", "Thunderclap")
class SuckerPunch(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        t = targets[0] if targets else None
        act = battle.current_actions.get(t) if t is not None else None
        if t is None or not battle.will_move(t) or act is None or act.kind != "move":
            return False
        if act.move is None or act.move.category == "Status" or "mustrecharge" in t.volatiles:
            return False
        return True


def _counter(categories, factor):
    class _C(MoveHandler):
        def scripted_target(self, battle, attacker, move):
            return _recent_damage_from_foe(attacker, categories)[0]

        def damage_callback(self, battle, attacker, target, move):
            dmg = _recent_damage_from_foe(attacker, categories)[1]
            return max(1, int(dmg * factor)) if dmg else None
    return _C


special_move("Counter")(_counter(("Physical",), 2))
special_move("Mirror Coat")(_counter(("Special",), 2))
special_move("Metal Burst")(_counter(("Physical", "Special"), 1.5))


@special_move("Avalanche", "Revenge")
class Avalanche(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        hurt = any(src is target and dmg > 0 for src, _c, dmg, _m in attacker.attacked_by)
        return move.base_power * 2 if hurt else move.base_power


@special_move("Assurance")
class Assurance(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if target.hurt_this_turn > 0 else move.base_power


@special_move("Payback")
class Payback(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if target.moved_this_turn else move.base_power


@special_move("Round")
class Round(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if "round" in battle.turn_moves else move.base_power


@special_move("Fusion Bolt", "Fusion Flare")
class Fusion(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        other = "fusionflare" if move.id == "fusionbolt" else "fusionbolt"
        return move.base_power * 2 if other in battle.turn_moves else move.base_power


@special_move("Stomping Tantrum", "Temper Flare")
class StompingTantrum(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if attacker.last_move_failed else move.base_power


@special_move("Echoed Voice")
class EchoedVoice(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        ps = battle.pseudo_weather.get("echoedvoice")
        if ps:
            ps["mult"] = min(5, ps["mult"] + 1)
            ps["turns"] = 2
        else:
            battle.pseudo_weather["echoedvoice"] = {"turns": 2, "mult": 1}
        return True

    def base_power(self, battle, attacker, target, move):
        return move.base_power * battle.pseudo_weather.get("echoedvoice", {}).get("mult", 1)


@special_move("Fury Cutter")
class FuryCutter(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        hits = attacker.volatiles.get("furycutter", {}).get("hits", 0)
        return min(160, move.base_power * 2 ** hits)

    def on_success(self, battle, attacker, move, res):
        st = attacker.volatiles.setdefault("furycutter", {"hits": 0, "source": attacker})
        st["hits"] = min(4, st["hits"] + 1)
        st["turns"] = 2

    def on_fail(self, battle, attacker, move):
        attacker.volatiles.pop("furycutter", None)


@special_move("Rollout", "Ice Ball")
class Rollout(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        st = attacker.volatiles.get("rollout", {})
        bp = move.base_power * 2 ** st.get("hits", 0)
        return bp * 2 if "defensecurl" in attacker.volatiles else bp

    def on_success(self, battle, attacker, move, res):
        st = attacker.volatiles.setdefault("rollout", {"hits": 0, "source": attacker})
        st["hits"] += 1
        st["move"] = move.id
        st["turns"] = 2
        if st["hits"] >= 5:
            attacker.volatiles.pop("rollout", None)

    def on_fail(self, battle, attacker, move):
        attacker.volatiles.pop("rollout", None)


@special_move("Last Respects")
class LastRespects(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        fallen = sum(1 for q in attacker.side.team if q is not attacker and q.fainted)
        return move.base_power + 50 * fallen


@special_move("Rage Fist")
class RageFist(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return min(350, move.base_power + 50 * attacker.times_attacked)


@special_move("Hard Press")
class HardPress(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return _hp_scaled(100, target)


@special_move("Infernal Parade")
class InfernalParade(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power * 2 if target.status else move.base_power


def _terrain_power(terrain, grounded_side):
    class _T(MoveHandler):
        def base_power(self, battle, attacker, target, move):
            who = target if grounded_side == "target" else attacker
            if battle.terrain == terrain and battle.is_grounded(who):
                return move.base_power * 2 if grounded_side == "target" else int(move.base_power * 1.5)
            return move.base_power
    return _T


special_move("Rising Voltage")(_terrain_power("electricterrain", "target"))
special_move("Psyblade")(_terrain_power("electricterrain", "attacker"))
special_move("Expanding Force")(_terrain_power("psychicterrain", "attacker"))
special_move("Misty Explosion")(_terrain_power("mistyterrain", "attacker"))


@special_move("Magnitude")
class Magnitude(MoveHandler):
    TABLE = ((5, 10), (15, 30), (35, 50), (65, 70), (85, 90), (95, 110))

    def base_power(self, battle, attacker, target, move):
        roll = battle.rng.randrange(100)
        for limit, bp in self.TABLE:
            if roll < limit:
                return bp
        return 150


def _cure_and_double(status):
    class _H(MoveHandler):
        def base_power(self, battle, attacker, target, move):
            return move.base_power * 2 if target.status == status else move.base_power

        def on_hit(self, battle, attacker, target, move):
            if target.status == status:
                battle.cure_status(target, move.id)
    return _H


special_move("Wake-Up Slap")(_cure_and_double("slp"))
special_move("Smelling Salts")(_cure_and_double("par"))


@special_move("False Swipe")
class FalseSwipe(MoveHandler):
    def cap_damage(self, battle, attacker, target, move, dmg):
        return min(dmg, target.hp - 1)


def _lose_type(type_name):
    class _H(MoveHandler):
        def on_try(self, battle, attacker, move, targets):
            return attacker.has_type(type_name)

        def on_success(self, battle, attacker, move, res):
            if type_name in attacker.types:
                attacker.types.remove(type_name)
                battle.log(f"{attacker.name} perdeu o tipo {type_name}.")
    return _H


special_move("Double Shock")(_lose_type("Electric"))
special_move("Burn Up")(_lose_type("Fire"))


# ===================================================================== ordem
@special_move("After You")
class AfterYou(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        from vgc_ai.engine.turn import turn_reorder
        return turn_reorder(battle, target, "next")


@special_move("Quash")
class Quash(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        from vgc_ai.engine.turn import turn_reorder
        return turn_reorder(battle, target, "last")


# =============================================== preparo antes do turno (Focus Punch...)
@special_move("Focus Punch")
class FocusPunch(MoveHandler):
    def before_turn(self, battle, p, move):
        p.volatiles["focuspunch"] = {"lost": False, "turns": 1, "source": p}

    def on_try(self, battle, attacker, move, targets):
        return not attacker.volatiles.get("focuspunch", {}).get("lost", False)


@special_move("Beak Blast")
class BeakBlast(MoveHandler):
    def before_turn(self, battle, p, move):
        p.volatiles["beakblast"] = {"turns": 1, "source": p}


@special_move("Shell Trap")
class ShellTrap(MoveHandler):
    def before_turn(self, battle, p, move):
        p.volatiles["shelltrap"] = {"got_hit": False, "turns": 1, "source": p}

    def on_try(self, battle, attacker, move, targets):
        return attacker.volatiles.get("shelltrap", {}).get("got_hit", False)


# ======================================================= times, tipos e habilidades
@special_move("Heal Bell", "Aromatherapy")
class HealBell(MoveHandler):
    def on_hit_field(self, battle, attacker, move):
        cured = False
        for p in attacker.side.team:
            if p.fainted or not p.status:
                continue
            ab = battle.ability_of(p)
            if move.id == "healbell" and ab and ab.id == "soundproof" and p in battle.active_pokemon():
                continue
            cured |= battle.cure_status(p, move.id)
        return cured


@special_move("Refresh")
class Refresh(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        if attacker.status in ("brn", "par", "psn", "tox"):
            return battle.cure_status(attacker, "refresh")
        return False


def _set_type(types, only_add=False, name=""):
    class _H(MoveHandler):
        def on_hit(self, battle, attacker, target, move):
            if target.fainted or target.terastallized:
                return False
            if only_add:
                if any(t in target.types for t in types):
                    return False
                if len(target.types) >= 3:
                    return False
                target.types.append(types[0])
            else:
                if target.types == list(types):
                    return False
                target.types = list(types)
            battle.log(f"{target.name} agora é do tipo {'/'.join(target.types)}.")
            return True
    return _H


special_move("Soak")(_set_type(["Water"]))
special_move("Magic Powder")(_set_type(["Psychic"]))
special_move("Forest's Curse")(_set_type(["Grass"], only_add=True))
special_move("Trick-or-Treat")(_set_type(["Ghost"], only_add=True))


def _set_ability(new_id, mode):
    from vgc_ai.engine.abilities.kos_and_copies import NO_COPY
    from vgc_ai.engine.registry import ABILITIES

    def can_change(ab_id):
        ab = ABILITIES.get(ab_id)
        return bool(ab_id) and ab_id not in NO_COPY and (ab is None or ab.suppressible)

    class _H(MoveHandler):
        def on_hit(self, battle, attacker, target, move):
            if mode == "fixed":
                if target.ability == new_id or not can_change(target.ability):
                    return False
                target.ability = new_id
                who = target
            elif mode == "entrain":
                if not can_change(attacker.ability) or not can_change(target.ability) \
                        or target.ability == attacker.ability:
                    return False
                target.ability = attacker.ability
                who = target
            elif mode == "roleplay":
                if not can_change(attacker.ability) or not can_change(target.ability) \
                        or target.ability == attacker.ability:
                    return False
                attacker.ability = target.ability
                who = attacker
            else:                                          # swap
                if not can_change(attacker.ability) or not can_change(target.ability):
                    return False
                attacker.ability, target.ability = target.ability, attacker.ability
                battle.run_event("switch_in", subject=attacker, only=attacker)
                who = target
            battle.log(f"{who.name} agora tem {who.ability}.")
            battle.run_event("switch_in", subject=who, only=who)
            return True
    return _H


special_move("Simple Beam")(_set_ability("simple", "fixed"))
special_move("Worry Seed")(_set_ability("insomnia", "fixed"))
special_move("Entrainment")(_set_ability(None, "entrain"))
special_move("Role Play")(_set_ability(None, "roleplay"))
special_move("Skill Swap")(_set_ability(None, "swap"))


@special_move("Core Enforcer")
class CoreEnforcer(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        if target.moved_this_turn and "gastroacid" not in target.volatiles:
            target.volatiles["gastroacid"] = {"source": attacker, "turns": None}


def _plus_minus_boost(boosts):
    class _H(MoveHandler):
        def on_hit_field(self, battle, attacker, move):
            ok = False
            for p in battle.active_pokemon():
                if p.side is attacker.side and p.ability in ("plus", "minus") and battle.ability_of(p):
                    ok |= bool(battle.boost(p, dict(boosts), attacker, move.id))
            return ok
    return _H


special_move("Magnetic Flux")(_plus_minus_boost({"def": 1, "spd": 1}))
special_move("Gear Up")(_plus_minus_boost({"atk": 1, "spa": 1}))


def _swap_boosts(stats):
    class _H(MoveHandler):
        def on_hit(self, battle, attacker, target, move):
            for s in stats:
                attacker.boosts[s], target.boosts[s] = target.boosts[s], attacker.boosts[s]
            return True
    return _H


special_move("Guard Swap")(_swap_boosts(("def", "spd")))
special_move("Power Swap")(_swap_boosts(("atk", "spa")))
special_move("Heart Swap")(_swap_boosts(("atk", "def", "spa", "spd", "spe", "accuracy", "evasion")))


@special_move("Psych Up")
class PsychUp(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        attacker.boosts = dict(target.boosts)
        return True


# ============================================================ golpes de dois turnos
@special_move("Solar Beam", "Solar Blade", "Sky Attack", "Razor Wind", "Freeze Shock", "Ice Burn",
              "Geomancy", "Skull Bash", "Meteor Beam", "Electro Shot", "Fly", "Bounce", "Dig", "Dive",
              "Phantom Force", "Shadow Force")
class ChargeMove(MoveHandler):
    """A mecânica (carga no 1º turno, ataque no 2º) está em executor.CHARGE_MOVES."""


@special_move("Lock-On")
class LockOnMove(MoveHandler):
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        attacker.volatiles["lockon"] = {"target": target, "source": attacker, "turns": 2}
        return True


# ================================================================ condições de posição
@special_move("Wish")
class Wish(MoveHandler):
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        side = attacker.side
        slot = side.active.index(attacker)

        def heal(b, s, sl, st):
            p = s.active[sl]
            if p is not None and not p.fainted:
                b.heal(p, st["hp"], effect="wish")
        return battle.add_slot_condition(side, slot, "wish",
                                         {"turns": 2, "hp": attacker.max_hp // 2, "on_end": heal})


def _healing_wish(cid):
    class _H(MoveHandler):
        skip_generic = True

        def on_try(self, battle, attacker, move, targets):
            return bool(battle.available_switches(attacker.side))

        def on_hit(self, battle, attacker, target, move):
            slot = attacker.side.active.index(attacker)
            return battle.add_slot_condition(attacker.side, slot, cid, {"turns": None})

        def on_success(self, battle, attacker, move, res):
            if not attacker.fainted:
                battle.faint(attacker)
    return _H


special_move("Healing Wish")(_healing_wish("healingwish"))
special_move("Lunar Dance")(_healing_wish("lunardance"))


@special_move("Revival Blessing")
class RevivalBlessing(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return any(q.fainted for q in attacker.side.team)

    def on_hit(self, battle, attacker, target, move):
        q = next(q for q in attacker.side.team if q.fainted)
        q.fainted = False
        q.hp = max(1, q.max_hp // 2)
        q.status, q.status_state = None, {}
        battle.log(f"{q.name} foi revivido!")
        return True


def _future_move():
    class _F(MoveHandler):
        def deferred(self, battle, attacker, move, targets):
            target = targets[0] if targets else None
            if target is None:
                return False
            stored = move.copy()
            stored.flags = {"futuremove": 1}
            stored.is_external = True

            def hit(b, side, slot, st):
                from vgc_ai.engine.executor import _hit_target   # import tardio: evita ciclo
                t = side.active[slot]
                if t is not None and not t.fainted:
                    _hit_target(b, st["source"], t, st["move"], False, None)
            slot = target.side.active.index(target)
            return battle.add_slot_condition(target.side, slot, "futuremove",
                                             {"turns": 3, "on_end": hit, "source": attacker,
                                              "move": stored})
    return _F


special_move("Future Sight", "Doom Desire")(_future_move())


# ============================================================== golpes que chamam golpes
BANNED_COPY = {
    "assist", "belch", "bestow", "celebrate", "chatter", "circlethrow", "copycat", "counter",
    "covet", "destinybond", "detect", "dragontail", "endure", "feint", "focuspunch", "followme",
    "helpinghand", "holdhands", "kingsshield", "matblock", "mefirst", "metronome", "mimic",
    "mirrorcoat", "mirrormove", "naturepower", "protect", "ragepowder", "roar", "sketch",
    "sleeptalk", "snatch", "spikyshield", "spotlight", "struggle", "switcheroo", "thief",
    "transform", "trick", "whirlwind", "banefulbunker", "obstruct", "silktrap", "burningbulwark",
}
BANNED_SLEEP_TALK = {
    "assist", "belch", "bide", "bounce", "copycat", "dig", "dive", "fly", "focuspunch", "mefirst",
    "metronome", "mirrormove", "naturepower", "phantomforce", "shadowforce", "skullbash", "skydrop",
    "sleeptalk", "solarbeam", "solarblade", "razorwind", "skyattack", "freezeshock", "iceburn",
    "meteorbeam", "geomancy", "electroshot", "uproar", "beakblast", "shelltrap", "chatter",
}
BANNED_INSTRUCT = {"instruct", "focuspunch", "beakblast", "shelltrap", "struggle", "transform",
                   "mimic", "sketch", "bide", "kingsshield", "sleeptalk"}


def _as_called(move):
    c = move.copy()
    c.is_external = True
    return c


@special_move("Metronome")
class Metronome(MoveHandler):
    def calls_move(self, battle, attacker, move):
        pool = sorted((m for m in battle.catalog_moves.values()
                       if not m.no_metronome and m.id != "metronome"), key=lambda m: m.id)
        return _as_called(battle.rng.choice(pool)) if pool else None


@special_move("Copycat")
class Copycat(MoveHandler):
    def calls_move(self, battle, attacker, move):
        last = battle.last_move_used
        if not last or last in BANNED_COPY:
            return None
        m = battle.catalog_moves.get(last)
        if m is None:
            for p in battle.active_pokemon():
                m = next((x for x in p.moves if x.id == last), None)
                if m:
                    break
        return _as_called(m) if m else None


def _asleep(battle, p):
    ab = battle.ability_of(p)
    return p.status == "slp" or bool(ab and ab.id == "comatose")


@special_move("Sleep Talk")
class SleepTalk(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        return _asleep(battle, attacker)

    def calls_move(self, battle, attacker, move):
        pool = [m for m in attacker.moves if m.id not in BANNED_SLEEP_TALK and not m.no_sleep_talk]
        return _as_called(battle.rng.choice(pool)) if pool else None


@special_move("Snore")
class Snore(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        return _asleep(battle, attacker)


@special_move("Instruct")
class Instruct(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        m = next((x for x in target.moves if x.id == target.last_move), None)
        if m is None or m.id in BANNED_INSTRUCT or target.pp.get(m.id, m.pp) <= 0:
            return False
        from vgc_ai.engine.executor import use_move
        use_move(battle, target, _as_called(m), None, deduct_pp=True)
        return True


# ==================================================================== trocas e posições
@special_move("Shed Tail")
class ShedTail(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return (attacker.hp * 2 > attacker.max_hp and "substitute" not in attacker.volatiles
                and bool(battle.available_switches(attacker.side)))

    def on_hit(self, battle, attacker, target, move):
        cost = attacker.max_hp // 2
        battle.direct_damage(attacker, cost)
        attacker.pending_carry = {"volatiles": {"substitute": {"hp": cost, "source": None, "turns": None}}}
        return True


@special_move("Court Change")
class CourtChange(MoveHandler):
    IDS = ("spikes", "toxicspikes", "stealthrock", "stickyweb", "reflect", "lightscreen",
           "auroraveil", "tailwind", "mist", "safeguard", "luckychant")

    def on_hit_field(self, battle, attacker, move):
        mine = attacker.side
        other = next(s for s in battle.sides if s is not mine)
        moved = False
        for cid in self.IDS:
            a, b = mine.conditions.pop(cid, None), other.conditions.pop(cid, None)
            if a:
                other.conditions[cid] = a
                moved = True
            if b:
                mine.conditions[cid] = b
                moved = True
        return moved


@special_move("Ally Switch")
class AllySwitch(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return bool(battle.allies(attacker))

    def on_hit(self, battle, attacker, target, move):
        ally = battle.allies(attacker)[0]
        act = attacker.side.active
        i, j = act.index(attacker), act.index(ally)
        act[i], act[j] = act[j], act[i]
        battle.log(f"{attacker.name} trocou de lugar com {ally.name}.")
        return True


# ======================================================== Stockpile, Power Trick, Curse...
def _release_stockpile(battle, p):
    st = p.volatiles.pop("stockpile", None)
    if st:
        battle.boost(p, {"def": -st["def"], "spd": -st["spd"]}, p, "stockpile")


@special_move("Stockpile")
class Stockpile(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return attacker.volatiles.get("stockpile", {}).get("layers", 0) < 3

    def on_hit(self, battle, attacker, target, move):
        st = attacker.volatiles.setdefault("stockpile", {"layers": 0, "def": 0, "spd": 0,
                                                         "turns": None, "source": attacker})
        st["layers"] += 1
        applied = battle.boost(attacker, {"def": 1, "spd": 1}, attacker, "stockpile")
        st["def"] += applied.get("def", 0)
        st["spd"] += applied.get("spd", 0)
        return True


@special_move("Spit Up")
class SpitUp(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        return attacker.volatiles.get("stockpile", {}).get("layers", 0) > 0

    def base_power(self, battle, attacker, target, move):
        return 100 * attacker.volatiles.get("stockpile", {}).get("layers", 0)

    def on_success(self, battle, attacker, move, res):
        _release_stockpile(battle, attacker)


@special_move("Swallow")
class Swallow(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return attacker.volatiles.get("stockpile", {}).get("layers", 0) > 0

    def on_hit(self, battle, attacker, target, move):
        layers = attacker.volatiles["stockpile"]["layers"]
        frac = {1: 0.25, 2: 0.5, 3: 1.0}[layers]
        battle.heal(attacker, modify(attacker.max_hp, frac), effect="swallow")
        _release_stockpile(battle, attacker)
        return True


@special_move("Power Trick")
class PowerTrick(MoveHandler):
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        if "powertrick" in attacker.volatiles:
            del attacker.volatiles["powertrick"]
        else:
            attacker.volatiles["powertrick"] = {"turns": None, "source": attacker}
        return True


@special_move("Curse")
class CurseMove(MoveHandler):
    skip_generic = True

    def on_modify_move(self, battle, attacker, move):
        if not attacker.has_type("Ghost"):
            move.target = "self"

    def on_hit(self, battle, attacker, target, move):
        if attacker.has_type("Ghost"):
            if "curse" in target.volatiles:
                return False
            battle.direct_damage(attacker, attacker.max_hp // 2)
            target.volatiles["curse"] = {"source": attacker, "turns": None}
            return True
        return bool(battle.boost(attacker, {"atk": 1, "def": 1, "spe": -1}, attacker, "curse"))


@special_move("Throat Chop")
class ThroatChopMove(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        battle.add_volatile(target, "throatchop", source=attacker, effect=move.id, move=move)


@special_move("Perish Song")
class PerishSongMove(MoveHandler):
    def on_hit_field(self, battle, attacker, move):
        added = False
        for p in battle.active_pokemon():
            ab = battle.ability_of(p)
            if ab and ab.id == "soundproof":
                continue
            added |= battle.add_volatile(p, "perishsong", source=attacker, effect=move.id)
        return added


@special_move("Sparkling Aria")
class SparklingAria(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        if target.status == "brn":
            battle.cure_status(target, move.id)


@special_move("Beat Up")
class BeatUp(MoveHandler):
    @staticmethod
    def _eligible(attacker):
        return [q for q in attacker.side.team if q is attacker or (not q.fainted and not q.status)]

    def on_modify_move(self, battle, attacker, move):
        move.multihit = max(1, len(self._eligible(attacker)))

    def base_power(self, battle, attacker, target, move):
        el = self._eligible(attacker)
        p = el[min(getattr(move, "hit_number", 1) - 1, len(el) - 1)]
        return 5 + p.base_stats.get("atk", p.stats["atk"] // 2) // 10


@special_move("Water Shuriken")
class WaterShuriken(MoveHandler):
    def base_power(self, battle, attacker, target, move):
        return move.base_power


@special_move("Aura Wheel")
class AuraWheel(MoveHandler):
    def on_modify_move(self, battle, attacker, move):
        move.type = "Dark" if attacker.species.endswith("Hangry") else "Electric"


from vgc_ai.engine import item_moves  # noqa: E402,F401  (golpes que dependem de itens)
from vgc_ai.engine import copy_moves, situational_moves  # noqa: E402,F401  (Mimic, Transform, Spite...)
