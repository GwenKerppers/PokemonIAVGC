"""Regras de batalha por ruleset: quais mecânicas especiais existem.

O jogo base (`gen9`) tem a Terastalização; o Pokémon Champions (`champions`, regulações M-A a M-C) tem a
Mega Evolution e **não** tem o Tera (no mod `champions` do Showdown `canTerastallize` devolve sempre `null`).
`Battle` recebe um `Rules`; sem ele usa o do ruleset ativo do catálogo (`catalog.get_ruleset()`).

Regulações futuras do Champions podem trazer o Tera de volta: aí basta uma `Rules` nova, sem mexer no motor.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    name: str
    terastallization: bool = True
    mega_evolution: bool = False


GEN9 = Rules("gen9", terastallization=True, mega_evolution=False)
CHAMPIONS = Rules("champions", terastallization=False, mega_evolution=True)
RULES = {GEN9.name: GEN9, CHAMPIONS.name: CHAMPIONS}


def rules_for(ruleset):
    if ruleset not in RULES:
        raise ValueError(f"sem regras para o ruleset {ruleset!r} (há {sorted(RULES)})")
    return RULES[ruleset]


def current_rules():
    """Regras do ruleset ativo do catálogo."""
    from vgc_ai.engine import catalog
    return rules_for(catalog.get_ruleset())
