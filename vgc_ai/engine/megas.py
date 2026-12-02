"""Dados da Mega Evolução: a forma Mega de um Pokémon e a ligação com a Mega Stone.

`BattlePokemon.mega` guarda um `MegaForme` (ou None). Quem monta o time (gerador de times, testes) o preenche
a partir do catálogo com `attach_mega`; o motor de batalha só lê o `MegaForme`, sem consultar o catálogo.
"""
from dataclasses import dataclass

from vgc_ai.engine.registry import to_id


@dataclass(frozen=True)
class MegaForme:
    species: str          # nome da forma Mega, ex.: "Absol-Mega-Z"
    stone: str            # id da Mega Stone que habilita a Mega, ex.: "absolitez"
    types: tuple          # tipos da Mega
    base_stats: dict      # stats base da Mega (hp, atk, def, spa, spd, spe)
    ability: str          # id da habilidade da Mega (a do slot 0, como no Showdown)
    weight: int           # peso em hectogramas


def mega_forme_for(species_name, item_id, pokedex, items):
    """`MegaForme` que `item_id` habilita para `species_name` (nome da espécie, ex. "Meowstic-F"); None se não habilita.

    `items`: catálogo de itens (id -> entrada com `megaStone: {espécie: forma Mega}`); `pokedex`: id -> espécie.
    """
    entry = items.get(to_id(item_id)) if item_id else None
    mega_name = ((entry or {}).get("megaStone") or {}).get(species_name)
    if not mega_name:
        return None
    mega = pokedex.get(to_id(mega_name))
    if mega is None:
        return None
    ability = (mega.get("abilities") or {}).get("0", "")
    return MegaForme(species=mega["name"], stone=to_id(item_id), types=tuple(mega["types"]),
                     base_stats=dict(mega["baseStats"]), ability=to_id(ability),
                     weight=int(mega.get("weighthg") or round(float(mega.get("weightkg", 10)) * 10)))


def attach_mega(pokemon, pokedex, items):
    """Preenche `pokemon.mega` se o item que ele segura é a Mega Stone da espécie dele. Devolve o `MegaForme` ou None."""
    pokemon.mega = mega_forme_for(pokemon.species, pokemon.item, pokedex, items)
    return pokemon.mega
