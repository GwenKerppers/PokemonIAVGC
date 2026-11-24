"""Baixa o catálogo de dados (golpes, espécies, learnsets) do Pokémon Showdown.

Uso (precisa de internet, roda uma vez):
    python scripts/build_catalog.py

Os arquivos vão para data/catalog/. A lista de abilities é montada a partir do
pokedex (cada espécie já informa suas abilities).
"""
import json
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from vgc_ai.engine.catalog import CATALOG_DIR, abilities_from_pokedex, parse_showdown_js  # noqa: E402

BASE = "https://play.pokemonshowdown.com/data"
REQUIRED = ["moves", "pokedex", "learnsets"]
OPTIONAL = ["abilities", "items"]      # nem todo arquivo existe no servidor


def fetch(name):
    """Tenta `<nome>.json`; se o servidor não tiver, tenta `<nome>.js` (formato JS do Showdown)."""
    try:
        resp = requests.get(f"{BASE}/{name}.json", timeout=60)
        resp.raise_for_status()
        return resp.json()
    except Exception as first:  # noqa: BLE001
        try:
            resp = requests.get(f"{BASE}/{name}.js", timeout=60)
            resp.raise_for_status()
            data = parse_showdown_js(resp.text)
            print(f"[info] {name}: lido de {name}.js (o .json falhou: {first.__class__.__name__})")
            return data
        except Exception as second:  # noqa: BLE001
            raise RuntimeError(f"{name}.json: {first.__class__.__name__}; "
                               f"{name}.js: {second.__class__.__name__}: {second}") from second


def save(name, data):
    with open(CATALOG_DIR / f"{name}.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def main():
    CATALOG_DIR.mkdir(parents=True, exist_ok=True)
    data = {}
    failed = False
    for name in REQUIRED:
        try:
            data[name] = fetch(name)
            save(name, data[name])
            print(f"[ok] {name}: {len(data[name])} entradas")
        except Exception as exc:  # noqa: BLE001
            print(f"[ERRO] {name}: {exc}")
            failed = True
    if failed:
        print("\nUm arquivo obrigatório falhou. Confira a conexão e me mande a mensagem acima.")
        sys.exit(1)

    for name in OPTIONAL:
        try:
            data[name] = fetch(name)
            save(name, data[name])
            print(f"[ok] {name}: {len(data[name])} entradas")
        except Exception as exc:  # noqa: BLE001
            print(f"[aviso] {name} indisponível no servidor: {exc}")

    if "abilities" not in data:
        abilities = abilities_from_pokedex(data["pokedex"])
        save("abilities", abilities)
        print(f"[ok] abilities (montadas a partir do pokedex): {len(abilities)} entradas")


if __name__ == "__main__":
    main()
