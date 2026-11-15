"""Prioridade e precisão."""
from vgc_ai.engine.registry import AbilityBase, ability


@ability("Prankster")
class Prankster(AbilityBase):
    def on_modify_priority(self, ctx):
        if ctx.move.category == "Status":
            ctx.move.prankster_boosted = True
            return ctx.relay + 1


@ability("Gale Wings")
class GaleWings(AbilityBase):
    def on_modify_priority(self, ctx):
        me = ctx.attacker
        if ctx.move.type == "Flying" and me.hp == me.max_hp:
            return ctx.relay + 1


@ability("Triage")
class Triage(AbilityBase):
    def on_modify_priority(self, ctx):
        if ctx.move.flags.get("heal"):
            return ctx.relay + 3


@ability("Compound Eyes")
class CompoundEyes(AbilityBase):
    def on_attacker_accuracy(self, ctx):
        if ctx.relay is not True:
            ctx.chain_modify(5325, 4096)


@ability("Victory Star")
class VictoryStar(AbilityBase):
    def on_attacker_accuracy(self, ctx):
        if ctx.relay is not True:
            ctx.chain_modify(4506, 4096)

    def on_attacker_ally_accuracy(self, ctx):
        if ctx.relay is not True:
            ctx.chain_modify(4506, 4096)


@ability("No Guard")
class NoGuard(AbilityBase):
    def on_attacker_accuracy(self, ctx):
        return True

    def on_defender_accuracy(self, ctx):
        return True


def _weather_evasion(name, weather):
    @ability(name, breakable=True)
    class _Evasion(AbilityBase):
        def on_defender_accuracy(self, ctx):
            if ctx.battle.weather() == weather and ctx.relay is not True:
                ctx.chain_modify(3277, 4096)

        def on_immunity(self, ctx):
            if ctx.relay == weather:
                return False
    return _Evasion


_weather_evasion("Sand Veil", "sandstorm")
_weather_evasion("Snow Cloak", "hail")


@ability("Wonder Skin", breakable=True)
class WonderSkin(AbilityBase):
    def on_defender_accuracy(self, ctx):
        if ctx.move.category == "Status" and ctx.relay is not True and ctx.relay > 50:
            return 50
