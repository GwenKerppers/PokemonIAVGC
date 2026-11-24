"""Itens que estendem clima, terreno e telas."""
from vgc_ai.engine.registry import ItemBase, item


def _weather_rock(name, weathers):
    @item(name)
    class _Rock(ItemBase):
        def on_modify_weather_duration(self, ctx):
            if ctx.effect in weathers:
                return 8
    return _Rock


_weather_rock("Damp Rock", ("raindance",))
_weather_rock("Heat Rock", ("sunnyday",))
_weather_rock("Smooth Rock", ("sandstorm",))
_weather_rock("Icy Rock", ("snow", "hail"))


@item("Terrain Extender")
class TerrainExtender(ItemBase):
    def on_modify_terrain_duration(self, ctx):
        return 8


@item("Light Clay")
class LightClay(ItemBase):
    def on_modify_side_duration(self, ctx):
        if ctx.effect in ("reflect", "lightscreen", "auroraveil"):
            return 8
