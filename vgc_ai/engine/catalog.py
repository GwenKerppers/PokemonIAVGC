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


def _js_literal_to_json(text):
    """Converte um objeto literal JS (chaves sem aspas, vírgula sobrando, aspas simples) em JSON.

    Percorre o texto respeitando strings, então `:`, `,` e `}` dentro de textos não são alterados.
    """
    out, i, n, prev = [], 0, len(text), ""
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            raw = text[i:j + 1]
            out.append(raw if c == '"' else json.dumps(raw[1:-1].replace("\\'", "'")))
            prev, i = '"', j + 1
            continue
        if c == ",":                                   # vírgula antes de } ou ]: descarta
            k = i + 1
            while k < n and text[k].isspace():
                k += 1
            if k < n and text[k] in "}]":
                i += 1
                continue
        if (c.isalnum() or c in "_$") and prev in ("{", ","):
            j = i
            while j < n and (text[j].isalnum() or text[j] in "_$"):
                j += 1
            k = j
            while k < n and text[k].isspace():
                k += 1
            if k < n and text[k] == ":":               # é uma chave: coloca aspas
                out.append(f'"{text[i:j]}"')
                prev, i = text[j - 1], j
                continue
        if not c.isspace():
            prev = c
        out.append(c)
        i += 1
    return "".join(out)


def parse_showdown_js(text):
    """Lê um arquivo de dados do Showdown em formato JS (`exports.BattleItems = {...};`).

    Pega o objeto entre a primeira `{` e a última `}`. Aceita JSON puro ou objeto literal JS
    (chaves sem aspas). Levanta ValueError, com um trecho do ponto do erro, se não conseguir.
    """
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("nenhum objeto encontrado no arquivo JS")
    body = text[start:end + 1]
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        pass
    converted = _js_literal_to_json(body)
    try:
        return json.loads(converted)
    except json.JSONDecodeError as exc:
        near = converted[max(0, exc.pos - 60):exc.pos + 60].replace("\n", " ")
        raise ValueError(f"o objeto JS não virou JSON válido ({exc.msg}); perto de: ...{near}...") from exc


def load_items():
    """Itens atuais do catálogo (dict id -> entrada Showdown); o Fling lê `fling` daqui."""
    return current_entries(load_json("items"))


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
