"""Leitura do catálogo local.

Há um catálogo por **ruleset**:
- `gen9` (padrão): Gen 9 do jogo principal, em `data/catalog/*.json` (baixado por scripts/build_catalog.py);
- `champions`: Pokémon Champions, em `data/catalog/champions/` (gerado do mod `champions` do Pokémon
  Showdown por scripts/build_champions_catalog.py), com a lista de Pokémon legais por regulação.

O ruleset ativo vale para todo o processo: `set_ruleset(...)`, `using_ruleset(...)` (temporário) ou a
variável de ambiente `VGC_RULESET`. Os módulos do motor só leem o catálogo por aqui.
"""
import json
import os
from contextlib import contextmanager

from vgc_ai.config import PROJECT_ROOT
from vgc_ai.engine.move import Move
from vgc_ai.engine.registry import to_id

CATALOG_DIR = PROJECT_ROOT / "data" / "catalog"
DEFAULT_RULESET = "gen9"
_ruleset = os.environ.get("VGC_RULESET", DEFAULT_RULESET)

# Entradas que não existem na Gen 9 de verdade (Pokémon fictícios, removidas, Z/Max...)
EXCLUDED_NONSTANDARD = {"CAP", "Past", "Unobtainable", "LGPE", "Gigantamax", "Future", "Custom"}


def catalog_dir(ruleset=None):
    """Pasta do catálogo de um ruleset (o ativo, se `ruleset` for None)."""
    ruleset = ruleset or _ruleset
    return CATALOG_DIR if ruleset == DEFAULT_RULESET else CATALOG_DIR / ruleset


def get_ruleset():
    return _ruleset


def set_ruleset(name):
    """Troca o ruleset ativo e devolve o anterior. `ValueError` se não houver catálogo para ele."""
    global _ruleset
    if name != DEFAULT_RULESET and not (CATALOG_DIR / name).is_dir():
        raise ValueError(f"ruleset desconhecido: {name!r} (sem pasta {CATALOG_DIR / name})")
    previous, _ruleset = _ruleset, name
    return previous


@contextmanager
def using_ruleset(name):
    """Ativa `name` dentro do bloco e restaura o ruleset anterior ao sair."""
    previous = set_ruleset(name)
    try:
        yield
    finally:
        set_ruleset(previous)


def load_json(name, ruleset=None):
    path = catalog_dir(ruleset) / f"{name}.json"
    if not path.exists():
        script = "build_catalog.py" if (ruleset or _ruleset) == DEFAULT_RULESET else "build_champions_catalog.py"
        raise FileNotFoundError(f"{path} não existe. Rode: python scripts/{script}")
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def known_item_ids():
    """Ids dos itens atuais em qualquer ruleset com catálogo (um item pode ser só do Champions, como a Leek)."""
    ids = set()
    for ruleset in (DEFAULT_RULESET, "champions"):
        try:
            entries = current_entries(load_json("items", ruleset))
        except FileNotFoundError:
            continue
        ids |= {to_id(v.get("name", k)) for k, v in entries.items()}
    return ids


def load_meta(ruleset=None):
    """`meta.json` do catálogo do Champions: commit do Showdown usado, contagens e mecânicas."""
    return load_json("meta", ruleset)


def load_regulation(regulation=None, ruleset="champions"):
    """Regulação do Champions: formato, regras (duplas, nível, 4 de 6, Tera ligado?) e `species`/`megas` legais.
    Sem `regulation`, a padrão do catálogo (a mais recente)."""
    legal = load_json("legal", ruleset)
    regulation = regulation or legal["default"]
    if regulation not in legal["regulations"]:
        raise ValueError(f"regulação desconhecida: {regulation!r} (há {sorted(legal['regulations'])})")
    return {"id": regulation, **legal["regulations"][regulation]}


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
