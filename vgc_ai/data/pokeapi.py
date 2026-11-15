"""Consultas à PokéAPI via pokebase."""
import pokebase as pb


def get_pokemon_types_by_name(name):
    try:
        poke = pb.pokemon(name.lower())
        if poke and poke.types:
            types = [t.type.name.lower() for t in poke.types]
            if len(types) == 1:
                return types[0], None
            return types[0], types[1]
    except Exception as e:
        print(f"Erro ao buscar tipos de {name}: {e}")
    return "normal", None
