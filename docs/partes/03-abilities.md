# Parte 3 — Abilities

## O que é
Cada ability é uma classe com ganchos `on_<evento>`, registrada com `@ability("Nome")`. Ficam em `vgc_ai/engine/abilities/`, divididas por tema.

## Arquivos (`engine/abilities/`)
`absorb` · `ally_support` · `boosts` · `contact` · `crit_secondary` · `field` · `kos_and_copies` · `misc` · `power` · `priority_accuracy` · `residual` · `ruin_paradox` · `stats` · `status` · `typechange`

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
Números atuais: sempre em `docs/COVERAGE.md` (em 2026-11-24: 273 no catálogo, 245 completas, 2 com pendência, 26 faltando).
Faltando (lista completa no relatório): Battle Bond, Cheek Pouch, Commander, Cud Chew, Embody Aspect (4), Gluttony, Gulp Missile, Harvest, Illusion, Imposter, Magician, Opportunist, Pickpocket, Pickup, Ripen, Shields Down, Sticky Hold, Symbiosis, Tera Shell, Tera Shift, Teraform Zero, Unburden, Zero to Hero.
Várias dessas agora só dependem de golpes de item ou do `item_of`/`take_item` (Unburden, Pickup, Pickpocket, Magician, Sticky Hold, Symbiosis, Harvest, Cud Chew, Ripen, Gluttony, Cheek Pouch): ver `docs/partes/08-itens.md`.
Com pendência: Multitype (tipo do Arceus conforme a Plate, fica no montador de times) e Comatose (golpes Sleep Talk/Snore).
Feitas com a fase de itens: Klutz, Unnerve e As One (bloqueiam berries), Protosynthesis e Quark Drive (Booster Energy).
Em aberto: 17 abilities registradas que não aparecem no catálogo atual (Aerilate, Desolate Land, Mummy, Normalize...). Decidir com o dono se ficam (formas fora do Gen 9 atual) ou se o nome está errado.
