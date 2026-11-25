# Parte 4 — Golpes

## O que é
Como um golpe é executado: um **executor genérico guiado pelos dados do catálogo** + **golpes com regra própria** (`special_moves.py`) para o que os dados não descrevem.

## Arquivos
| Arquivo | Papel |
|---|---|
| `engine/executor.py` | `use_move`, `run_move`, `resolve_targets`, `MoveResult`/`HitResult`, golpes de 2 turnos (`CHARGE_MOVES`, `INVULNERABLE`) |
| `engine/special_moves.py` | `@special_move("Nome")` com ganchos (`on_try`, `on_modify_move`, `base_power`, `damage_callback`, `on_hit`, `on_hit_field`, `skip_generic`, `calls_move`). É o maior arquivo (~1100 linhas) |
| `engine/move.py` | dataclass `Move`, `Move.from_showdown`, `copy()` |
| `engine/move_coverage.py` | classifica os golpes do catálogo (prontos só com dados / com regra própria / pendentes) |
| `engine/reflect.py` | Magic Coat e Magic Bounce (golpes com flag `reflectable`) |
| `engine/item_moves.py` | golpes que dependem de itens (registrados em `special_moves.py` por import no fim do arquivo) |
| `scripts/moves_report.py` | gera `docs/MOVES_COVERAGE.md` |

## Fluxo de `use_move` (ordem)
`prepare_move` → `try_move` (Damp...) → falha por clima primal → resolução de alvos (com redirecionamento) → PP (Pressure) → `prepare_hit` (Protean) → para cada alvo: `try_hit` (absorções), imunidade, precisão, dano, `damaging_hit`, drenar, secundários → efeitos próprios (`self`, recuo, autodestruição, crash). Retorna `MoveResult`.

## Regras
- Primeiro tente resolver com **dados**; só crie `@special_move` se o catálogo não descrever o golpe.
- Golpe com regra própria **precisa de teste** (`tests/test_special_moves.py`, `tests/test_charge_slots.py` para 2 turnos/posições).
- Metronome e Copycat precisam de `battle.catalog_moves = catalog.load_moves()`.
- Nomes de campos do `Move` seguem o Showdown (`base_power`, `flags`, `secondaries`...). Campo novo do catálogo que o motor não entende aparece como pendência no relatório.
- Import tardio em `reflect.py` (evita ciclo com o executor): não mover.

## Verificar
```bash
python -m unittest tests.test_moves tests.test_special_moves tests.test_charge_slots
python scripts/moves_report.py
python scripts/verify.py       # item 5 lista golpes especiais fora do catálogo
```

## Estado e pendências
Em 2026-11-24: 685 golpes; 524 prontos só com dados; 141 com regra própria; **20 pendentes** (lista em `docs/MOVES_COVERAGE.md`): Judgment, Mimic, Population Bomb, Reflect Type, Retaliate, Sketch, Spite, Struggle, Tera Starstorm, Tidy Up, Topsy-Turvy, Transform; Fire/Grass/Water Pledge e Tera Blast (`basePowerCallback`); Order Up; Dragon Darts; Uproar; Wonder Room.
Golpes de item feitos em `engine/item_moves.py`: Knock Off, Trick, Switcheroo, Thief, Covet, Bug Bite, Pluck, Incinerate, Recycle, Poltergeist, Stuff Cheeks, Teatime, Belch, Fling (o poder e o efeito vêm de `battle.catalog_items`, carregado com `catalog.load_items()`; sem esse dado o Fling falha).
Limites conhecidos: Knock Off aplica o +50% como multiplicador direto do poder base (o Showdown encadeia com os outros modificadores de poder); Stuff Cheeks e Belch só falham ao serem usados (ainda não escondem o golpe na lista de escolha do jogador); o Fling com o efeito da berry/ervas cobre Mental Herb e White Herb, mais status/flinch dos dados.
Em aberto: 21 golpes registrados que não aparecem no catálogo atual (Aromatherapy, Burn Up, Core Enforcer, Frustration, Gear Up, Geomancy, Ice Ball, Magnitude...). Decidir com o dono se ficam ou saem.
