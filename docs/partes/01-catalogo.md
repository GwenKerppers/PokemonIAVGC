# Parte 1 — Catálogo e dados

## O que é
Os dados de golpes, espécies, learnsets e abilities da Gen 9, vindos do Pokémon Showdown e guardados localmente em `data/catalog/*.json`. O motor lê **só esses arquivos**; não depende de Firestore nem de PokéAPI.

## Arquivos
| Arquivo | Papel |
|---|---|
| `data/catalog/moves.json`, `pokedex.json`, `learnsets.json`, `abilities.json` | dados brutos (formato Showdown). Não editar à mão |
| `scripts/build_catalog.py` | baixa de `play.pokemonshowdown.com/data` (precisa de internet; `moves`, `pokedex`, `learnsets` obrigatórios; `abilities`/`items` opcionais). Se `abilities` não existir no servidor, monta a partir do pokédex |
| `vgc_ai/engine/catalog.py` | `load_json`, `load_moves()` (devolve `Move`), `load_abilities()`, `is_current()`, `abilities_from_pokedex()` |
| `vgc_ai/engine/coverage.py`, `move_coverage.py` | relatórios de cobertura (ver partes 3 e 4) |

## Regras
- `is_current(entry)` descarta o que não existe na Gen 9: `isNonstandard` em `{CAP, Past, Unobtainable, LGPE, Gigantamax, Future, Custom}`, e golpes Z/Max. **Toda leitura para o jogo deve passar por `current_entries`/`only_current=True`.**
- Dados do catálogo são fonte da verdade para números (poder, precisão, PP, flags). Só o que o catálogo não descreve vira código (`special_moves.py`, abilities).
- `items.json` **não existe** no servidor do Showdown (HTTPError). `build_catalog.py` tenta então `items.js`, que é um objeto JS com chaves sem aspas; `catalog.parse_showdown_js` converte para JSON respeitando strings. Se mesmo assim falhar, o aviso mostra o trecho do erro e o relatório de itens segue sem catálogo. Mesma regra para `abilities`.
- Se o catálogo estiver ausente, `FileNotFoundError` manda rodar `python scripts/build_catalog.py`.

## Verificar
```bash
python scripts/verify.py          # item 3 confirma que todos os golpes/abilities carregam
python -m unittest tests.test_catalog
```
Esperado hoje: 685 golpes, 310 abilities e 1518 entradas no pokédex (abilities e itens lidos de `.js`); 228 itens atuais sem Poké Bolas.

## Rulesets
`catalog.py` lê o catálogo do **ruleset ativo**: `gen9` (padrão, `data/catalog/*.json`, o que este doc descreve) ou `champions`
(`data/catalog/champions/`, gerado do Pokémon Showdown; ver `docs/partes/11-champions.md`). Troque com `catalog.set_ruleset(...)`,
`with catalog.using_ruleset(...)` ou `VGC_RULESET`. Todos os módulos leem o catálogo por `catalog.load_*`, então a troca vale para o motor inteiro.

## Estado e pendências
- Catálogo completo para golpes, espécies, learnsets e abilities.
- Falta: itens (`items.json`) quando a fase 3 começar.
- Catálogo do Pokémon Champions: feito, com as regulações M-B, M-C e M-D (parte 11).
- Não confundir com `vgc_ai/data/` (Firebase/PokéAPI), que é do **código antigo** (parte 6).
