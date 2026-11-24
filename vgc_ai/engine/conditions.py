"""Condições de campo: telas, hazards, Mist, Lucky Chant.

Cada condição é um objeto com ganchos `on_<evento>`, como as abilities. O motor
chama esses ganchos depois dos das abilities. `ctx.cond_side` é o lado dono da
condição (None para condições de campo inteiro).
"""
from vgc_ai.engine import typechart

CONDITIONS = {}

# duração em turnos (None = permanece) e máximo de camadas
DURATIONS = {"fairylock": 2, "wideguard": 1, "quickguard": 1, "matblock": 1, "craftyshield": 1, "tailwind": 4, "reflect": 5, "lightscreen": 5, "auroraveil": 5, "safeguard": 5,
             "mist": 5, "luckychant": 5, "trickroom": 5, "gravity": 5, "magicroom": 5,
             "wonderroom": 5}
MAX_LAYERS = {"spikes": 3, "toxicspikes": 2}

# duração padrão (em turnos) dos voláteis de 1 turno; os demais definem em `start`
VOLATILE_TURNS = {"magiccoat": 1, "followme": 1, "ragepowder": 1, "helpinghand": 1, "focuspunch": 1, "beakblast": 1,
                  "shelltrap": 1, "roost": 1, "magnetrise": 5, "healblock": 5, "lockon": 2,
                  "protect": 1, "kingsshield": 1, "spikyshield": 1, "banefulbunker": 1,
                  "obstruct": 1, "silktrap": 1, "burningbulwark": 1, "endure": 1, "flinch": 1,
                  "stall": 2}


class ConditionBase:
    id = ""
    name = ""

    def can_add(self, battle, target, source):
        """False impede o volátil de ser aplicado."""
        return True

    def start(self, battle, target, source, state, effect):
        """Chamado ao aplicar o volátil; pode preencher `state`. False cancela."""
        return True

    def end(self, battle, pokemon, state):
        """Chamado quando a contagem de turnos do volátil acaba."""


def condition(name):
    def deco(cls):
        from vgc_ai.engine.registry import to_id
        cls.id = to_id(name)
        cls.name = name
        CONDITIONS[cls.id] = cls()
        return cls
    return deco


def _screen(name, categories):
    @condition(name)
    class _Screen(ConditionBase):
        def on_modify_damage(self, ctx):
            a, d, m = ctx.attacker, ctx.defender, ctx.move
            if d is None or a is d or ctx.cond_side is not d.side or ctx.crit:
                return
            if m.category not in categories:
                return
            ab = ctx.battle.ability_of(a)
            if ab and getattr(ab, "ignores_screens", False):
                return
            if len(ctx.cond_side.active) > 1:
                ctx.chain_modify(2732, 4096)
            else:
                ctx.chain_modify(1, 2)
    return _Screen


_screen("Reflect", ("Physical",))
_screen("Light Screen", ("Special",))
_screen("Aurora Veil", ("Physical", "Special"))


@condition("Mist")
class Mist(ConditionBase):
    def on_try_boost(self, ctx):
        me, src = ctx.subject, ctx.source
        if me.side is not ctx.cond_side or src is None or src is me:
            return
        for k in [k for k, v in ctx.relay.items() if v < 0]:
            del ctx.relay[k]


@condition("Lucky Chant")
class LuckyChant(ConditionBase):
    def on_critical_hit(self, ctx):
        if ctx.defender is not None and ctx.defender.side is ctx.cond_side:
            return False


def _hazard_immune(b, p):
    return b.has_item(p, "heavydutyboots")


@condition("Stealth Rock")
class StealthRock(ConditionBase):
    def on_switch_in(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.side is not ctx.cond_side or _hazard_immune(b, p):
            return
        eff = typechart.effectiveness("Rock", p.types)
        b.damage(p, p.max_hp * eff / 8, effect="stealthrock", effect_type="hazard")


@condition("Spikes")
class Spikes(ConditionBase):
    AMOUNTS = [0, 3, 4, 6]       # em 24avos do HP máximo

    def on_switch_in(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.side is not ctx.cond_side or _hazard_immune(b, p) or not b.is_grounded(p):
            return
        layers = ctx.cond_state.get("layers", 1)
        b.damage(p, p.max_hp * self.AMOUNTS[layers] / 24, effect="spikes", effect_type="hazard")


@condition("Toxic Spikes")
class ToxicSpikes(ConditionBase):
    def on_switch_in(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.side is not ctx.cond_side or not b.is_grounded(p):
            return
        if p.has_type("Poison"):
            del ctx.cond_side.conditions["toxicspikes"]
            b.log(f"{p.name} absorveu os Toxic Spikes.")
            return
        if _hazard_immune(b, p):
            return
        status = "tox" if ctx.cond_state.get("layers", 1) >= 2 else "psn"
        b.set_status(p, status, effect="toxicspikes")


@condition("Sticky Web")
class StickyWeb(ConditionBase):
    def on_switch_in(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.side is not ctx.cond_side or _hazard_immune(b, p) or not b.is_grounded(p):
            return
        foes = b.foes(p)
        b.boost(p, {"spe": -1}, source=foes[0] if foes else None, effect="stickyweb")


# --------------------------------------------------------------------------- status
@condition("par")
class Paralysis(ConditionBase):
    def on_before_move(self, ctx):
        if ctx.battle.chance(1, 4):
            ctx.battle.log(f"{ctx.subject.name} está paralisado e não consegue se mover!")
            return False


@condition("slp")
class Sleep(ConditionBase):
    def on_before_move(self, ctx):
        p, b = ctx.subject, ctx.battle
        ab = b.ability_of(p)
        dec = 2 if ab and ab.id == "earlybird" else 1
        p.status_state["turns"] = p.status_state.get("turns", 1) - dec
        if p.status_state["turns"] <= 0:
            b.cure_status(p, "acordou")
            return
        b.log(f"{p.name} está dormindo.")
        if ctx.move is not None and ctx.move.sleep_usable:
            return
        return False


@condition("frz")
class Freeze(ConditionBase):
    def on_before_move(self, ctx):
        p, b, m = ctx.subject, ctx.battle, ctx.move
        if m is not None and m.flags.get("defrost"):
            b.cure_status(p, "descongelou")
            return
        if b.chance(1, 5):
            b.cure_status(p, "descongelou")
            return
        b.log(f"{p.name} está congelado.")
        return False

    def on_defender_damaging_hit(self, ctx):
        m, d = ctx.move, ctx.defender
        if m.thaws_target or (m.type == "Fire" and m.id != "polarflare"):
            ctx.battle.cure_status(d, "descongelou")


# ------------------------------------------------- proteção de lado (1 turno)
def _side_guard(name, blocks):
    @condition(name)
    class _Guard(ConditionBase):
        def on_try_hit(self, ctx):
            a, d, m = ctx.attacker, ctx.defender, ctx.move
            if d is None or a is d or ctx.cond_side is not d.side:
                return
            if blocks(ctx.battle, a, d, m):
                ctx.battle.log(f"{d.name} foi protegido por {name}.")
                return False
    return _Guard


_side_guard("Wide Guard", lambda b, a, d, m: m.target in ("allAdjacent", "allAdjacentFoes"))
_side_guard("Quick Guard", lambda b, a, d, m: b.get_priority(a, m) > 0)
_side_guard("Mat Block", lambda b, a, d, m: m.category != "Status")
_side_guard("Crafty Shield", lambda b, a, d, m: m.category == "Status" and m.target not in ("all", "allySide", "foeSide"))
