"""Efeitos de fim de turno, de clima e de dano indireto."""
from vgc_ai.engine.registry import AbilityBase, ability


@ability("Early Bird")
class EarlyBird(AbilityBase):
    """Dorme metade do tempo (a regra está na condição de sono `slp`)."""


@ability("Truant")
class Truant(AbilityBase):
    """Só age em turnos alternados."""

    def on_before_move(self, ctx):
        p = ctx.subject
        if "truant" in p.volatiles:
            del p.volatiles["truant"]
            ctx.battle.log(f"{p.name} está com preguiça (Truant).")
            return False
        p.volatiles["truant"] = {"source": p, "turns": None}


@ability("Steadfast")
class Steadfast(AbilityBase):
    def on_flinch(self, ctx):
        ctx.battle.boost(ctx.subject, {"spe": 1}, ctx.subject, self.id)


@ability("Unseen Fist", ignores_protect_on_contact=True)
class UnseenFist(AbilityBase):
    """Golpes de contato atravessam Protect (regra no volátil de proteção)."""


@ability("Speed Boost")
class SpeedBoost(AbilityBase):
    def on_residual(self, ctx):
        p = ctx.subject
        if p.active_turns > 0 and not p.fainted:
            ctx.battle.boost(p, {"spe": 1}, p, self.id)


@ability("Poison Heal")
class PoisonHeal(AbilityBase):
    def on_damage(self, ctx):
        if ctx.effect in ("psn", "tox"):
            p = ctx.subject
            ctx.battle.heal(p, p.max_hp // 8, effect=self.id)
            return False


@ability("Magic Guard", suppressible=True)
class MagicGuard(AbilityBase):
    def on_damage(self, ctx):
        if ctx.effect_type != "move":
            return False


@ability("Heatproof", breakable=True)
class Heatproof(AbilityBase):
    """Reduz dano de Fogo recebido (ataque do oponente) e metade do dano de queimadura."""

    def _halve(self, ctx):
        if ctx.move is not None and ctx.move.type == "Fire":
            ctx.chain_modify(1, 2)

    on_defender_modify_atk = _halve
    on_defender_modify_spa = _halve

    def on_damage(self, ctx):
        if ctx.effect == "brn":
            return ctx.relay // 2


def _weather_heal(name, weathers, num, den):
    @ability(name)
    class _Heal(AbilityBase):
        def on_weather(self, ctx):
            if ctx.effect in weathers:
                p = ctx.subject
                ctx.battle.heal(p, p.max_hp * num // den, effect=self.id)
    return _Heal


_weather_heal("Rain Dish", ("raindance", "primordialsea"), 1, 16)


@ability("Ice Body")
class IceBody(AbilityBase):
    def on_weather(self, ctx):
        if ctx.effect in ("snow", "hail"):
            ctx.battle.heal(ctx.subject, ctx.subject.max_hp // 16, effect=self.id)

    def on_immunity(self, ctx):
        if ctx.relay == "hail":
            return False


@ability("Shed Skin")
class ShedSkin(AbilityBase):
    def on_residual(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.status and b.chance(1, 3):
            b.cure_status(p, self.id)


@ability("Hydration")
class Hydration(AbilityBase):
    def on_residual(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.status and b.weather() in ("raindance", "primordialsea"):
            b.cure_status(p, self.id)


@ability("Healer")
class Healer(AbilityBase):
    def on_residual(self, ctx):
        b = ctx.battle
        for ally in b.allies(ctx.subject):
            if ally.status and b.chance(3, 10):
                b.cure_status(ally, self.id)


@ability("Moody")
class Moody(AbilityBase):
    def on_residual(self, ctx):
        b, p = ctx.battle, ctx.subject
        stats = [s for s in ("atk", "def", "spa", "spd", "spe") if p.boosts[s] < 6]
        up = b.rng.choice(stats) if stats else None
        boosts = {}
        if up:
            boosts[up] = 2
        stats = [s for s in ("atk", "def", "spa", "spd", "spe") if p.boosts[s] > -6 and s != up]
        down = b.rng.choice(stats) if stats else None
        if down:
            boosts[down] = -1
        b.boost(p, boosts, p, self.id)


@ability("Bad Dreams")
class BadDreams(AbilityBase):
    def on_residual(self, ctx):
        b, me = ctx.battle, ctx.subject
        for foe in b.foes(me):
            if foe.status == "slp":
                b.damage(foe, foe.max_hp // 8, source=me, effect=self.id, effect_type="ability")


@ability("Analytic")
class Analytic(AbilityBase):
    """Golpes com 30% mais poder quando o portador age por último."""

    def on_attacker_base_power(self, ctx):
        b, me = ctx.battle, ctx.attacker
        if not any(b.will_move(q) for q in b.active_pokemon() if q is not me):
            ctx.chain_modify(5325, 4096)


@ability("Stall")
class Stall(AbilityBase):
    def on_fractional_priority(self, ctx):
        return ctx.relay - 0.1


@ability("Quick Draw")
class QuickDraw(AbilityBase):
    def on_fractional_priority(self, ctx):
        if ctx.move.category != "Status" and ctx.battle.chance(3, 10):
            return ctx.relay + 0.1
