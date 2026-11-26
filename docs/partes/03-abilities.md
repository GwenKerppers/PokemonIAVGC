# Parte 3 — Abilities

## O que é
Cada ability é uma classe com ganchos `on_<evento>`, registrada com `@ability("Nome")`. Ficam em `vgc_ai/engine/abilities/`, divididas por tema.

## Arquivos (`engine/abilities/`)
`absorb` · `ally_support` · `boosts` · `contact` · `crit_secondary` · `field` · `item_use` · `kos_and_copies` · `misc` · `power` · `priority_accuracy` · `residual` · `ruin_paradox` · `stats` · `status` · `typechange`

`__init__.py` importa todos os módulos (isso é o que **registra** as abilities). Módulo novo ⇒ adicionar ao import do `__init__.py`.

## Como adicionar
```python
@ability("Volt Absorb", breakable=True)
class VoltAbsorb(AbilityBase):
    def on_defender_try_hit(self, ctx):
        if ctx.move.type == "Electric":
            ctx.battle.heal(ctx.defender, ctx.defender.max_hp // 4, effect=self.id)
            return False
```
Várias abilities parecidas usam fábricas (ex.: `_absorb(...)` em `absorb.py`), por isso o número de `@ability` no código é menor que o de abilities cobertas.

## Flags de classe
`breakable`, `suppressible`, `ignores_target_abilities`, `suppresses_weather`, `ignores_par_speed_drop`, `ignores_burn_penalty`, `pending`. **`pending="texto (área)"`** marca o que ainda depende de outra peça e aparece no relatório de cobertura.

## Regras
- Escolha o tema do arquivo pelo **efeito**, não pelo nome da ability.
- Ability que depende de item, golpe ou outra peça ainda inexistente: implemente o que dá e preencha `pending`.
- Ability nova ⇒ teste em `tests/test_abilities.py` ou `tests/test_abilities2.py`.

## Verificar
```bash
python -m unittest tests.test_abilities tests.test_abilities2
python scripts/coverage_report.py     # regenera docs/COVERAGE.md
python scripts/verify.py              # item 5 lista abilities registradas fora do catálogo
```

## Estado e pendências
Números atuais: sempre em `docs/COVERAGE.md` (gerado; o catálogo de abilities vem de `abilities.js`, então a contagem muda ao refazer o catálogo).
Com pendência: Multitype (tipo do Arceus conforme a Plate, fica no montador de times) e Teraform Zero (Stellar não é suportada).
Terastalização (`abilities/tera.py`): Teraform Zero e as 4 Embody Aspect (Ogerpon, +1 em um stat uma vez por batalha).
Commander (`abilities/commander.py`, só em duplas): Tatsugiri entra no Dondozo (condições `commanding`/`commanded`; o Tatsugiri não age nem pode ser alvo ou trocado; o Dondozo ganha +2 em tudo). Order Up usa a forma do Tatsugiri.
Também feitas: Opportunist e Illusion (em `kos_and_copies.py`; a Illusion só guarda o nome aparente em `ability_state["illusion"]`, use `battle.apparent_name(p)`), Comatose (completa), Imposter, e as abilities de item (`abilities/item_use.py`): Unburden, Pickup, Pickpocket, Magician, Symbiosis, Harvest, Cud Chew, Ripen, Cheek Pouch, Klutz, Gluttony, Sticky Hold, Unnerve/As One, Protosynthesis/Quark Drive. Ver `docs/partes/08-itens.md`.
Ainda faltam as que mudam de forma e dependem de recalcular stats (o motor recebe os stats prontos do montador de times): Battle Bond, Gulp Missile, Shields Down, Zero to Hero, Tera Shell e Tera Shift.
