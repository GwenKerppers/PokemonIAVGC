"""Leitura do catálogo local (baixado por scripts/build_catalog.py)."""
import json

from vgc_ai.config import PROJECT_ROOT
from vgc_ai.engine.move import Move
from vgc_ai.engine.registry import to_id

CATALOG_DIR = PROJECT_ROOT / "data" / "catalog"

# Entradas que não existem na Gen 9 de verdade (Pokémon fictícios, removidas, Z/Max...)
EXCLUDED_NONSTANDARD = {"CAP", "Past", "Unobtainable", "LGPE", "Gigantamax", "Future", "Custom"}


def load_json(name):
    path = CATALOG_DIR / f"{name}.json"
    if not path.exists():
        raise FileNotFoundError(
            f"{path} não existe. Rode: python scripts/build_catalog.py")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def parse_showdown_js(text):
    """Lê um arquivo de dados do Showdown em formato JS (`exports.BattleItems = {...};`).

    Pega o objeto entre a primeira `{` e a última `}` e o lê como JSON. Levanta ValueError
    se o conteúdo não for JSON válido (ex.: chaves sem aspas).
    """
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("nenhum objeto encontrado no arquivo JS")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"o objeto JS não é JSON válido: {exc}") from exc


def is_current(entry):
    """True se a entrada existe no jogo atual (Gen 9)."""
    if entry.get("isNonstandard") in EXCLUDED_NONSTANDARD:
        return False
    if entry.get("isZ") or entry.get("isMax"):
        return False
    return True


def current_entries(data):
    return {k: v for k, v in data.items() if is_current(v)}


def load_moves(only_current=True):
    data = load_json("moves")
    if only_current:
        data = current_entries(data)
    return {k: Move.from_showdown(v) for k, v in data.items()}


def load_abilities(only_current=True):
    data = load_json("abilities")
    return current_entries(data) if only_current else data


def abilities_from_pokedex(pokedex):
    """Monta {id: {name, species}} com as abilities das espécies atuais (Gen 9)."""
    out = {}
    for key, sp in pokedex.items():
        if not is_current(sp):
            continue
        for _slot, name in (sp.get("abilities") or {}).items():
            entry = out.setdefault(to_id(name), {"name": name, "species": []})
            entry["species"].append(sp.get("name", key))
    return out
