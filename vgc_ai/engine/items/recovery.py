"""Itens de recuperação e de sobrevivência: Leftovers, Black Sludge, Shell Bell, Focus Sash/Band."""
from vgc_ai.engine.modifiers import modify
from vgc_ai.engine.registry import ItemBase, item


@item("Leftovers")
class Leftovers(ItemBase):
    def on_residual(self, ctx):
        p = ctx.subject
        ctx.battle.heal(p, p.max_hp // 16, effect="leftovers")


@item("Black Sludge")
class BlackSludge(ItemBase):
    def on_residual(self, ctx):
        p, b = ctx.subject, ctx.battle
        if p.has_type("Poison"):
            b.heal(p, p.max_hp // 16, effect="blacksludge")
        else:
            b.damage(p, p.max_hp // 8, effect="blacksludge", effect_type="item")


@item("Shell Bell")
class ShellBell(ItemBase):
    def on_after_move(self, ctx):
        atk = ctx.attacker
        if atk.fainted or not ctx.damage:
            return
        if not any(h.target is not atk for h in (ctx.hits or [])):
            return
        ctx.battle.heal(atk, ctx.damage // 8, effect="shellbell")


@item("Focus Sash")
class FocusSash(ItemBase):
    def on_damage(self, ctx):
        p = ctx.subject
        if ctx.effect_type == "move" and p.hp == p.max_hp and ctx.relay >= p.hp:
            ctx.battle.log(f"{p.name} aguentou o golpe (Focus Sash).")
            ctx.battle.use_item(p)
            return p.hp - 1


@item("Focus Band")
class FocusBand(ItemBase):
    def on_damage(self, ctx):
        p = ctx.subject
        if ctx.effect_type == "move" and ctx.relay >= p.hp and ctx.battle.chance(1, 10):
            ctx.battle.log(f"{p.name} aguentou o golpe (Focus Band).")
            return p.hp - 1


@item("Big Root")
class BigRoot(ItemBase):
    def on_try_heal(self, ctx):
        if ctx.effect in ("drain", "leechseed", "ingrain", "aquaring", "strengthsap"):
            return modify(ctx.relay, 5324, 4096)
