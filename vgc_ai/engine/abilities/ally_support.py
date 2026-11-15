"""Abilities que afetam aliados (duplas): bônus de poder, curas e cópias de estágio."""
from vgc_ai.engine.registry import AbilityBase, ability


def _ally_power(name, *, category=None, move_type=None, include_self=False, num=5325, den=4096):
    @ability(name)
    class _AllyPower(AbilityBase):
        def _boost(self, ctx):
            m = ctx.move
            if category and m.category != category:
                return
            if move_type and m.type != move_type:
                return
            ctx.chain_modify(num, den)

        on_attacker_ally_base_power = _boost
        if include_self:
            on_attacker_base_power = _boost
    return _AllyPower


_ally_power("Battery", category="Special")        # só aliados, golpes especiais
_ally_power("Power Spot")                         # só aliados, qualquer golpe
_ally_power("Steely Spirit", move_type="Steel", include_self=True, num=3, den=2)


@ability("Hospitality")
class Hospitality(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.holder
        for ally in b.allies(me):
            b.heal(ally, ally.max_hp // 4, me, self.id)


@ability("Costar")
class Costar(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.holder
        allies = b.allies(me)
        if not allies:
            return
        ally = allies[0]
        me.boosts = dict(ally.boosts)
        for v in ("focusenergy", "dragoncheer"):
            if v in ally.volatiles:
                me.volatiles[v] = dict(ally.volatiles[v])
        b.log(f"{me.name} copiou os estágios de {ally.name}.")


@ability("Curious Medicine")
class CuriousMedicine(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.holder
        for ally in b.allies(me):
            ally.boosts = {k: 0 for k in ally.boosts}
            b.log(f"Os estágios de {ally.name} foram zerados.")


@ability("Supersweet Syrup")
class SupersweetSyrup(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.holder
        if me.ability_state.get("syrup"):
            return
        me.ability_state["syrup"] = True
        for foe in b.foes(me):
            b.boost(foe, {"evasion": -1}, source=me, effect=self.id)


@ability("Aroma Veil", breakable=True)
class AromaVeil(AbilityBase):
    BLOCKED = ("attract", "disable", "encore", "healblock", "taunt", "torment")

    def _block(self, ctx):
        if ctx.relay in self.BLOCKED and ctx.effect_type == "move":
            return False

    on_try_add_volatile = _block
    on_ally_try_add_volatile = _block


@ability("Telepathy", breakable=True)
class Telepathy(AbilityBase):
    def on_defender_try_hit(self, ctx):
        a, d = ctx.attacker, ctx.defender
        if a is not d and a.side is d.side and ctx.move.category != "Status":
            return False


@ability("Good as Gold", breakable=True)
class GoodAsGold(AbilityBase):
    def on_defender_try_hit(self, ctx):
        if ctx.move.category == "Status" and ctx.attacker is not ctx.defender:
            return False


@ability("Anticipation")
class Anticipation(AbilityBase):
    """Só informa (sem efeito sobre o estado da batalha)."""

    def on_switch_in(self, ctx):
        ctx.battle.log(f"{ctx.holder.name} sentiu um perigo (Anticipation).")


@ability("Forewarn")
class Forewarn(AbilityBase):
    """Só informa o golpe de maior poder dos oponentes."""

    def on_switch_in(self, ctx):
        best = None
        for foe in ctx.battle.foes(ctx.holder):
            for m in foe.moves:
                if best is None or m.base_power > best.base_power:
                    best = m
        if best:
            ctx.battle.log(f"{ctx.holder.name} foi avisado sobre {best.name} (Forewarn).")


@ability("Frisk")
class Frisk(AbilityBase):
    """Só informa os itens dos oponentes."""

    def on_switch_in(self, ctx):
        for foe in ctx.battle.foes(ctx.holder):
            if foe.item:
                ctx.battle.log(f"{foe.name} segura {foe.item} (Frisk).")


@ability("Honey Gather")
class HoneyGather(AbilityBase):
    """Sem efeito em batalha."""


@ability("Run Away")
class RunAway(AbilityBase):
    """Sem efeito em batalha contra treinadores."""
