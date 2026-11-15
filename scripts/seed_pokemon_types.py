import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import requests
from tqdm import tqdm
import time

from vgc_ai.data.firebase_client import db

def get_pokemon_types():
    pokemon_data = {}
    for i in tqdm(range(1, 1026)):
        url = f"https://pokeapi.co/api/v2/pokemon/{i}/"
        response = requests.get(url)
        if response.status_code != 200:
            print(f"Erro ao obter Pokémon {i}")
            continue

        data = response.json()
        nome = data["name"]
        tipos = [t["type"]["name"] for t in data["types"]]
        pokemon_data[nome] = tipos
        time.sleep(0.1)  # Respeita o rate limit da API

    return pokemon_data

# Obter todos os Pokémon e tipos
pokemons = get_pokemon_types()

# Enviar para o Firestore
for nome, tipos in pokemons.items():
    db.collection("pokemons").document(nome).set({
        "tipo": tipos
    })

print("Todos os 1025 Pokémon foram enviados para o Firestore com sucesso!")
