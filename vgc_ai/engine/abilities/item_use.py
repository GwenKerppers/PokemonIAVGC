"""Abilities que reagem a itens: Unburden, Pickup, Pickpocket, Magician, Symbiosis, Harvest,
Cud Chew, Ripen e Cheek Pouch. As primitivas de item ficam em `Battle` (docs/partes/08-itens.md)."""
from vgc_ai.engine.conditions import ConditionBase, condition
from vgc_ai.engine.registry import ITEMS, AbilityBase, ability


# ---------------------------------------------------------------------------- Unburden
@condition("Unburden")
class UnburdenBoost(ConditionBase):
    """Dobra a Speed enquanto o portador de Unburden estiver sem item."""

    def start(self, battle, target, source, state, effect):
        state["turns"] = None
        return True

    def on_modify_spe(self, ctx):
        p = ctx.subject
        ab = ctx.battle.ability_of(p)
        if ab and ab.id == "unburden" and not p.item:
            ctx.chain_modify(8192, 4096)


@ability("Unburden")
class Unburden(AbilityBase):
    def _activate(self, ctx):
        ctx.battle.add_volatile(ctx.subject, "unburden", source=ctx.subject, effect="unburden")

    on_use_item = _activate
    on_lose_item = _activate


# -------------------------------------------------------------------------------- Pickup
@ability("Pickup")
class Pickup(AbilityBase):
    """No fim do turno, pega um item que um Pokémon em campo gastou neste turno."""

    def on_residual(self, ctx):
        b, p = ctx.battle, ctx.subject
        if p.item or p.fainted:
            return
        targets = [q for q in b.active_pokemon() if q is not p and q.last_item and q.used_item_this_turn]
        if not targets:
            return
        q = b.rng.choice(targets)
        item, q.last_item = q.last_item, ""
        b.set_item(p, item)
        b.log(f"{p.name} pegou {item} (Pickup).")


# ---------------------------------------------------------------------------- Pickpocket
@ability("Pickpocket")
class Pickpocket(AbilityBase):
    """Rouba o item de quem o atinge com um golpe de contato (se o portador está sem item)."""

    def on_foe_after_move(self, ctx):
        b, me, atk, mv = ctx.battle, ctx.holder, ctx.attacker, ctx.move
        if me.fainted or atk.fainted or me.item or mv is None or atk is me:
            return
        if not any(h.target is me and h.hits > 0 for h in (ctx.hits or [])):
            return
        if not b.makes_contact(mv, atk, me):
            return
        item = b.steal_item(atk, me, mv)
        if item:
            b.set_item(me, item)
            b.log(f"{me.name} roubou {item} de {atk.name} (Pickpocket).")


# ----------------------------------------------------------------------------- Magician
@ability("Magician")
class Magician(AbilityBase):
    """Rouba o item do primeiro alvo atingido por um golpe de dano (se o portador está sem item)."""

    def on_after_move(self, ctx):
        b, me, mv = ctx.battle, ctx.holder, ctx.move
        if me.fainted or me.item or "gem" in me.volatiles or mv is None:
            return
        if mv.category == "Status" or mv.id == "fling":
            return
        targets = sorted((h.target for h in (ctx.hits or []) if h.hits > 0 and h.target is not me),
                         key=lambda t: -t.stats["spe"])
        for t in targets:
            item = b.steal_item(t, me, mv)
            if item:
                b.set_item(me, item)
                b.log(f"{me.name} pegou {item} de {t.name} (Magician).")
                return


# ---------------------------------------------------------------------------- Symbiosis
@ability("Symbiosis")
class Symbiosis(AbilityBase):
    """Passa o próprio item ao aliado que acabou de gastar o dele."""

    def on_ally_use_item(self, ctx):
        b, me, ally = ctx.battle, ctx.holder, ctx.subject
        if ally.fainted or ally.item or not me.item or not b.item_removable(me):
            return
        item = b.take_item(me)
        b.set_item(ally, item)
        b.log(f"{me.name} passou {item} a {ally.name} (Symbiosis).")


# ------------------------------------------------------------------------------ Harvest
@ability("Harvest")
class Harvest(AbilityBase):
    """No fim do turno, recupera a berry gasta (sempre no sol; 50% nos outros climas)."""

    def on_residual(self, ctx):
        b, p = ctx.battle, ctx.subject
        if b.weather() in ("sunnyday", "desolateland") or b.chance(1, 2):
            it = ITEMS.get(p.last_item)
            if not p.fainted and not p.item and it is not None and it.is_berry:
                b.set_item(p, p.last_item)
                p.last_item = ""
                b.log(f"{p.name} colheu a berry de volta (Harvest).")


# ----------------------------------------------------------------------------- Cud Chew
@ability("Cud Chew")
class CudChew(AbilityBase):
    """Come a mesma berry de novo no fim do turno seguinte (só o efeito; não vale Bug Bite/Pluck)."""

    def on_eat_item(self, ctx):
        p = ctx.subject
        if ctx.by in ("bugbite", "pluck"):
            return
        it = ITEMS.get(ctx.effect)
        if it is not None and it.is_berry:
            p.volatiles["cudchew"] = {"turns": None, "berry": ctx.effect, "counter": 2}

    def on_residual(self, ctx):
        p = ctx.subject
        st = p.volatiles.get("cudchew")
        if not st or p.fainted:
            return
        st["counter"] -= 1
        if st["counter"] <= 0:
            p.volatiles.pop("cudchew", None)
            ctx.battle.log(f"{p.name} ruminou a berry (Cud Chew).")
            ctx.battle.eat_stolen_berry(p, st["berry"], by="cudchew")


# --------------------------------------------------------------------------------- Ripen
@ability("Ripen")
class Ripen(AbilityBase):
    """Dobra a cura e os estágios das berries; berries de resistência cortam 75% e Jaboca/Rowap
    machucam o dobro (essas duas últimas estão nos próprios itens)."""

    @staticmethod
    def _berry(effect):
        it = ITEMS.get(effect)
        return it is not None and it.is_berry

    def on_try_heal(self, ctx):
        if self._berry(ctx.effect):
            return ctx.relay * 2

    def on_try_boost(self, ctx):
        if self._berry(ctx.effect):
            for k in list(ctx.relay):
                ctx.relay[k] *= 2


# ----------------------------------------------------------------------------- Cheek Pouch
@ability("Cheek Pouch")
class CheekPouch(AbilityBase):
    """Cura 1/3 do HP máximo sempre que come uma berry."""

    def on_eat_item(self, ctx):
        p = ctx.subject
        if not p.fainted:
            ctx.battle.heal(p, p.max_hp // 3, effect="cheekpouch")
