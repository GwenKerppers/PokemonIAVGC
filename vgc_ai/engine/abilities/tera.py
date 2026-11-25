"""Abilities ligadas à Terastalização: Teraform Zero e Embody Aspect (as 4 formas do Ogerpon)."""
from vgc_ai.engine.registry import AbilityBase, ability, to_id


def _is(p, prefix):
    return to_id(p.species).startswith(to_id(prefix))


@ability("Teraform Zero",
         pending="Stellar não é suportada: só limpa clima e terreno quando Terapagos terastaliza")
class TeraformZero(AbilityBase):
    """Terapagos limpa clima e terreno ao terastalizar."""

    def on_terastallize(self, ctx):
        b, p = ctx.battle, ctx.subject
        if not _is(p, "Terapagos"):
            return
        if b.field_weather or b.terrain:
            b.log(f"{p.name} limpou o clima e o terreno (Teraform Zero).")
            b.field_weather = ""
            b.weather_turns = None
            b.terrain = ""
            b.terrain_turns = None


def _embody(name, stat):
    @ability(name)
    class _Embody(AbilityBase):
        """Ogerpon: +1 em um stat, uma vez por batalha, ao terastalizar (ou ao entrar já terastalizado)."""

        def _once(self, ctx):
            p = ctx.subject
            if p.terastallized and _is(p, "Ogerpon") and not p.ability_state.get("embodied"):
                p.ability_state["embodied"] = True
                ctx.battle.boost(p, {stat: 1}, source=p, effect=self.id)

        on_terastallize = _once
        on_switch_in = _once
    return _Embody


_embody("Embody Aspect (Teal)", "spe")
_embody("Embody Aspect (Hearthflame)", "atk")
_embody("Embody Aspect (Wellspring)", "spd")
_embody("Embody Aspect (Cornerstone)", "def")
