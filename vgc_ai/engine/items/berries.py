"""Berries: cura por HP, Lum, berries que reduzem dano super efetivo e berries de emergência."""
from vgc_ai.engine.conditions import ConditionBase, condition
from vgc_ai.engine.registry import ItemBase, item


@item("Sitrus Berry", is_berry=True)
class SitrusBerry(ItemBase):
    def on_update(self, ctx):
        p = ctx.subject
        if p.hp * 2 <= p.max_hp:
            ctx.battle.eat_item(p)

    def on_eat(self, battle, p):
        battle.heal(p, p.max_hp // 4, effect="sitrusberry")


@item("Oran Berry", is_berry=True)
class OranBerry(ItemBase):
    def on_update(self, ctx):
        p = ctx.subject
        if p.hp * 2 <= p.max_hp:
            ctx.battle.eat_item(p)

    def on_eat(self, battle, p):
        battle.heal(p, 10, effect="oranberry")


@item("Lum Berry", is_berry=True)
class LumBerry(ItemBase):
    def on_update(self, ctx):
        p = ctx.subject
        if p.status or "confusion" in p.volatiles:
            ctx.battle.eat_item(p)

    def on_eat(self, battle, p):
        battle.cure_status(p, "lumberry")
        p.volatiles.pop("confusion", None)


_RESIST = {
    "Occa Berry": "Fire", "Passho Berry": "Water", "Wacan Berry": "Electric",
    "Rindo Berry": "Grass", "Yache Berry": "Ice", "Chople Berry": "Fighting",
    "Kebia Berry": "Poison", "Shuca Berry": "Ground", "Coba Berry": "Flying",
    "Payapa Berry": "Psychic", "Tanga Berry": "Bug", "Charti Berry": "Rock",
    "Kasib Berry": "Ghost", "Haban Berry": "Dragon", "Colbur Berry": "Dark",
    "Babiri Berry": "Steel", "Roseli Berry": "Fairy", "Chilan Berry": "Normal",
}


def _resist_berry(name, type_):
    @item(name, is_berry=True)
    class _Resist(ItemBase):
        def on_defender_modify_damage(self, ctx):
            d, m = ctx.defender, ctx.move
            if m is None or m.type != type_ or "substitute" in d.volatiles:
                return
            if type_ != "Normal" and ctx.type_mod <= 0:      # Chilan não exige super efetivo
                return
            if ctx.battle.eat_item(d):
                ab = ctx.battle.ability_of(d)
                ctx.chain_modify(1024 if ab and ab.id == "ripen" else 2048, 4096)
    return _Resist


for _name, _type in _RESIST.items():
    _resist_berry(_name, _type)


def _low_hp(battle, p):
    """HP de emergência: até 25% (50% com Gluttony)."""
    if p.hp * 4 <= p.max_hp:
        return True
    ab = battle.ability_of(p)
    return bool(ab and ab.id == "gluttony" and p.hp * 2 <= p.max_hp)


def _pinch_berry(name, stat):
    @item(name, is_berry=True)
    class _Pinch(ItemBase):
        def on_update(self, ctx):
            p = ctx.subject
            if _low_hp(ctx.battle, p):
                ctx.battle.eat_item(p)

        def on_eat(self, battle, p):
            battle.boost(p, {stat: 1}, source=p, effect=self.id)
    return _Pinch


for _name, _stat in (("Liechi Berry", "atk"), ("Ganlon Berry", "def"), ("Salac Berry", "spe"),
                     ("Petaya Berry", "spa"), ("Apicot Berry", "spd")):
    _pinch_berry(_name, _stat)


@item("Starf Berry", is_berry=True)
class StarfBerry(ItemBase):
    def on_update(self, ctx):
        if _low_hp(ctx.battle, ctx.subject):
            ctx.battle.eat_item(ctx.subject)

    def on_eat(self, battle, p):
        stats = [s for s in ("atk", "def", "spa", "spd", "spe") if p.boosts[s] < 6]
        if stats:
            battle.boost(p, {battle.rng.choice(stats): 2}, source=p, effect=self.id)


@item("Lansat Berry", is_berry=True)
class LansatBerry(ItemBase):
    def on_update(self, ctx):
        if _low_hp(ctx.battle, ctx.subject):
            ctx.battle.eat_item(ctx.subject)

    def on_eat(self, battle, p):
        battle.add_volatile(p, "focusenergy", source=p, effect=self.id)


@item("Custap Berry", is_berry=True)
class CustapBerry(ItemBase):
    def on_fractional_priority(self, ctx):
        p = ctx.subject
        if ctx.move.priority <= 0 and _low_hp(ctx.battle, p) and ctx.battle.eat_item(p):
            return ctx.relay + 0.1


@condition("Micle Berry")
class MicleBoost(ConditionBase):
    """+20% de precisão no próximo golpe do portador."""

    def start(self, battle, target, source, state, effect):
        state["turns"] = None
        return True

    def on_attacker_accuracy(self, ctx):
        ctx.attacker.volatiles.pop("micleberry", None)
        if ctx.relay is not True:
            ctx.chain_modify(4915, 4096)


@item("Micle Berry", is_berry=True)
class MicleBerry(ItemBase):
    def on_update(self, ctx):
        if _low_hp(ctx.battle, ctx.subject):
            ctx.battle.eat_item(ctx.subject)

    def on_eat(self, battle, p):
        battle.add_volatile(p, "micleberry", source=p, effect=self.id)


@item("Leppa Berry", is_berry=True)
class LeppaBerry(ItemBase):
    def on_update(self, ctx):
        if any(v == 0 for v in ctx.subject.pp.values()):
            ctx.battle.eat_item(ctx.subject)

    def on_eat(self, battle, p):
        mid = next((m for m, v in p.pp.items() if v == 0), None)
        if mid is not None:
            cap = next((mv.pp for mv in p.moves if mv.id == mid), 10)
            p.pp[mid] = min(10, cap)
