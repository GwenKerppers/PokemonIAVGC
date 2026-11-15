"""Registro de abilities.

Para adicionar uma ability, crie uma classe com métodos `on_<evento>` e
decore com @ability("Nome Exibido"). Veja docs/ENGINE.md para os eventos.
"""
import re


def to_id(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


class AbilityBase:
    id = ""
    name = ""
    # Mold Breaker e similares ignoram abilities com breakable=True do alvo.
    breakable = False
    # Abilities com suppressible=False não são anuladas por Neutralizing Gas/Gastro Acid.
    suppressible = True
    ignores_target_abilities = False   # Mold Breaker, Teravolt, Turboblaze
    suppresses_weather = False         # Cloud Nine, Air Lock
    ignores_par_speed_drop = False     # Quick Feet
    ignores_burn_penalty = False       # Guts
    # Descreve o que depende de peças que ainda serão ligadas (cálculo de dano,
    # movimentos, itens). O relatório de cobertura lista essas pendências.
    pending = ""


ABILITIES = {}


def ability(name, **attrs):
    def deco(cls):
        cls.id = to_id(name)
        cls.name = name
        if cls.id in ABILITIES:
            raise ValueError(f"Ability registrada duas vezes: {name}")
        for k, v in attrs.items():
            setattr(cls, k, v)
        ABILITIES[cls.id] = cls()
        return cls
    return deco
