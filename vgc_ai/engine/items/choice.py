"""Itens Choice e Assault Vest."""
from vgc_ai.engine.conditions import ConditionBase, condition
from vgc_ai.engine.registry import ItemBase, item


@condition("Choice Lock")
class ChoiceLock(ConditionBase):
    """Trava o Pokémon no primeiro golpe usado enquanto segura um item Choice."""

    def start(self, battle, target, source, state, effect):
        state["move"] = effect
        state["turns"] = None
        return bool(effect)

    @staticmethod
    def _locked(ctx):
        """True se a trava vale agora; None se está suspensa ou foi desfeita."""
        b, p = ctx.battle, ctx.subject
        if b.ignoring_item(p):                       # Embargo/Magic Room/Klutz: suspensa
            return None
        it = b.item_of(p)
        if it is None or not it.is_choice:           # perdeu o item Choice
            p.volatiles.pop("choicelock", None)
            return None
        return True

    def on_disable_move(self, ctx):
        m = ctx.move
        if self._locked(ctx) and m is not None \
                and m.id != ctx.cond_state.get("move") and m.id != "struggle":
            return False

    def on_before_move(self, ctx):
        m = ctx.move
        if self._locked(ctx) and m is not None \
                and m.id != ctx.cond_state.get("move") and m.id != "struggle":
            ctx.battle.log(f"{ctx.subject.name} está travado em {ctx.cond_state.get('move')} (item Choice).")
            return False


def _choice(name, stat):
    @item(name, is_choice=True)
    class _Choice(ItemBase):
        def on_modify_move(self, ctx):
            ctx.battle.add_volatile(ctx.subject, "choicelock", source=ctx.subject, effect=ctx.move.id)

    def hook(self, ctx):
        ctx.chain_modify(6144, 4096)

    setattr(_Choice, f"on_modify_{stat}", hook)
    return _Choice


_choice("Choice Band", "atk")
_choice("Choice Specs", "spa")
_choice("Choice Scarf", "spe")


@item("Assault Vest")
class AssaultVest(ItemBase):
    def on_modify_spd(self, ctx):
        ctx.chain_modify(6144, 4096)

    def on_disable_move(self, ctx):
        if ctx.move is not None and ctx.move.category == "Status" and ctx.move.id != "mefirst":
            return False


@condition("Gem")
class Gem(ConditionBase):
    """Bônus de 30% do Normal Gem; vale para o golpe em andamento e some depois dele."""

    def start(self, battle, target, source, state, effect):
        state["turns"] = None
        return True

    def on_attacker_base_power(self, ctx):
        ctx.chain_modify(5325, 4096)

    def on_after_move(self, ctx):
        ctx.subject.volatiles.pop("gem", None)
