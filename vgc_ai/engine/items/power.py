"""Itens que aumentam dano, precisão ou chance de crítico/prioridade."""
from vgc_ai.engine.registry import ItemBase, item

_TYPE_BOOSTERS = {
    "Silk Scarf": "Normal", "Black Belt": "Fighting", "Sharp Beak": "Flying",
    "Poison Barb": "Poison", "Soft Sand": "Ground", "Hard Stone": "Rock",
    "Silver Powder": "Bug", "Spell Tag": "Ghost", "Metal Coat": "Steel",
    "Charcoal": "Fire", "Mystic Water": "Water", "Miracle Seed": "Grass",
    "Magnet": "Electric", "Twisted Spoon": "Psychic", "Never-Melt Ice": "Ice",
    "Dragon Fang": "Dragon", "Black Glasses": "Dark", "Fairy Feather": "Fairy",
    "Sea Incense": "Water", "Wave Incense": "Water", "Rock Incense": "Rock",
    "Odd Incense": "Psychic", "Rose Incense": "Grass",
    "Flame Plate": "Fire", "Splash Plate": "Water", "Zap Plate": "Electric",
    "Meadow Plate": "Grass", "Icicle Plate": "Ice", "Fist Plate": "Fighting",
    "Toxic Plate": "Poison", "Earth Plate": "Ground", "Sky Plate": "Flying",
    "Mind Plate": "Psychic", "Insect Plate": "Bug", "Stone Plate": "Rock",
    "Spooky Plate": "Ghost", "Draco Plate": "Dragon", "Dread Plate": "Dark",
    "Iron Plate": "Steel", "Pixie Plate": "Fairy",
}


def _booster(name, type_):
    @item(name)
    class _Booster(ItemBase):
        def on_attacker_base_power(self, ctx):
            if ctx.move is not None and ctx.move.type == type_:
                ctx.chain_modify(4915, 4096)
    return _Booster


for _name, _type in _TYPE_BOOSTERS.items():
    _booster(_name, _type)


def _category_booster(name, category):
    @item(name)
    class _Cat(ItemBase):
        def on_attacker_base_power(self, ctx):
            if ctx.move is not None and ctx.move.category == category:
                ctx.chain_modify(4505, 4096)
    return _Cat


_category_booster("Muscle Band", "Physical")
_category_booster("Wise Glasses", "Special")


@item("Life Orb")
class LifeOrb(ItemBase):
    def on_attacker_modify_damage(self, ctx):
        ctx.chain_modify(5324, 4096)

    def on_after_move(self, ctx):
        b, atk, m = ctx.battle, ctx.attacker, ctx.move
        if atk.fainted or m is None or m.category == "Status":
            return
        if not any(h.target is not atk for h in (ctx.hits or [])):
            return
        ab = b.ability_of(atk)
        if ab and ab.id == "sheerforce" and m.has_sheer_force:
            return
        b.damage(atk, atk.max_hp // 10, effect="lifeorb", effect_type="item")


@item("Expert Belt")
class ExpertBelt(ItemBase):
    def on_attacker_modify_damage(self, ctx):
        if ctx.type_mod > 0:
            ctx.chain_modify(4915, 4096)


@item("Scope Lens")
class ScopeLens(ItemBase):
    def on_modify_crit_ratio(self, ctx):
        return ctx.relay + 1


@item("Razor Claw")
class RazorClaw(ItemBase):
    def on_modify_crit_ratio(self, ctx):
        return ctx.relay + 1


@item("Wide Lens")
class WideLens(ItemBase):
    def on_attacker_accuracy(self, ctx):
        if ctx.relay is not True:
            ctx.chain_modify(4505, 4096)


@item("Zoom Lens")
class ZoomLens(ItemBase):
    def on_attacker_accuracy(self, ctx):
        if ctx.relay is not True and ctx.defender is not None \
                and not ctx.battle.will_move(ctx.defender):
            ctx.chain_modify(4915, 4096)


@item("Bright Powder")
class BrightPowder(ItemBase):
    def on_defender_accuracy(self, ctx):
        if ctx.relay is not True:
            ctx.chain_modify(3686, 4096)


@item("Quick Claw")
class QuickClaw(ItemBase):
    def on_fractional_priority(self, ctx):
        if ctx.move.priority <= 0 and ctx.battle.chance(1, 5):
            return ctx.relay + 0.1
