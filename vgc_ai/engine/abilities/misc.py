"""Abilities diversas: quebra-ability, entrada com efeito, flags de motor."""
from vgc_ai.engine.registry import ABILITIES, AbilityBase, ability


def _mold_breaker(name):
    @ability(name, ignores_target_abilities=True)
    class _MoldBreaker(AbilityBase):
        def on_switch_in(self, ctx):
            ctx.battle.log(f"{ctx.subject.name} quebra o molde! ({self.name})")
    return _MoldBreaker


for _n in ("Mold Breaker", "Teravolt", "Turboblaze"):
    _mold_breaker(_n)


@ability("Neutralizing Gas", suppressible=False)
class NeutralizingGas(AbilityBase):
    def on_switch_in(self, ctx):
        ctx.battle.log(f"{ctx.subject.name} espalhou gás neutralizante.")

    def on_end(self, ctx):
        """Ao sair, reativa a entrada das abilities que estavam anuladas."""
        b, p = ctx.battle, ctx.subject
        if any(q is not p and q.ability == self.id and b.ability_of(q) is not None
               for q in b.active_pokemon()):
            return
        p_ability, p.ability = p.ability, ""
        for q in sorted(b.active_pokemon(), key=lambda x: -x.stats["spe"]):
            if q is not p:
                b.run_event("switch_in", subject=q, only=q)
        p.ability = p_ability


@ability("Pressure", extra_pp_use=1)
class Pressure(AbilityBase):
    def on_switch_in(self, ctx):
        ctx.battle.log(f"{ctx.subject.name} está exercendo pressão!")


@ability("Unnerve")
class Unnerve(AbilityBase):
    def on_switch_in(self, ctx):
        ctx.battle.log(f"{ctx.subject.name} deixou os oponentes nervosos.")

    def on_foe_try_eat_item(self, ctx):
        return False          # os oponentes não conseguem comer berries


@ability("Download")
class Download(AbilityBase):
    def on_switch_in(self, ctx):
        b, me = ctx.battle, ctx.subject
        total_def = total_spd = 0
        for foe in b.foes(me):
            total_def += b.get_stat(foe, "def", modified=False)
            total_spd += b.get_stat(foe, "spd", modified=False)
        if total_def and total_def >= total_spd:
            b.boost(me, {"spa": 1}, me, self.id)
        elif total_spd:
            b.boost(me, {"atk": 1}, me, self.id)


def _once_per_battle(name, stat, key):
    @ability(name)
    class _Once(AbilityBase):
        def on_switch_in(self, ctx):
            me = ctx.subject
            if me.ability_state.get(key):
                return
            me.ability_state[key] = True
            ctx.battle.boost(me, {stat: 1}, me, self.id)
    return _Once


_once_per_battle("Intrepid Sword", "atk", "sword_boost")
_once_per_battle("Dauntless Shield", "def", "shield_boost")


@ability("Levitate", breakable=True)
class Levitate(AbilityBase):
    """A regra está em Battle.is_grounded (imunidade a Terra)."""


@ability("Long Reach")
class LongReach(AbilityBase):
    """Seus golpes não fazem contato (regra em Battle.makes_contact)."""


@ability("Corrosion")
class Corrosion(AbilityBase):
    """Pode envenenar Veneno/Aço (regra em Battle.set_status)."""


@ability("Infiltrator", ignores_screens=True)
class Infiltrator(AbilityBase):
    """Ignora Safeguard (regra em Battle.set_status)."""


@ability("Klutz", ignores_item=True)
class Klutz(AbilityBase):
    """O portador não consegue usar o item segurado (ver Battle.ignoring_item)."""


@ability("Gluttony")
class Gluttony(AbilityBase):
    """Berries de emergência (Liechi, Custap...) ativam com 50% de HP (ver items/berries._low_hp)."""


@ability("Sticky Hold")
class StickyHold(AbilityBase):
    """Ninguém tira o item do portador (Knock Off, Thief, Trick...); ele ainda pode perdê-lo sozinho."""

    def on_try_take_item(self, ctx):
        taker, holder = ctx.source, ctx.subject
        if holder.fainted:
            return
        if (taker is not None and taker is not holder) or (ctx.move is not None and ctx.move.id == "knockoff"):
            ctx.battle.log(f"{holder.name} segurou o item (Sticky Hold).")
            return False
