"""Itens ligados a uma espécie (usam `BattlePokemon.species`): Orbs, Light Ball, Soul Dew, máscaras."""
from vgc_ai.engine.registry import ItemBase, item, to_id


def _is(p, *prefixes):
    s = to_id(p.species)
    return any(s.startswith(to_id(x)) for x in prefixes)


def _type_orb(name, species, types):
    """+20% nos golpes dos tipos para a espécie certa; só ela segura o item sem poder perdê-lo."""
    @item(name, species_bound=True)
    class _Orb(ItemBase):
        def on_attacker_base_power(self, ctx):
            if ctx.move is not None and ctx.move.type in types and _is(ctx.attacker, species):
                ctx.chain_modify(4915, 4096)

        def can_take(self, battle, holder):
            return not _is(holder, species)
    return _Orb


_type_orb("Adamant Orb", "Dialga", ("Steel", "Dragon"))
_type_orb("Adamant Crystal", "Dialga", ("Steel", "Dragon"))
_type_orb("Lustrous Orb", "Palkia", ("Water", "Dragon"))
_type_orb("Lustrous Globe", "Palkia", ("Water", "Dragon"))
_type_orb("Griseous Orb", "Giratina", ("Ghost", "Dragon"))
_type_orb("Griseous Core", "Giratina", ("Ghost", "Dragon"))


@item("Soul Dew", species_bound=True)
class SoulDew(ItemBase):
    def on_attacker_base_power(self, ctx):
        if ctx.move is not None and ctx.move.type in ("Psychic", "Dragon") \
                and _is(ctx.attacker, "Latias", "Latios"):
            ctx.chain_modify(4915, 4096)


@item("Light Ball", species_bound=True)
class LightBall(ItemBase):
    def on_modify_atk(self, ctx):
        if _is(ctx.subject, "Pikachu"):
            ctx.chain_modify(8192, 4096)

    def on_modify_spa(self, ctx):
        if _is(ctx.subject, "Pikachu"):
            ctx.chain_modify(8192, 4096)


def _mask(name, form):
    @item(name, species_bound=True)
    class _Mask(ItemBase):
        def on_attacker_base_power(self, ctx):
            if _is(ctx.attacker, f"Ogerpon-{form}"):
                ctx.chain_modify(4915, 4096)

        def can_take(self, battle, holder):
            return not _is(holder, "Ogerpon")
    return _Mask


_mask("Cornerstone Mask", "Cornerstone")
_mask("Hearthflame Mask", "Hearthflame")
_mask("Wellspring Mask", "Wellspring")


def _crowned(name, species):
    @item(name, species_bound=True, pending="forma Crowned (stats e tipo) é feita pelo montador de times")
    class _Crowned(ItemBase):
        def can_take(self, battle, holder):
            return not _is(holder, species)
    return _Crowned


_crowned("Rusted Sword", "Zacian")
_crowned("Rusted Shield", "Zamazenta")


@item("Leek")
class Leek(ItemBase):
    """Farfetch'd e Sirfetch'd (qualquer forma) têm +2 de estágio de crítico. Volta a valer no Champions."""

    def on_modify_crit_ratio(self, ctx):
        return ctx.relay + 2 if _is(ctx.attacker, "farfetchd", "sirfetchd") else ctx.relay
