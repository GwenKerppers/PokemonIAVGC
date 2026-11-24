"""Itens cujo efeito mora em outra peça (abilities, golpes) ou ainda não têm ganchos próprios."""
from vgc_ai.engine.registry import ItemBase, item


@item("Booster Energy")
class BoosterEnergy(ItemBase):
    """Ativa Protosynthesis/Quark Drive sem clima/terreno (ver abilities/ruin_paradox.py).

    pending: não pode ser tirado nem trocado de Pokémon com essas abilities (Knock Off/Trick).
    """
    pending = "Knock Off/Trick não podem afetar quem tem Protosynthesis/Quark Drive (golpes pendentes)"
