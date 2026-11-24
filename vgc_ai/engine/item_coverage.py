"""Relatório de cobertura de itens: o que está registrado e, se houver catálogo, o que falta."""
from vgc_ai.engine import items as _items  # noqa: F401  (registra tudo)
from vgc_ai.engine.registry import ITEMS, to_id


def item_coverage(catalog=None):
    """catalog: dict id -> entrada Showdown (ou None se items.json não existe).

    Sem catálogo só dá para listar os implementados. Com catálogo, Poké Bolas ficam de fora
    (não são itens de batalha segurados).
    """
    implemented = sorted(i.name for i in ITEMS.values() if not i.pending)
    pending = sorted((i.name, i.pending) for i in ITEMS.values() if i.pending)
    if catalog is None:
        return {"catalog": None, "done": implemented, "pending": pending,
                "missing": [], "extra": []}
    done, miss = [], []
    known = {to_id(e.get("name", k)) for k, e in catalog.items()}
    for iid, entry in sorted(catalog.items(), key=lambda kv: kv[1].get("name", kv[0])):
        if entry.get("isPokeball"):
            continue
        name = entry.get("name", iid)
        impl = ITEMS.get(to_id(name))
        if impl is None:
            miss.append((name, entry.get("shortDesc", "")))
        elif not impl.pending:
            done.append(name)
    return {"catalog": len(catalog), "done": done,
            "pending": pending, "missing": miss,
            "extra": sorted(i.name for i in ITEMS.values() if i.id not in known)}


def render_markdown(cov):
    lines = ["# Cobertura de itens", "",
             "Gerado por `python scripts/items_report.py`. Não edite à mão.", ""]
    if cov["catalog"] is None:
        lines += ["O catálogo de itens (`data/catalog/items.json`) **não existe**; rode "
                  "`python scripts/build_catalog.py` (precisa de internet) para ver o que falta.", "",
                  f"- Itens implementados: **{len(cov['done'])}**",
                  f"- Implementados, com parte dependente de outra peça: **{len(cov['pending'])}**", ""]
    else:
        lines += [f"- Catálogo (Gen 9, sem Poké Bolas): **{len(cov['done']) + len(cov['pending']) + len(cov['missing'])}**",
                  f"- Completos: **{len(cov['done'])}**",
                  f"- Implementados, com parte dependente de outra peça: **{len(cov['pending'])}**",
                  f"- Faltando: **{len(cov['missing'])}**", ""]
    if cov["pending"]:
        lines += ["### Com pendência", ""]
        lines += [f"- **{n}**: {why}" for n, why in cov["pending"]]
        lines.append("")
    if cov["catalog"] is None:
        lines += ["### Implementados", ""]
        lines += [f"- {n}" for n in cov["done"]]
        lines.append("")
    if cov["missing"]:
        lines += ["### Faltando", ""]
        lines += [f"- **{n}**: {d}" if d else f"- **{n}**" for n, d in cov["missing"]]
        lines.append("")
    if cov["extra"]:
        lines += ["### Registrados mas ausentes do catálogo (conferir o nome)", ""]
        lines += [f"- {n}" for n in cov["extra"]]
        lines.append("")
    return "\n".join(lines)
