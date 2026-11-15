"""Abilities que tornam o portador imune a um tipo/categoria de golpe."""
from vgc_ai.engine.registry import AbilityBase, ability


def _absorb(name, move_type, *, heal=None, boosts=None, pending="", redirect=False):
    @ability(name, breakable=True, pending=pending)
    class _Absorb(AbilityBase):
        if redirect:
            def on_any_redirect_target(self, ctx):
                m, holder = ctx.move, ctx.holder
                if holder is ctx.attacker or holder.fainted:
                    return
                if m.type == move_type and m.target in ("normal", "any"):
                    return holder

        def on_defender_try_hit(self, ctx):
            m, me, b = ctx.move, ctx.defender, ctx.battle
            if ctx.attacker is me or m.type != move_type:
                return
            done = False
            if heal:
                done = bool(b.heal(me, me.max_hp * heal[0] // heal[1], me, self.id))
            if boosts:
                done = bool(b.boost(me, boosts, me, self.id))
            if not done:
                b.log(f"{me.name} é imune ({self.name}).")
            return False
    return _Absorb


_absorb("Volt Absorb", "Electric", heal=(1, 4))
_absorb("Water Absorb", "Water", heal=(1, 4))
_absorb("Earth Eater", "Ground", heal=(1, 4))
_absorb("Motor Drive", "Electric", boosts={"spe": 1})
_absorb("Sap Sipper", "Grass", boosts={"atk": 1})
_absorb("Well-Baked Body", "Fire", boosts={"def": 2})
_absorb("Lightning Rod", "Electric", boosts={"spa": 1}, redirect=True)
_absorb("Storm Drain", "Water", boosts={"spa": 1}, redirect=True)


@ability("Dry Skin", breakable=True)
class DrySkin(AbilityBase):
    def on_defender_try_hit(self, ctx):
        m, me, b = ctx.move, ctx.defender, ctx.battle
        if ctx.attacker is me or m.type != "Water":
            return
        if not b.heal(me, me.max_hp // 4, me, self.id):
            b.log(f"{me.name} é imune (Dry Skin).")
        return False

    def on_defender_base_power(self, ctx):
        if ctx.move.type == "Fire":
            ctx.chain_modify(5120, 4096)

    def on_weather(self, ctx):
        b, me = ctx.battle, ctx.subject
        if ctx.effect in ("raindance", "primordialsea"):
            b.heal(me, me.max_hp // 8, effect=self.id)
        elif ctx.effect in ("sunnyday", "desolateland"):
            b.damage(me, me.max_hp // 8, effect=self.id, effect_type="weather")


@ability("Flash Fire", breakable=True)
class FlashFire(AbilityBase):
    def on_defender_try_hit(self, ctx):
        m, me, b = ctx.move, ctx.defender, ctx.battle
        if ctx.attacker is me or m.type != "Fire":
            return
        if "flashfire" not in me.volatiles:
            me.volatiles["flashfire"] = {}
            b.log(f"{me.name} ativou Flash Fire!")
        return False

    def _boost(self, ctx):
        if "flashfire" in ctx.subject.volatiles and ctx.move and ctx.move.type == "Fire":
            ctx.chain_modify(3, 2)

    on_modify_atk = _boost
    on_modify_spa = _boost


@ability("Soundproof", breakable=True)
class Soundproof(AbilityBase):
    def on_defender_try_hit(self, ctx):
        if ctx.attacker is not ctx.defender and ctx.move.flags.get("sound"):
            ctx.battle.log(f"{ctx.defender.name} é imune a som (Soundproof).")
            return False


@ability("Bulletproof", breakable=True)
class Bulletproof(AbilityBase):
    def on_defender_try_hit(self, ctx):
        if ctx.attacker is not ctx.defender and ctx.move.flags.get("bullet"):
            ctx.battle.log(f"{ctx.defender.name} é imune a projéteis (Bulletproof).")
            return False


@ability("Wind Rider", breakable=True)
class WindRider(AbilityBase):
    def on_any_side_condition_start(self, ctx):
        if ctx.effect == "tailwind" and ctx.holder.side is ctx.side:
            ctx.battle.boost(ctx.holder, {"atk": 1}, ctx.holder, self.id)

    def on_defender_try_hit(self, ctx):
        me, b = ctx.defender, ctx.battle
        if ctx.attacker is not me and ctx.move.flags.get("wind"):
            if not b.boost(me, {"atk": 1}, me, self.id):
                b.log(f"{me.name} é imune a vento (Wind Rider).")
            return False


@ability("Overcoat", breakable=True)
class Overcoat(AbilityBase):
    """Imune a pó (regra no motor) e a dano de clima."""

    def on_immunity(self, ctx):
        if ctx.relay in ("sandstorm", "hail"):
            return False


def _dazzling(name):
    @ability(name, breakable=True)
    class _Dazzling(AbilityBase):
        """Bloqueia golpes com prioridade contra o portador e seus aliados."""

        def _block(self, ctx):
            m, atk, holder = ctx.move, ctx.attacker, ctx.holder
            if atk is None or atk.side is holder.side:
                return
            if m.target in ("foeSide", "allySide", "all", "self"):
                return
            if ctx.battle.get_priority(atk, m) > 0:
                ctx.battle.log(f"{holder.name} bloqueou o golpe prioritário ({self.name}).")
                return False

        on_defender_try_hit = _block
        on_defender_ally_try_hit = _block
    return _Dazzling


for _n in ("Dazzling", "Queenly Majesty", "Armor Tail"):
    _dazzling(_n)
