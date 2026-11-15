"""Abilities que modificam stats (atk/def/spa/spd/spe)."""
from vgc_ai.engine.battle import RAIN, SUN
from vgc_ai.engine.registry import AbilityBase, ability


def _stat(name, stats, num, den=1, cond=None, extra=None, **attrs):
    stats = (stats,) if isinstance(stats, str) else stats

    def handler(self, ctx):
        if cond is None or cond(ctx):
            ctx.chain_modify(num, den)

    body = {f"on_modify_{s}": handler for s in stats}
    body.update(extra or {})
    cls = type(name.replace(" ", "").replace("-", ""), (AbilityBase,), body)
    return ability(name, **attrs)(cls)


def _immune(weather):
    def handler(self, ctx):
        if ctx.relay == weather:
            return False
    return handler


def _has_status(ctx):
    return bool(ctx.subject.status)


def _weather_in(*ws):
    return lambda ctx: ctx.battle.weather() in ws


_stat("Huge Power", "atk", 2)
_stat("Pure Power", "atk", 2)
_stat("Guts", "atk", 3, 2, _has_status, ignores_burn_penalty=True)
_stat("Marvel Scale", "def", 3, 2, _has_status, breakable=True)
_stat("Fur Coat", "def", 2, breakable=True)
_stat("Grass Pelt", "def", 3, 2, lambda c: c.battle.terrain == "grassyterrain", breakable=True)
_stat("Chlorophyll", "spe", 2, cond=_weather_in(*SUN))
_stat("Swift Swim", "spe", 2, cond=_weather_in(*RAIN))
_stat("Sand Rush", "spe", 2, cond=_weather_in("sandstorm"), extra={"on_immunity": _immune("sandstorm")})
_stat("Slush Rush", "spe", 2, cond=_weather_in("snow", "hail"), extra={"on_immunity": _immune("hail")})
_stat("Surge Surfer", "spe", 2, cond=lambda c: c.battle.terrain == "electricterrain")
_stat("Quick Feet", "spe", 3, 2, _has_status, ignores_par_speed_drop=True)
_stat("Defeatist", ("atk", "spa"), 1, 2, lambda c: c.subject.hp * 2 <= c.subject.max_hp)
_stat("Slow Start", ("atk", "spe"), 1, 2, lambda c: c.subject.active_turns < 5)
_stat("Steelworker", ("atk", "spa"), 3, 2,
      lambda c: c.move is not None and c.move.type == "Steel")
def _solar_damage(self, ctx):
    if ctx.effect in SUN:
        ctx.battle.damage(ctx.subject, ctx.subject.max_hp // 8, effect="solarpower",
                          effect_type="weather")


_stat("Solar Power", "spa", 3, 2, _weather_in(*SUN), extra={"on_weather": _solar_damage})
_stat("Gorilla Tactics", "atk", 3, 2, pending="travar no primeiro golpe como item Choice (golpes)")


@ability("Hustle", pending="")
class Hustle(AbilityBase):
    def on_modify_atk(self, ctx):
        ctx.chain_modify(3, 2)

    def on_attacker_accuracy(self, ctx):
        if ctx.move.category == "Physical" and ctx.relay is not True:
            ctx.chain_modify(3277, 4096)


def _plus_minus(name):
    @ability(name)
    class _PlusMinus(AbilityBase):
        def on_modify_spa(self, ctx):
            for ally in ctx.battle.allies(ctx.subject):
                if ally.ability in ("plus", "minus") and ctx.battle.ability_of(ally):
                    ctx.chain_modify(3, 2)
                    return
    return _PlusMinus


_plus_minus("Plus")
_plus_minus("Minus")


# --- redução do dano/ataque do atacante, vindo do ALVO (breakable) ---------------
def _source_halve(name, types, **attrs):
    @ability(name, breakable=True, **attrs)
    class _Halve(AbilityBase):
        def _h(self, ctx):
            if ctx.move is not None and ctx.move.type in types:
                ctx.chain_modify(1, 2)

        on_defender_modify_atk = _h
        on_defender_modify_spa = _h
    return _Halve


_source_halve("Thick Fat", ("Fire", "Ice"))


@ability("Water Bubble", breakable=True)
class WaterBubble(AbilityBase):
    def _own(self, ctx):
        if ctx.move is not None and ctx.move.type == "Water":
            ctx.chain_modify(2)

    def _halve(self, ctx):
        if ctx.move is not None and ctx.move.type == "Fire":
            ctx.chain_modify(1, 2)

    on_modify_atk = _own
    on_modify_spa = _own
    on_defender_modify_atk = _halve
    on_defender_modify_spa = _halve

    def on_set_status(self, ctx):
        if ctx.relay == "brn":
            return False

    def on_switch_in(self, ctx):
        if ctx.subject.status == "brn":
            ctx.battle.cure_status(ctx.subject, self.id)
