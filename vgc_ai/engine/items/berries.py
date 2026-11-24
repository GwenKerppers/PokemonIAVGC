"""Berries: cura por HP, Lum, berries que reduzem dano super efetivo e berries de emergência."""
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
                ctx.chain_modify(2048, 4096)
    return _Resist


for _name, _type in _RESIST.items():
    _resist_berry(_name, _type)


def _pinch_berry(name, stat):
    @item(name, is_berry=True)
    class _Pinch(ItemBase):
        def on_update(self, ctx):
            p = ctx.subject
            if p.hp * 4 <= p.max_hp:
                ctx.battle.eat_item(p)

        def on_eat(self, battle, p):
            battle.boost(p, {stat: 1}, source=p, effect=self.id)
    return _Pinch


for _name, _stat in (("Liechi Berry", "atk"), ("Ganlon Berry", "def"), ("Salac Berry", "spe"),
                     ("Petaya Berry", "spa"), ("Apicot Berry", "spd")):
    _pinch_berry(_name, _stat)
