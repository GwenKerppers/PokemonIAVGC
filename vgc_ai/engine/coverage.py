"""Relatório de cobertura: o que do catálogo o motor já implementa."""
from vgc_ai.engine import abilities as _abilities  # noqa: F401  (registra tudo)
from vgc_ai.engine.registry import ABILITIES, to_id


def ability_coverage(catalog):
    """catalog: dict id -> entrada (com 'name' e opcionalmente 'shortDesc')."""
    done, pending, missing = [], [], []
    for aid, entry in sorted(catalog.items(), key=lambda kv: kv[1].get("name", kv[0])):
        name = entry.get("name", aid)
        impl = ABILITIES.get(to_id(name))
        if impl is None:
            missing.append((name, entry.get("shortDesc", "")))
        elif impl.pending:
            pending.append((name, impl.pending))
        else:
            done.append(name)
    extra = sorted(a.name for a in ABILITIES.values()
                   if to_id(a.name) not in {to_id(e.get("name", k)) for k, e in catalog.items()})
    return {"done": done, "pending": pending, "missing": missing, "extra": extra}


def render_markdown(cov, total_moves=None):
    n = len(cov["done"]) + len(cov["pending"]) + len(cov["missing"])
    lines = ["# Cobertura do motor", "",
             "Gerado por `python scripts/coverage_report.py`. Não edite à mão.", "",
             "## Abilities", "",
             f"- Catálogo (Gen 9): **{n}**",
             f"- Completas: **{len(cov['done'])}**",
             f"- Implementadas, com parte dependente de outra peça: **{len(cov['pending'])}**",
             f"- Faltando: **{len(cov['missing'])}**", ""]
    if total_moves is not None:
        lines += ["## Golpes", "", f"- Catálogo (Gen 9): **{total_moves}** (implementação na fase seguinte)", ""]
    if cov["pending"]:
        lines += ["### Com pendência", ""]
        lines += [f"- **{name}**: {why}" for name, why in cov["pending"]]
        lines.append("")
    if cov["missing"]:
        lines += ["### Faltando", ""]
        lines += [f"- **{name}**: {desc}" if desc else f"- **{name}**" for name, desc in cov["missing"]]
        lines.append("")
    if cov["extra"]:
        lines += ["### Registradas mas ausentes do catálogo (conferir o nome)", ""]
        lines += [f"- {name}" for name in cov["extra"]]
        lines.append("")
    return "\n".join(lines)
