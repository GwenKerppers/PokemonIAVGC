"""Poder base e dano final: ganchos base_power e modify_damage."""
from vgc_ai.engine.registry import AbilityBase, ability


def _bp_flag(name, flag, num, den=1, **attrs):
    @ability(name, **attrs)
    class _Flag(AbilityBase):
        def on_attacker_base_power(self, ctx):
            if ctx.move.flags.get(flag):
                ctx.chain_modify(num, den)
    return _Flag


_bp_flag("Iron Fist", "punch", 4915, 4096)
_bp_flag("Strong Jaw", "bite", 3, 2)
_bp_flag("Mega Launcher", "pulse", 3, 2)
_bp_flag("Sharpness", "slicing", 3, 2)


@ability("Technician")
class Technician(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.relay <= 60:
            ctx.chain_modify(3, 2)


@ability("Reckless")
class Reckless(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.move.recoil or ctx.move.has_crash_damage:
            ctx.chain_modify(4915, 4096)


@ability("Tough Claws")
class ToughClaws(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.battle.makes_contact(ctx.move, ctx.attacker, ctx.defender):
            ctx.chain_modify(5325, 4096)


@ability("Punk Rock", breakable=True)
class PunkRock(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.move.flags.get("sound"):
            ctx.chain_modify(5325, 4096)

    def on_defender_modify_damage(self, ctx):
        if ctx.move.flags.get("sound"):
            ctx.chain_modify(1, 2)


@ability("Sheer Force")
class SheerForce(AbilityBase):
    def on_modify_move(self, ctx):
        m = ctx.move
        if m.secondaries or m.secondary:
            m.secondary = None
            m.secondaries = None
            m.self_effect = None
            m.has_sheer_force = True

    def on_attacker_base_power(self, ctx):
        if ctx.move.has_sheer_force:
            ctx.chain_modify(5325, 4096)


@ability("Sand Force", pending="")
class SandForce(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.battle.weather() == "sandstorm" and ctx.move.type in ("Rock", "Ground", "Steel"):
            ctx.chain_modify(5325, 4096)

    def on_immunity(self, ctx):
        if ctx.relay == "sandstorm":
            return False


@ability("Toxic Boost")
class ToxicBoost(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.attacker.status in ("psn", "tox") and ctx.move.category == "Physical":
            ctx.chain_modify(3, 2)


@ability("Flare Boost")
class FlareBoost(AbilityBase):
    def on_attacker_base_power(self, ctx):
        if ctx.attacker.status == "brn" and ctx.move.category == "Special":
            ctx.chain_modify(3, 2)


@ability("Rivalry")
class Rivalry(AbilityBase):
    def on_attacker_base_power(self, ctx):
        a, d = ctx.attacker, ctx.defender
        if "N" in (a.gender, d.gender):
            return
        ctx.chain_modify(5120, 4096) if a.gender == d.gender else ctx.chain_modify(3072, 4096)


# ---------------------------------------------------------------- dano final
def _reduce_super_effective(name, **attrs):
    @ability(name, **attrs)
    class _Reduce(AbilityBase):
        def on_defender_modify_damage(self, ctx):
            if ctx.type_mod > 0:
                ctx.chain_modify(3072, 4096)
    return _Reduce


_reduce_super_effective("Filter", breakable=True)
_reduce_super_effective("Solid Rock", breakable=True)
_reduce_super_effective("Prism Armor")


def _full_hp_halve(name, **attrs):
    @ability(name, **attrs)
    class _FullHp(AbilityBase):
        def on_defender_modify_damage(self, ctx):
            if ctx.defender.hp >= ctx.defender.max_hp:
                ctx.chain_modify(1, 2)
    return _FullHp


_full_hp_halve("Multiscale", breakable=True)
_full_hp_halve("Shadow Shield")


@ability("Fluffy", breakable=True)
class Fluffy(AbilityBase):
    def on_defender_modify_damage(self, ctx):
        mod = 1.0
        if ctx.move.type == "Fire":
            mod *= 2
        if ctx.battle.makes_contact(ctx.move, ctx.attacker, ctx.defender):
            mod /= 2
        if mod != 1:
            ctx.chain_modify(mod)


@ability("Ice Scales", breakable=True)
class IceScales(AbilityBase):
    def on_defender_modify_damage(self, ctx):
        if ctx.move.category == "Special":
            ctx.chain_modify(1, 2)


@ability("Friend Guard", breakable=True)
class FriendGuard(AbilityBase):
    def on_defender_ally_modify_damage(self, ctx):
        ctx.chain_modify(3072, 4096)


@ability("Tinted Lens")
class TintedLens(AbilityBase):
    def on_attacker_modify_damage(self, ctx):
        if ctx.type_mod < 0:
            ctx.chain_modify(2)


@ability("Neuroforce")
class Neuroforce(AbilityBase):
    def on_attacker_modify_damage(self, ctx):
        if ctx.type_mod > 0:
            ctx.chain_modify(5120, 4096)


@ability("Sniper")
class Sniper(AbilityBase):
    def on_attacker_modify_damage(self, ctx):
        if ctx.crit:
            ctx.chain_modify(3, 2)
