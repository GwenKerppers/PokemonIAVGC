"""Itens cujo efeito mora em outra peça (abilities, golpes) ou ainda não têm ganchos próprios."""
from vgc_ai.engine.registry import ItemBase, item


@item("Booster Energy", species_bound=True)
class BoosterEnergy(ItemBase):
    """Ativa Protosynthesis/Quark Drive sem clima/terreno (ver abilities/ruin_paradox.py).

    No jogo não pode ser tirado de Pokémon Paradoxo (pela espécie); aqui usamos a ability
    (Protosynthesis/Quark Drive) como aproximação até o motor conhecer a espécie.
    """

    def can_take(self, battle, holder):
        return holder.ability not in ("protosynthesis", "quarkdrive")
