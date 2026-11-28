# CLAUDE.md — guia para o Claude neste projeto

Leia este arquivo inteiro antes de mexer em qualquer coisa. Depois leia **só** o doc da parte
em que vai trabalhar (tabela abaixo). Este arquivo descreve o estado de **2026-11-24**; os números
exatos de cobertura mudam, então confira sempre com os comandos da seção "Verificar".

## O projeto em 5 linhas

- **PokemonIAVGC**: simulador de batalhas Pokémon VGC (duplas, Gen 9) + IA por aprendizado por reforço. É um TCC.
- O dono roda no **WSL (Ubuntu)** com GPU funcionando (TensorFlow).
- Existem **dois sistemas convivendo**:
  1. **Motor novo** (`vgc_ai/engine/`): efeitos de abilities, golpes, condições e turno, fiel ao Pokémon Showdown. **Isolado e testado** (nenhuma dependência de TensorFlow/Firebase/pokebase).
  2. **Código antigo** (`vgc_ai/models/`, `battle/`, `data/`, `ai/`, `main.py`): simulação + IA com TensorFlow, Firestore e PokéAPI. **Só roda com `python main.py --legacy`.**
- O `main.py` usa o motor novo por padrão, pela ponte `vgc_ai/bridge/` (políticas aleatória e heurística, runner de partidas). Falta adaptar as redes antigas e aposentar `battle/` (fase 4, passos 5b e 6; ver `docs/partes/09-fase4-ligacao.md`).
- Decisão do dono: **cobrir todas as abilities e golpes primeiro, só depois ligar à batalha**. Prioridade é efeito **totalmente correto**, não rápido.

## Mapa: qual doc ler para cada parte

| Vai mexer em... | Leia |
|---|---|
| Catálogo (`data/catalog/*.json`), `build_catalog.py`, leitura de dados | `docs/partes/01-catalogo.md` |
| Núcleo do motor: `engine/battle.py`, eventos, `modifiers`, `damage`, `typechart`, `pokemon` | `docs/partes/02-nucleo-do-motor.md` |
| Abilities (`engine/abilities/*`) | `docs/partes/03-abilities.md` |
| Golpes: `executor`, `special_moves`, `item_moves`, `copy_moves`, `situational_moves`, `move`, `reflect`, golpes de 2 turnos | `docs/partes/04-golpes.md` |
| Condições de campo, voláteis, turno (`conditions`, `volatiles`, `turn`) | `docs/partes/05-condicoes-e-turno.md` |
| Itens (`engine/items/*`, `item_of`, `use_item`, `eat_item`, `update`) | `docs/partes/08-itens.md` |
| Código antigo, IA, TensorFlow, Firebase, `main.py`, `bridge/` (políticas e runner), ligação com o motor | `docs/partes/06-codigo-antigo-e-ia.md` e o plano em `docs/partes/09-fase4-ligacao.md` |
| Escrever/rodar testes | `docs/partes/07-testes.md` |
| Referência técnica geral do motor | `docs/ENGINE.md` |
| O que falta implementar | `docs/COVERAGE.md` (abilities), `docs/MOVES_COVERAGE.md` (golpes), `docs/ITEMS_COVERAGE.md` (itens) — **gerados, não editar** |

## Verificar (rode sempre, antes e depois de mexer)

```bash
python scripts/verify.py                       # tudo de uma vez (testes, isolamento, catálogo, relatórios, registros)
python -m unittest discover -s tests -t .      # só os testes
python scripts/coverage_report.py              # regenera docs/COVERAGE.md
python scripts/moves_report.py                 # regenera docs/MOVES_COVERAGE.md
python scripts/items_report.py                 # regenera docs/ITEMS_COVERAGE.md
python scripts/fuzz_battles.py 300 2           # 300 batalhas aleatórias em duplas (acha exceções do motor)
```

`verify.py` deve terminar com `OK — nenhuma falha`. Avisos (⚠) são esperados hoje: abilities e golpes
registrados que não aparecem no catálogo atual (provavelmente Mega/Primal/Past etc.; conferir caso a caso), e
`items.json` ausente do catálogo. O catálogo precisa existir (`data/catalog/`); para refazê-lo ou trazer os itens:
`python scripts/build_catalog.py` (precisa de internet).

## Regras de trabalho (invariantes do projeto)

1. **O motor não importa o código antigo.** `vgc_ai/engine/**` nunca importa `vgc_ai.models/battle/data/ai`, nem `tensorflow`, `firebase_admin`, `pokebase`. O `verify.py` checa isso.
2. **Fidelidade ao Pokémon Showdown** é a referência de comportamento (ordem de eventos, aritmética em 4096avos via `modifiers.modify/chain`, ordem do cálculo de dano). Em dúvida, siga o Showdown, não a intuição.
3. **Toda ability, golpe, condição ou volátil novo vem com teste** em `tests/`, e `verify.py` precisa continuar OK.
4. Abilities usam `@ability("Nome")` e itens `@item("Nome")` (`engine/registry.py`); golpes com regra própria usam `@special_move("Nome")` (`engine/special_moves.py`); condições usam `@condition(...)` (`engine/conditions.py`). Ids sempre via `to_id()`.
   **Item do Pokémon: use `battle.has_item(p, "id")` / `battle.item_of(p)`, nunca `p.item == ...`** (Klutz, Embargo e Magic Room).
5. Algo que depende de outra peça (itens, golpes...) **não fica "meio implementado" em silêncio**: marque `pending="..."` na ability para aparecer no relatório de cobertura.
6. **Não edite à mão** `docs/COVERAGE.md`, `docs/MOVES_COVERAGE.md` nem `docs/ITEMS_COVERAGE.md` (gerados pelos scripts).
7. **Nunca** versionar credenciais (`firebase-credentials.json` está no `.gitignore`). Não peça nem imprima credenciais.
8. Não apague `docs/legacy/` (material de consulta). Não reescreva o código antigo sem o dono pedir: a ordem é motor completo → ligar → só então IA.
9. Mudança de organização (mover/renomear arquivos) = atualizar imports, `README.md`, este arquivo e os docs de parte **na mesma entrega**, e rodar `verify.py`.

## Armadilhas conhecidas

- **Nomes repetidos em dois lugares**: `engine/battle.py` x `battle/battle.py`, `engine/move.py` x `models/move.py`, `engine/pokemon.py` (`BattlePokemon`) x `models/pokemon.py` (`Pokemon`). São sistemas diferentes. Confira o caminho do import.
- `engine/reflect.py` usa **import tardio** de `executor.use_move` para evitar import circular. Não mova esse import para o topo.
- Os testes usam `tests/helpers.py` (`mk`, `battle`, `move`, `FixedRng`) para montar cenários determinísticos. Reaproveite em vez de criar novos helpers.
- No fluxo `--legacy`, o `main.py` imprime "ao menos 4 Pokémon" mas checa `< 2` (inconsistência antiga, só texto).
- `run1.log` na raiz é um log antigo de execução, não faz parte do código.
- O catálogo vem do Showdown e contém entradas que não existem na Gen 9 (Past, CAP, Z/Max...). `catalog.is_current()` filtra isso.

## Como começar um chat novo

1. O dono envia o projeto (`PokemonIAVGC.zip`). **Liste** o conteúdo com `unzip -l` antes de extrair; extraia em `/home/claude`.
2. Rode `python scripts/verify.py` e anote o estado (testes, avisos).
3. Pergunte (ou deduza da mensagem) em qual parte vai trabalhar e leia só o doc dela.
4. Faça a mudança, rode `verify.py` de novo, e entregue **apenas os arquivos novos/alterados** com os mesmos caminhos relativos, dizendo o que mudou e o que foi verificado.
5. Se a parte tinha doc, atualize a seção "Estado" do doc de parte quando algo relevante mudar.

## Fluxo de entrega (a cada desenvolvimento)

Combinado com o dono: **a cada desenvolvimento, atualizar os READMEs/docs e subir para o GitHub com um commit.**

1. Fazer a mudança e rodar `python scripts/verify.py` (precisa terminar com `OK`).
2. Atualizar o que mudou: `README.md`, o doc da parte em `docs/partes/` (seção "Estado e pendências"), `docs/ENGINE.md` se mudou evento/primitiva, e este arquivo se mudou regra ou estrutura. Os relatórios `docs/COVERAGE.md` e `docs/MOVES_COVERAGE.md` já são regenerados pelo `verify.py`.
3. Entregar só os arquivos novos/alterados e dar ao dono os comandos de commit. O Claude **não** faz push (sem credenciais do GitHub); quem roda é o dono, no WSL:

```bash
cd ~/PokemonIAVGC
git status
git add -A
git commit -m "tipo(parte): o que mudou"
git push
```

Mensagens de commit em português, curtas, no formato `tipo(parte): descrição`, por exemplo `feat(abilities): implementa Unburden e Pickup`, `fix(golpes): corrige Knock Off`, `docs(partes): atualiza estado de abilities`, `refactor(engine): divide special_moves por tema`. Um desenvolvimento = um commit.

## Roteiro (fases)

1. Núcleo + abilities + catálogo/cobertura — feito.
2. Golpes: dano, executor genérico, condições de lado — feito; faltam golpes com regra própria (`docs/MOVES_COVERAGE.md`).
3. Itens: feita — base, 163 itens, golpes que mexem em item e abilities de item (`docs/partes/08-itens.md`). Restam só itens que dependem de natureza e de outras peças (lista em `docs/ITEMS_COVERAGE.md`). Terastalização feita (sem Stellar); Commander, Opportunist, Illusion e Mirror Herb feitos. Golpes: só 4 pendentes (Fire/Grass/Water Pledge e Dragon Darts). Abilities: faltam as que mudam de forma (Battle Bond, Gulp Missile, Shields Down, Zero to Hero, Tera Shell/Shift), que precisam recalcular stats. Próximo foco: a fase 4 (`docs/partes/09-fase4-ligacao.md`: stats, gerador de times, `legal_actions` e fuzz feitos; `bridge/` com `main.py` feitos; faltam adaptar as redes antigas à interface `Policy` e a limpeza) ou essas pendências.
4. Turno completo — feito e ligado ao `main.py` pela ponte (`bridge/`); falta adaptar as redes antigas e aposentar `battle/`.
5. IA (estado, recompensa, treino) sobre o motor novo — a fazer.
