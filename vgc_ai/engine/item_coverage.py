"""Relatório de cobertura de itens: o que está registrado e, se houver catálogo, o que falta."""
from vgc_ai.engine import items as _items  # noqa: F401  (registra tudo)
from vgc_ai.engine.registry import ITEMS, to_id


# Itens do catálogo sem nenhum efeito em batalha (evolução, EVs, venda, receitas...).
NO_BATTLE_EFFECT = {
    "Auspicious Armor", "Malicious Armor", "Berry Sweet", "Big Nugget", "Black Augurite", "Blank Plate",
    "Bottle Cap", "Gold Bottle Cap", "Chipped Pot", "Cracked Pot", "Clover Sweet", "Flower Sweet",
    "Love Sweet", "Ribbon Sweet", "Star Sweet", "Strawberry Sweet", "Sweet Apple", "Syrupy Apple",
    "Tart Apple", "Dawn Stone", "Dusk Stone", "Fire Stone", "Ice Stone", "Leaf Stone", "Moon Stone",
    "Shiny Stone", "Sun Stone", "Thunder Stone", "Water Stone", "Oval Stone", "Dragon Scale",
    "Dubious Disc", "Electirizer", "Magmarizer", "Protector", "Reaper Cloth", "Up-Grade",
    "Galarica Cuff", "Galarica Wreath", "Masterpiece Teacup", "Unremarkable Teacup", "Metal Alloy",
    "Peat Block", "Prism Scale", "Rare Bone", "Pretty Feather", "Grepa Berry", "Hondew Berry",
    "Kelpsy Berry", "Pomeg Berry", "Qualot Berry", "Tamato Berry",
}

# Itens com efeito em batalha que dependem de uma peça que o motor ainda não tem.
DEPENDS = {
    "Legend Plate": "efeito sobre Judgment/forma do Arceus",
    "Eviolite": "saber se o Pokémon ainda evolui (dados do pokédex: evos)",
    "Figy Berry": "natureza do Pokémon (confusão)", "Wiki Berry": "natureza do Pokémon (confusão)",
    "Mago Berry": "natureza do Pokémon (confusão)", "Aguav Berry": "natureza do Pokémon (confusão)",
    "Iapapa Berry": "natureza do Pokémon (confusão)",
    "Metronome": "contador de uso consecutivo do mesmo golpe",
    "Ring Target": "evento para anular imunidades de tipo",
    "Grip Claw": "duração de golpes de prender (Partially Trapped)",
    "Binding Band": "dano de golpes de prender (Partially Trapped)",
    "Destiny Knot": "gancho no volátil Attract",
}


def item_coverage(catalog=None, also_known=()):
    """catalog: dict id -> entrada Showdown (ou None se items.json não existe).

    Sem catálogo só dá para listar os implementados. Com catálogo, Poké Bolas ficam de fora
    (não são itens de batalha segurados). `also_known`: ids de itens de outros rulesets, para não
    listar como "ausente" um item registrado que existe só lá (a Leek é do Champions).
    """
    implemented = sorted(i.name for i in ITEMS.values() if not i.pending)
    pending = sorted((i.name, i.pending) for i in ITEMS.values() if i.pending)
    if catalog is None:
        return {"catalog": None, "done": implemented, "pending": pending, "no_effect": [],
                "blocked": [], "missing": [], "extra": []}
    done, miss, no_effect, blocked = [], [], [], []
    known = {to_id(e.get("name", k)) for k, e in catalog.items()} | set(also_known)
    for iid, entry in sorted(catalog.items(), key=lambda kv: kv[1].get("name", kv[0])):
        if entry.get("isPokeball"):
            continue
        name = entry.get("name", iid)
        impl = ITEMS.get(to_id(name))
        if impl is None and entry.get("megaStone"):
            done.append(name)                    # Mega Stone: o efeito é a mecânica `Battle.mega_evolve` (+ pedra irremovível)
        elif impl is None:
            if name in NO_BATTLE_EFFECT:
                no_effect.append(name)
            elif name in DEPENDS:
                blocked.append((name, DEPENDS[name]))
            else:
                miss.append((name, entry.get("shortDesc", "")))
        elif not impl.pending:
            done.append(name)
    return {"catalog": len(catalog), "done": done, "no_effect": no_effect, "blocked": blocked,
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
        total = (len(cov["done"]) + len(cov["pending"]) + len(cov["missing"])
                 + len(cov["no_effect"]) + len(cov["blocked"]))
        lines += [f"- Catálogo (Gen 9, sem Poké Bolas): **{total}**",
                  f"- Completos: **{len(cov['done'])}**",
                  f"- Implementados, com parte dependente de outra peça: **{len(cov['pending'])}**",
                  f"- Faltando, dependem de outra peça: **{len(cov['blocked'])}**",
                  f"- Faltando (a fazer): **{len(cov['missing'])}**",
                  f"- Sem efeito em batalha (nada a fazer): **{len(cov['no_effect'])}**", ""]
    if cov["pending"]:
        lines += ["### Com pendência", ""]
        lines += [f"- **{n}**: {why}" for n, why in cov["pending"]]
        lines.append("")
    if cov["catalog"] is None:
        lines += ["### Implementados", ""]
        lines += [f"- {n}" for n in cov["done"]]
        lines.append("")
    if cov["blocked"]:
        lines += ["### Faltando, dependem de outra peça", ""]
        lines += [f"- **{n}**: {why}" for n, why in cov["blocked"]]
        lines.append("")
    if cov["missing"]:
        lines += ["### Faltando (a fazer)", ""]
        lines += [f"- **{n}**: {d}" if d else f"- **{n}**" for n, d in cov["missing"]]
        lines.append("")
    if cov["no_effect"]:
        lines += ["### Sem efeito em batalha", "", ", ".join(cov["no_effect"]), ""]
    if cov["extra"]:
        lines += ["### Registrados mas ausentes do catálogo (conferir o nome)", ""]
        lines += [f"- {n}" for n in cov["extra"]]
        lines.append("")
    return "\n".join(lines)
