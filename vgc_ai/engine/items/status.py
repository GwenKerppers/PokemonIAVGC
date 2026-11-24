"""Berries e ervas de status, orbes de status e Sticky Barb."""
from vgc_ai.engine.registry import ItemBase, item

_STATUS_BERRIES = {"Cheri Berry": ("par",), "Chesto Berry": ("slp",), "Pecha Berry": ("psn", "tox"),
                   "Rawst Berry": ("brn",), "Aspear Berry": ("frz",)}


def _status_berry(name, statuses):
    @item(name, is_berry=True)
    class _StatusBerry(ItemBase):
        def on_update(self, ctx):
            if ctx.subject.status in statuses:
                ctx.battle.eat_item(ctx.subject)

        def on_eat(self, battle, p):
            battle.cure_status(p, self.id)
    return _StatusBerry


for _n, _s in _STATUS_BERRIES.items():
    _status_berry(_n, _s)


@item("Persim Berry", is_berry=True)
class PersimBerry(ItemBase):
    def on_update(self, ctx):
        if "confusion" in ctx.subject.volatiles:
            ctx.battle.eat_item(ctx.subject)

    def on_eat(self, battle, p):
        p.volatiles.pop("confusion", None)


_MENTAL = ("attract", "taunt", "torment", "encore", "disable", "healblock")


@item("Mental Herb")
class MentalHerb(ItemBase):
    def on_update(self, ctx):
        if any(v in ctx.subject.volatiles for v in _MENTAL):
            ctx.battle.use_item(ctx.subject)

    def on_use(self, battle, p):
        for v in _MENTAL:
            p.volatiles.pop(v, None)


@item("White Herb")
class WhiteHerb(ItemBase):
    def on_update(self, ctx):
        if any(v < 0 for v in ctx.subject.boosts.values()):
            ctx.battle.use_item(ctx.subject)

    def on_use(self, battle, p):
        for stat, v in p.boosts.items():
            if v < 0:
                p.boosts[stat] = 0


@item("Power Herb")
class PowerHerb(ItemBase):
    """Pula o turno de carga de golpes de 2 turnos (ver executor._power_herb)."""


@item("Toxic Orb")
class ToxicOrb(ItemBase):
    def on_residual(self, ctx):
        ctx.battle.set_status(ctx.subject, "tox", source=ctx.subject, effect="toxicorb")


@item("Flame Orb")
class FlameOrb(ItemBase):
    def on_residual(self, ctx):
        ctx.battle.set_status(ctx.subject, "brn", source=ctx.subject, effect="flameorb")


@item("Sticky Barb")
class StickyBarb(ItemBase):
    def on_residual(self, ctx):
        p = ctx.subject
        ctx.battle.damage(p, p.max_hp // 8, effect="stickybarb", effect_type="item")

    def on_defender_damaging_hit(self, ctx):
        b, atk, me = ctx.battle, ctx.attacker, ctx.defender
        if atk is me or atk.fainted or atk.item or not b.makes_contact(ctx.move, atk, me):
            return
        barb = b.take_item(me)
        if barb:
            b.set_item(atk, barb)
