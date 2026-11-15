"""Abilities que criam clima/terreno e as que o anulam."""
from vgc_ai.engine.battle import PRIMAL_WEATHERS, SUN
from vgc_ai.engine.registry import AbilityBase, ability


def _weather_setter(name, weather, **attrs):
    @ability(name, **attrs)
    class _Setter(AbilityBase):
        def on_switch_in(self, ctx):
            ctx.battle.set_weather(weather, ctx.holder, self.id)
    return _Setter


def _primal(name, weather, pending):
    @ability(name, pending=pending)
    class _Primal(AbilityBase):
        def on_switch_in(self, ctx):
            ctx.battle.set_weather(weather, ctx.holder, self.id)

        def on_end(self, ctx):
            b, p = ctx.battle, ctx.subject
            if b.field_weather != weather:
                return
            for q in b.active_pokemon():
                if q is not p and q.ability == self.id and b.ability_of(q):
                    return
            b.clear_weather()
    return _Primal


def _terrain_setter(name, terrain):
    @ability(name)
    class _Terrain(AbilityBase):
        def on_switch_in(self, ctx):
            ctx.battle.set_terrain(terrain, ctx.holder, self.id)
    return _Terrain


_weather_setter("Drizzle", "raindance")
_weather_setter("Drought", "sunnyday")
_weather_setter("Sand Stream", "sandstorm")
_weather_setter("Snow Warning", "snow")
_primal("Desolate Land", "desolateland",
        "")
_primal("Primordial Sea", "primordialsea",
        "")
_primal("Delta Stream", "deltastream",
        "")

_terrain_setter("Electric Surge", "electricterrain")
_terrain_setter("Grassy Surge", "grassyterrain")
_terrain_setter("Misty Surge", "mistyterrain")
_terrain_setter("Psychic Surge", "psychicterrain")


@ability("Orichalcum Pulse")
class OrichalcumPulse(AbilityBase):
    def on_switch_in(self, ctx):
        ctx.battle.set_weather("sunnyday", ctx.holder, self.id)

    def on_modify_atk(self, ctx):
        if ctx.battle.weather() in SUN:
            ctx.chain_modify(5461, 4096)


@ability("Hadron Engine")
class HadronEngine(AbilityBase):
    def on_switch_in(self, ctx):
        ctx.battle.set_terrain("electricterrain", ctx.holder, self.id)

    def on_modify_spa(self, ctx):
        if ctx.battle.terrain == "electricterrain":
            ctx.chain_modify(5461, 4096)


@ability("Cloud Nine", suppresses_weather=True)
class CloudNine(AbilityBase):
    pass


@ability("Air Lock", suppresses_weather=True)
class AirLock(AbilityBase):
    pass
