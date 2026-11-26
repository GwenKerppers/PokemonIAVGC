# Parte 9 — Fase 4: ligar o motor ao `main.py` (plano)

Status: **passo 1 feito** (`engine/stats.py` + `BattlePokemon.recalc_stats`); os demais passos aguardam as decisões da seção 5. Escrito depois de ler `main.py`, `data/team_builder.py`, `models/pokemon.py`, `battle/*` e o formato do catálogo. As decisões da seção 5 precisam do dono.

## 1. Como as duas partes funcionam hoje

| | Código antigo (`main.py`) | Motor novo (`vgc_ai/engine`) |
|---|---|---|
| Dados | PokéAPI + Firestore (precisa de internet) | catálogo local em `data/catalog/` |
| Time | 6 Pokémon sorteados por id (1 a 1025), natureza do Firestore | recebe `BattlePokemon` prontos |
| Golpes | **todos** os golpes aprendíveis (nomes da PokéAPI); a rede tem 1 saída por golpe | 4 golpes (`Move`) por Pokémon |
| Stats | `calculate_final_stats` (base, IV, EV, natureza, nível) dentro do `Pokemon` | recebe o dicionário `stats` pronto |
| Ability/item/Tera | ability opcional, sem item nem Tera | ability, item e `tera_type` |
| IA | uma rede por Pokémon, estado de 6 números (HP dos dois e tipos) | não tem IA |
| Laço de batalha | `Battle.battle_turn` em `vgc_ai/battle/battle.py` | `turn.run_turn(battle, actions)` |

O motor novo não conhece IV, EV nem natureza. Por isso as abilities que mudam de forma (Battle Bond, Gulp Missile, Shields Down, Zero to Hero, Tera Shell/Shift) ainda não existem: trocar de forma exige recalcular os stats com os mesmos IV/EV/natureza.

## 2. Arquitetura proposta

```
vgc_ai/engine/stats.py      (novo, só motor)  NATURES, calc_stat, calc_hp, compute_stats(base, ivs, evs, natureza, nível)
vgc_ai/engine/pokemon.py    BattlePokemon guarda ivs, evs, nature, level e ganha recalc_stats(base_stats_novos)
vgc_ai/engine/teams.py      (novo, só motor)  random_team(rng, ...): espécie, ability, 4 golpes, item, Tera, IV/EV/natureza a partir do catálogo
vgc_ai/engine/actions.py    (novo, só motor)  legal_actions(battle, pokemon): golpes (PP, disable), alvos, trocas, opção de Tera
vgc_ai/bridge/              (novo; único lugar que importa motor e código antigo)
    policy.py               interface Policy.choose(battle, side, legal_actions) -> Action
    runner.py               play_match(policy1, policy2, seed) usando run_turn
    legacy_agent.py         adapta as redes por Pokémon do código antigo à interface Policy
main.py                     passa a usar o runner (o caminho antigo fica atrás de uma opção até estabilizar)
```

Regras: `vgc_ai/engine/**` continua sem importar `models/battle/data/ai` nem TensorFlow (o `verify.py` checa). Só `vgc_ai/bridge/` pode importar os dois lados.

## 3. Passos (cada um termina com `python scripts/verify.py` e commit)

1. **(feito)** **`engine/stats.py`**: fórmula dos stats (nível 50) e tabela das 25 naturezas; `BattlePokemon` passa a guardar IV/EV/natureza/nível. Teste: stats de Pokémon conhecidos (valores do Showdown) e `recalc_stats` mantendo o HP atual proporcional.
2. **`engine/teams.py`**: gerador offline a partir do catálogo (pokédex atual, `learnsets` com origem Gen 9, abilities da espécie, itens registrados). Teste de legalidade: golpes ∈ learnset Gen 9, ability ∈ abilities da espécie, 4 golpes distintos, item existe.
3. **`engine/actions.py`**: `legal_actions` (golpes com PP e sem disable/Choice lock/Taunt, alvos válidos por tipo de alvo, trocas permitidas por `can_switch`, Tera). Teste por cenário.
4. **`scripts/fuzz_battles.py`**: milhares de batalhas aleatórias com sementes fixas (política aleatória sobre `legal_actions`). Critério: nenhuma exceção, toda batalha termina. É o jeito mais rápido de achar bugs do motor com times reais.
5. **`bridge/`**: `Policy`, `runner`, adaptação das redes antigas; `main.py` chama o runner.
6. **Limpeza**: quando o caminho novo estiver estável, aposentar `battle/battle.py`, `models/move.py`, `models/ability.py`, `battle/weather.py`, `battle/terrain.py` e as dependências de PokéAPI/Firestore que sobrarem. A IA (estado, recompensa, treino) sobre `Action`/`TurnResult` é a fase 5.

Os passos 1 a 4 não dependem do código antigo e podem ser feitos e testados sem internet.

## 4. Riscos conhecidos

- Rede por Pokémon com saída "uma por golpe aprendível" não cabe em 4 golpes; a IA precisa ser redesenhada na fase 5 (o plano do passo 5 só liga a interface, não o treino).
- Reprodutibilidade: o motor aceita RNG injetável (`Battle(..., rng=...)`), então o runner e o fuzz usam sementes.
- Itens e golpes que dependem de `catalog_moves` (Metronome, Copycat) e `catalog_items` (Fling) precisam ser carregados pelo runner (`catalog.load_moves()`, `catalog.load_items()`).
- Formas de Pokémon (Mega não existe na Gen 9; formas regionais e as de Terapagos/Ogerpon vêm do pokédex como espécies separadas).

## 5. Decisões do dono (com a minha recomendação)

1. **Gerar os times pelo catálogo, offline**, em vez de PokéAPI/Firestore? *Recomendo sim*: é determinístico, não precisa de internet e usa os mesmos dados do motor.
2. **4 golpes por Pokémon** (regra do VGC) em vez de todos os golpes aprendíveis? *Recomendo sim*.
3. **IV**: 31 fixos (padrão competitivo) ou aleatórios como hoje? *Recomendo 31 fixos.* **EV**: manter os spreads aleatórios atuais (252/252 + resto)? *Recomendo manter.* **Natureza** aleatória? *Sim.*
4. **Itens e tipo Tera** sorteados por Pokémon? *Recomendo sim* (item da lista de itens implementados, sem repetir itens no time; Tera aleatório).
5. **Formato**: levar 6 e escolher 4 (VGC) ou jogar com os 6? *Recomendo levar 6 e escolher 4*, com a escolha aleatória no começo.
6. **Restritos/lendários**: usar uma lista local de banidos (copiada do Firestore para um arquivo) ou liberar tudo? *Recomendo copiar a lista para `data/` e usá-la.*
7. **IA** (fase 5): manter uma rede por Pokémon como hoje ou uma por jogador? Pode ficar para depois.

Se você responder "pode seguir com as recomendações", eu começo pelo passo 1.
