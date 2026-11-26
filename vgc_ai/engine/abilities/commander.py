"""Commander (Tatsugiri dentro do Dondozo, só em duplas) e as condições `commanding`/`commanded`."""
from vgc_ai.engine.conditions import ConditionBase, condition
from vgc_ai.engine.registry import AbilityBase, ability, to_id


def _is(p, prefix):
    return to_id(p.species).startswith(to_id(prefix))


@condition("Commanding")
class Commanding(ConditionBase):
    """Tatsugiri comandando: não age (ver turn.run_turn), não pode ser alvo nem trocado."""

    def start(self, battle, target, source, state, effect):
        state["turns"] = None
        state["ally"] = source
        return True

    def on_defender_try_hit(self, ctx):
        ctx.battle.log(f"{ctx.defender.name} está dentro do Dondozo e não pode ser atingido.")
        return False

    def on_trap_pokemon(self, ctx):
        return False


@condition("Commanded")
class Commanded(ConditionBase):
    """Dondozo comandado: +2 em todos os stats de batalha e não pode ser trocado."""

    def start(self, battle, target, source, state, effect):
        state["turns"] = None
        state["source"] = source
        battle.boost(target, {"atk": 2, "def": 2, "spa": 2, "spd": 2, "spe": 2},
                     source=target, effect="commander")
        return True

    def on_trap_pokemon(self, ctx):
        return False


@ability("Commander")
class Commander(AbilityBase):
    """Só em duplas: se o aliado é um Dondozo, o Tatsugiri entra na boca dele."""

    def _update(self, ctx):
        b, p = ctx.battle, ctx.subject
        if p.fainted or p.side is None or len(p.side.active) < 2:
            return
        ally = next((q for q in p.side.active if q is not None and q is not p), None)
        if ally is None or ally.fainted or not (_is(p, "Tatsugiri") and _is(ally, "Dondozo")):
            p.volatiles.pop("commanding", None)
            return
        if "commanding" not in p.volatiles:
            if "commanded" in ally.volatiles:
                return
            b.log(f"{p.name} entrou na boca de {ally.name} (Commander).")
            b.add_volatile(p, "commanding", source=ally, effect="commander")
            b.add_volatile(ally, "commanded", source=p, effect="commander")

    on_update = _update
    on_switch_in = _update
