# Parte 9 — Fase 4: ligar o motor ao `main.py` (plano)

Status: **passos 1 a 5 feitos, menos a adaptação das redes antigas** (`engine/stats.py`, `engine/teams.py`, `engine/actions.py`, `engine/simulate.py` + `scripts/fuzz_battles.py`, `bridge/` e o `main.py` novo). Faltam o passo 5b (redes antigas como `Policy`) e o 6 (limpeza). As decisões da seção 5 foram confirmadas pelo dono com as recomendações (exceto a 7, da IA, que fica para a fase 5). Escrito depois de ler `main.py`, `data/team_builder.py`, `models/pokemon.py`, `battle/*` e o formato do catálogo.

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
2. **(feito)** **`engine/teams.py`**: gerador offline a partir do catálogo (pokédex atual, `learnsets` com origem Gen 9, abilities da espécie, itens registrados). Teste de legalidade: golpes ∈ learnset Gen 9, ability ∈ abilities da espécie, 4 golpes distintos, item existe.
3. **(feito)** **`engine/actions.py`**: `legal_actions` (golpes com PP e sem disable/Choice lock/Taunt, alvos válidos por tipo de alvo, trocas permitidas por `can_switch`, Tera). Teste por cenário.
4. **(feito)** **`scripts/fuzz_battles.py`**: milhares de batalhas aleatórias com sementes fixas (política aleatória sobre `legal_actions`). Critério: nenhuma exceção, toda batalha termina. É o jeito mais rápido de achar bugs do motor com times reais.
5. **(feito)** **`bridge/`**: `Policy`, políticas aleatória e heurística, `runner`; `main.py` chama o runner (o fluxo antigo ficou atrás de `--legacy`). **5b (a fazer)**: adaptar as redes antigas à interface `Policy`.
6. **Limpeza**: quando o caminho novo estiver estável, aposentar `battle/battle.py`, `models/move.py`, `models/ability.py`, `battle/weather.py`, `battle/terrain.py` e as dependências de PokéAPI/Firestore que sobrarem. A IA (estado, recompensa, treino) sobre `Action`/`TurnResult` é a fase 5.

Os passos 1 a 4 não dependem do código antigo e podem ser feitos e testados sem internet.

## 4. Riscos conhecidos

- Rede por Pokémon com saída "uma por golpe aprendível" não cabe em 4 golpes; a IA precisa ser redesenhada na fase 5 (o plano do passo 5 só liga a interface, não o treino).
- Reprodutibilidade: o motor aceita RNG injetável (`Battle(..., rng=...)`), então o runner e o fuzz usam sementes.
- Itens e golpes que dependem de `catalog_moves` (Metronome, Copycat) e `catalog_items` (Fling) precisam ser carregados pelo runner (`catalog.load_moves()`, `catalog.load_items()`).
- Formas de Pokémon (Mega não existe na Gen 9; formas regionais e as de Terapagos/Ogerpon vêm do pokédex como espécies separadas).

## 5. Decisões do dono (assumidas as recomendações)

1. Times gerados pelo catálogo, offline (sem PokéAPI/Firestore).
2. 4 golpes por Pokémon (menos se o learnset tiver menos de 4 golpes que o motor entenda).
3. IV 31 fixos; EV no padrão atual (dois stats com 252 + 6 espalhados, total 510); natureza aleatória; nível 50.
4. Item e tipo Tera sorteados por Pokémon (itens sem repetição no time, sem os presos a uma espécie, exceto o item que a forma exige).
5. Levar 6 e escolher 4: o gerador monta `team(6)`; a escolha dos 4 fica para o `bridge/` (passo 5).
6. Banidos: por padrão saem os Pokémon das tags "Restricted Legendary" e "Mythical" do pokédex; `TeamGenerator(banned_ids=...)` aceita uma lista extra (a lista do Firestore pode ser copiada para um arquivo e passada aqui).
7. IA (fase 5): decidir depois.

### Escolhas do gerador que você pode querer mudar
- **Sem pré-evoluções por padrão** (`include_nfe=False`): o código antigo sorteava qualquer id, inclusive Pokémon que ainda evoluem. Sem Eviolite no motor eles ficam fracos demais. `TeamGenerator(include_nfe=True)` liga de volta.
- **Só golpes e abilities que o motor implementa** (`only_implemented=True`): evita Pokémon com efeito pela metade.
- **Golpes Gen 9** de qualquer origem (nível, TM, ovo, tutor, evento), incluindo os das pré-evoluções.

## 6. Fuzz (passo 4)

`python scripts/fuzz_battles.py [N] [ACTIVE] [SEED]` joga N batalhas (times do gerador, golpes/trocas/Tera aleatórios). Rodei 4.500 batalhas (2.000 singles e 2.500 duplas): 0 exceções; cerca de 0,3% não terminam em 150 turnos (enrolação). O fuzz achou um bug real (`EventCtx` sem `hits` em `after_move`), já corrigido. O `verify.py` roda 30 batalhas de cada formato. A política aleatória não esgota PP nem testa escolhas inteligentes; o passo 3 (`legal_actions`) vai cobrir isso.

## 7. `legal_actions` (passo 3)

`engine/actions.py`:
- `legal_actions(battle, pokemon, include_tera=True, taken_switches=())` devolve `Action`s prontas para `run_turn`: um golpe por (golpe, alvo), com a variante `terastallize=True` quando o lado ainda pode terastalizar (jogo base) ou `mega=True` quando o Pokémon pode fazer a Mega Evolução (Champions; `include_mega`, `mega_taken`), e uma troca por reserva saudável.
- **Golpes**: só com PP (`p.pp`, que só existe depois do primeiro golpe; antes vale o PP base) e que `battle.is_move_disabled` aceita (Choice lock, Assault Vest, Taunt, Disable...). Sem nenhum golpe usável, a única ação de golpe é **Struggle** (`struggle_move`).
- **Alvos** em duplas: `normal`/`any` = adversários vivos e o aliado; `adjacentFoe` = adversários; `adjacentAlly` = aliado; `adjacentAllyOrSelf` = aliado ou o próprio; os demais (`self`, `allAdjacentFoes`, `all`, lados do campo, `randomNormal`...) não pedem escolha (`target=None`).
- **Golpe obrigatório** (Outrage, carga de 2 turnos, Encore, Uproar, Rollout): é a única ação, sem trocar. Pokémon preso (Arena Trap, Shadow Tag...) não troca; Fantasma e Shed Shell escapam.
- `taken_switches`: reservas que o parceiro já escolheu (duplas); `legal_replacements(battle, side)` lista quem pode entrar depois de um desmaio.
- O fuzz (`simulate.random_actions`) agora escolhe só entre ações legais: 800 batalhas (400 singles e 400 duplas), 0 exceções e 0 sem fim (antes ~0,3% não terminava por enrolação).
- Limites: não modela Imprison, Gravity, Heal Block e afins se eles não forem `disable_move`; golpes escolhidos que falharem na execução (sem alvo, por exemplo) só gastam o turno, como no jogo.

## 8. A ponte (`vgc_ai/bridge/`) e o `main.py` novo (passo 5)

- `bridge/policy.py`: `Policy` (interface: `select_team`, `choose_actions`, `choose_replacement`), `RandomPolicy`, `HeuristicPolicy`, `make_policy("random"|"heuristic")`.
  - **`HeuristicPolicy`**: para cada Pokémon pontua as ações legais por **dano esperado** (fórmula do dano com STAB, efetividade, estágios, precisão e Tera; sem rolar dados e **sem efeitos colaterais**: não gasta item, não mexe no RNG nem nos logs), com bônus por nocaute e penalidade por bater no aliado. Status valem pouco (cura quando abaixo de 50%, setup, status no alvo, clima). Troca só se nenhum golpe passa de 4% do HP do alvo; **faz a Mega Evolução assim que pode**, junto do golpe escolhido; Tera quando o melhor golpe é do tipo Tera.
- `bridge/runner.py`: `play_match((política0, política1), seed, format, pool_size=6, bring=4)` gera 6 Pokémon por lado, cada política escolhe 4, e joga até acabar; `run_series(fábrica_a, fábrica_b, n, seed, format)` troca de lado a cada partida e devolve vitórias de A e B, empates e partidas sem fim.
- `main.py`: `python main.py [--battles N] [--format singles|doubles] [--p1 heuristic] [--p2 random] [--seed S]`; `--legacy` roda o fluxo antigo (importa TensorFlow e Firebase só nesse caso; um teste garante que o caminho padrão não os importa).
- Medição de sanidade (sementes fixas, lados alternados): heurística x aleatória = 49 a 11 em singles e 57 a 3 em duplas (60 partidas cada). Heurística x heurística (duplas, 40 partidas) = 24 a 16.
- Limites: a heurística não prevê o adversário, não usa prioridade nem velocidade e ignora clima/itens de dano na estimativa. É só uma linha de base para medir a IA da fase 5.

## 9. Base para a IA (fase 5): ações e observação (`engine/observe.py`)

Independe do algoritmo (DQN, PPO...) e de qual biblioteca for usada; é só Python puro (listas de floats).

**Ações, por Pokémon** (`ACTION_SIZE = 37`): `índice = slot_do_golpe * 8 + alvo * 2 + especial` (0..31; o bit especial é o Tera no jogo base e a Mega no Champions: cada Pokémon só tem um dos dois) ou `32 + posição da reserva` (32..36). Alvo: 0 = adversário do slot 0, 1 = adversário do slot 1, 2 = aliado, 3 = sem escolha/si mesmo. Struggle usa o slot 0. `legal_mask(battle, pokemon, taken_switches)` devolve a máscara 0/1 e um dict índice -> `Action`; `decode_action` converte o índice escolhido em `Action` (KeyError se for ilegal). Em duplas a IA decide **um Pokémon por vez**, passando em `taken_switches` as reservas que o parceiro já escolheu.

**Observação** (`OBS_SIZE = 520` floats, em 0..1; estágios em -1..1), do ponto de vista de um Pokémon (`observe(battle, side_index, pokemon)`):
- campo: clima (one-hot), terreno, Trick Room, condições e hazards dos dois lados (camadas normalizadas), Tera ainda disponível para cada lado, reservas vivas do adversário;
- quatro Pokémon em campo (o que age, o aliado e os dois adversários): presente, HP, tipos, Tera (revelada ou, para o dono, a escolhida), estágios, status e stats atuais;
- os 4 golpes de quem age: usável (PP e trava), tipo, poder, categoria, precisão, prioridade, PP restante, **dano esperado contra cada adversário** (`engine/estimate.py`) e **o que o golpe faz**: `nocaute_foe0/1` (o dano esperado, com precisão, chega a 95% do HP atual do alvo), `cura`, `boost_proprio` (sobe estágios de quem usa), `reduz_alvo` (baixa estágios do alvo, só golpes de status), `status_alvo`, `campo` (clima, terreno, condição de lado, Trick Room) e `tipo_tera` (o tipo do golpe é o Tera type e o Tera ainda está disponível). São propriedades do golpe, não notas da heurística;
- até 5 reservas: viva, HP, tipos e melhor dano esperado contra o adversário do slot 0.
- por Pokémon, `mega_evoluido` e `mega_pedra` (segura a pedra da forma e ainda não evoluiu), e no campo `mega_disponivel.meu/adv` e `tera_disponivel.meu/adv`, que agora seguem o ruleset (Mega só no Champions, Tera só no jogo base);
- **Informação perfeita**: os stats dos adversários aparecem; item e ability não. `feature_names()` lista o nome de cada posição (útil para depurar). Mudar a observação muda `OBS_SIZE` e invalida modelos salvos: `load_dqn_policy` recusa um modelo de outro tamanho com a mensagem "retreine o modelo".

Garantias testadas: ida e volta índice <-> ação sem colisões, tamanho e faixa do vetor em batalhas aleatórias (singles e duplas), e `observe`/`legal_mask` não alteram a batalha (RNG, logs, itens e HP intactos).

Próximo passo da fase 5 (a decidir com o dono): ambiente de treino com recompensa (vitória/derrota, com ou sem HP restante), jogador de self-play e a escolha do algoritmo/biblioteca; a heurística da seção 8 serve de adversário e de medida de progresso.
