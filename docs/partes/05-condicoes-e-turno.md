# Parte 5 — Condições, voláteis e turno

## O que é
Tudo que dura mais de um golpe (telas, hazards, status, confusão, Protect, Substitute...) e a ordem em que as ações de um turno acontecem.

## Arquivos
| Arquivo | Papel |
|---|---|
| `engine/conditions.py` | `ConditionBase`, `@condition`, `CONDITIONS`; telas (Reflect, Light Screen, Aurora Veil), Mist, Lucky Chant, hazards (Stealth Rock, Spikes, Toxic Spikes, Sticky Web). `DURATIONS` e `MAX_LAYERS` ficam aqui |
| `engine/volatiles.py` | voláteis do Pokémon: confusão, flinch, Attract, Taunt, Torment, Encore, Disable, Leech Seed, Partially Trapped, Focus Energy, Dragon Cheer, Charge, Yawn, Locked Move, Substitute, Protect e variantes, Endure |
| `engine/turn.py` | `Action`, `run_turn`, `order_actions`, `TurnResult` |

## Como funciona
- Voláteis ficam em `pokemon.volatiles[id]` (dict de estado; `turns` conta regressivamente no `end_of_turn`). Condições de lado em `side.conditions`; de posição em `side.slot_conditions[(slot, id)]` (Wish, Healing Wish, Lunar Dance, Future Sight/Doom Desire).
- `ConditionBase` oferece `can_add`, `start`, `end` e ganchos `on_<evento>` iguais aos das abilities.
- `battle.before_move(p, golpe)` diz se o Pokémon consegue agir (sono, paralisia, confusão, flinch...).
- **Ordem do turno**: trocas → prioridade do golpe (+ Stall/Quick Draw) → velocidade (invertida no Trick Room) → sorteio. Cada ação passa por `run_move`. U-turn/Volt Switch e Roar/Dragon Tail trocam durante o turno. No fim: `end_of_turn`.
- `TurnResult.needs_switch` lista slots que precisam de reserva (`battle.replace_fainted`); `TurnResult.winner` dá o vencedor.
- Baton Pass copia estágios e os voláteis de `turn.BATON_VOLATILES`; Shed Tail passa um substituto via `pokemon.pending_carry`.

## Regras
- Condição nova: duração em `DURATIONS` (e camadas em `MAX_LAYERS` se empilha), classe com `@condition("Nome")`, teste.
- Histórico do turno (`attacked_by`, `hurt_this_turn`, `moved_this_turn`, `turn_moves`, `will_move`) alimenta Counter, Sucker Punch, Avalanche, Analytic: não renomeie sem rodar os testes.

## Verificar
```bash
python -m unittest tests.test_volatiles tests.test_turn tests.test_charge_slots
python scripts/verify.py
```

## Estado e pendências
Turno completo funcionando em testes. Pendências conhecidas: Wonder Room e Uproar (veja `docs/MOVES_COVERAGE.md`). O turno é chamado pelo `vgc_ai/bridge/runner.py` (`main.py` padrão).
