# Motor de efeitos (`vgc_ai/engine/`)

Todo efeito de ability (e, nas próximas fases, de golpe, item e condição) é um
conjunto de **ganchos** `on_<evento>`. O motor chama `battle.run_event(...)`,
que percorre os Pokémon em campo e executa os ganchos aplicáveis.

## Como adicionar uma ability

```python
@ability("Volt Absorb", breakable=True)
class VoltAbsorb(AbilityBase):
    def on_defender_try_hit(self, ctx):
        if ctx.move.type == "Electric":
            ctx.battle.heal(ctx.defender, ctx.defender.max_hp // 4, effect=self.id)
            return False          # False = o golpe não afeta o alvo
```

Depois rode `python -m unittest discover -s tests -t .` e `python scripts/coverage_report.py`.

## Quem recebe o evento (prefixo do método)

| Método | Roda quando o portador é... |
|---|---|
| `on_X` | o `subject` do evento (ex.: quem entrou em campo) |
| `on_attacker_X` / `on_defender_X` | quem ataca / quem é atingido |
| `on_attacker_ally_X` / `on_defender_ally_X` | aliado de quem ataca / de quem é atingido |
| `on_foe_X` / `on_ally_X` | oponente / aliado do `subject` |
| `on_any_X` | qualquer um em campo |

`ctx.holder` é sempre o portador da ability que está rodando.

## Eventos existentes

- **chain** (chame `ctx.chain_modify(n, d)`; aritmética em 4096avos igual aos jogos):
  `base_power`, `modify_damage`, `accuracy`, `modify_atk/def/spa/spd/spe`
- **relay** (retorne um novo valor, ou `False` para bloquear; dicts podem ser alterados no lugar):
  `try_hit`, `set_status`, `try_add_volatile`, `change_boost`, `try_boost`, `modify_boost`,
  `damage`, `immunity`, `modify_move`, `modify_type`, `modify_priority`, `modify_weather_duration`,
  `try_heal`, `modify_stab`, `critical_hit`, `modify_crit_ratio`, `trap_pokemon`, `drag_out`,
  `modify_weight`, `modify_secondaries`, `try_eat_item`, `try_take_item`, `modify_terrain_duration`, `modify_side_duration`,
  `fractional_priority`
- **void**: `switch_in`, `switch_out`, `prepare_hit`, `end`, `faint`, `faint_by`, `field_change`, `residual`,
  `weather`, `damaging_hit`, `after_boost`, `after_set_status`, `after_move`, `update`, `terastallize`, `mega_evolve`, `miss`, `lose_item`, `eat_item`, `use_item`

## Flags de classe (lidas pelo motor)

`breakable` (Mold Breaker ignora), `suppressible` (Neutralizing Gas anula),
`ignores_target_abilities`, `suppresses_weather`, `ignores_par_speed_drop`,
`ignores_burn_penalty`, e `pending` (texto: o que ainda depende de outra peça).
Tudo que tem `pending` aparece no relatório de cobertura, para nada ficar
"meio implementado" sem aviso.

## Primitivas do `Battle`

`boost`, `heal`, `damage`, `set_status`, `add_volatile`, `set_weather`, `set_terrain`,
`get_stat`, `get_accuracy`, `get_priority`, `is_grounded`, `type_effectiveness`,
`check_move_immunity`, `prepare_move`, `switch_out`, `end_of_turn`, `can_switch`, `can_drag_out`,
`get_weight`, `get_crit_ratio`, `can_crit`, `get_stab`, `add_side_condition`, `faint`.

Itens: `item_of`, `has_item`, `ignoring_item`, `use_item`, `eat_item`, `take_item`, `set_item`, `update`,
`update_all`, `request_switch`, `can_take_item`, `steal_item`, `item_removable`, `consume_item`, `eat_stolen_berry`, `transform_into`, `revert_forms`, `apparent_name`, `can_terastallize`, `terastallize`, `can_mega_evolve`, `mega_evolve`, `set_types` (Tera e Mega: `docs/partes/02-nucleo-do-motor.md`; detalhes em `docs/partes/08-itens.md`).

## Executar um golpe

```python
from vgc_ai.engine.executor import use_move
result = use_move(battle, atacante, golpe, chosen_target=alvo)
```

`use_move` faz, nesta ordem: `prepare_move` (abilities mudam tipo/efeitos) -> `try_move`
(Damp...) -> falha por clima primal -> resolução de alvos (com redirecionamento) -> PP
(com Pressure) -> `prepare_hit` (Protean) -> para cada alvo: `try_hit` (absorções), imunidade,
precisão, dano (`damage.calc_damage`), `damaging_hit`, drenar, secundários -> efeitos próprios
do golpe (`self`, recuo, autodestruição, crash). Retorna um `MoveResult` com o que aconteceu.

O dano segue a ordem dos jogos: base, +2, spread, clima, crítico, rolagem 85-100%, STAB,
tipo, queimadura, `modify_damage` (abilities, telas...).

## Condições de campo (`conditions.py`)

Telas (Reflect, Light Screen, Aurora Veil), Mist, Lucky Chant e hazards (Stealth Rock, Spikes,
Toxic Spikes, Sticky Web) são objetos com ganchos `on_<evento>`, igual às abilities.
Duração e camadas ficam em `DURATIONS` e `MAX_LAYERS`; `end_of_turn` desconta os turnos.

## Status, voláteis e "pode agir?"

Status (`par`, `slp`, `frz`) e voláteis (confusão, flinch, Attract, Taunt, Torment, Encore, Disable,
Leech Seed, Partially Trapped, Focus Energy, Dragon Cheer, Charge, Yawn, Locked Move, Substitute,
Protect e variantes, Endure) são condições em `conditions.py`/`volatiles.py`, com os mesmos ganchos.
Estado fica em `pokemon.volatiles[id]` (`turns` conta regressivamente no `end_of_turn`).
`battle.before_move(p, golpe)` diz se o Pokémon consegue agir; `run_move` faz isso e usa o golpe.
Protect e guardas de lado valem antes das absorções das abilities (evento `try_hit`).

## Golpes com regra própria (`special_moves.py`)

`@special_move("Nome")` numa classe com ganchos opcionais: `on_try`, `on_modify_move`, `base_power`,
`damage_callback`, `on_hit`, `on_hit_field`, `skip_generic`. `python scripts/moves_report.py` mostra
o que ainda falta (campos, condições ou regras que não existem).

## O turno (`turn.py`)

```python
from vgc_ai.engine.turn import Action, run_turn
result = run_turn(battle, [Action("move", p1, move=golpe, target=alvo),
                           Action("switch", p2, switch_to=reserva)])
```

Ordem: trocas, depois prioridade do golpe (+ ajuste fino de Stall/Quick Draw), velocidade
(invertida no Trick Room) e sorteio. Cada ação passa por `run_move` (sono, paralisia, confusão...).
U-turn/Volt Switch e Roar/Dragon Tail trocam durante o turno. No fim: `end_of_turn`.
`TurnResult.needs_switch` lista os slots que precisam de reserva (`battle.replace_fainted`)
e `TurnResult.winner` dá o vencedor. O histórico (`attacked_by`, `hurt_this_turn`,
`moved_this_turn`, `turn_moves`, `will_move`) alimenta Counter, Sucker Punch, Avalanche, Analytic...

## Dois turnos, posições e golpes que chamam golpes

- **Dois turnos** (`executor.CHARGE_MOVES`): no 1º turno o golpe só carrega (volátil `twoturnmove`,
  mais um volátil de semi-invulnerabilidade em Fly/Dig/Dive/Bounce/Phantom Force/Shadow Force); no 2º
  ataca sem gastar PP. Se o Pokémon não conseguir agir, a carga é cancelada. Solar Beam/Solar Blade
  pulam a carga no sol e Electro Shot na chuva; Skull Bash, Meteor Beam e Electro Shot dão o bônus.
- **Condições de posição** (`side.slot_conditions[(slot, id)]`): Wish, Healing Wish, Lunar Dance e
  Future Sight/Doom Desire. Têm `turns` e um `on_end`; Healing Wish e Lunar Dance valem ao entrar.
- **Golpes que chamam golpes** (hook `calls_move`): Metronome, Copycat, Sleep Talk. Metronome e Copycat
  precisam de `battle.catalog_moves = catalog.load_moves()`.
- **Trocas com carga**: Baton Pass copia estágios e os voláteis de `turn.BATON_VOLATILES`; Shed Tail
  passa um substituto (`pokemon.pending_carry`).
- Magic Coat e Magic Bounce refletem golpes com a flag `reflectable` (`reflect.py`).

## Fases

1. Núcleo + abilities + catálogo/cobertura. **Feito.**
2. Golpes: cálculo de dano, executor genérico guiado pelos dados e condições de lado. **Feito.**
   Falta: registro de golpes com regra própria (veja `docs/MOVES_COVERAGE.md`).
3. **(feita, com poucos itens pendentes)** Itens: base, 163 itens, golpes que mexem em item e abilities de item
   (`docs/partes/08-itens.md`). Restam só itens que dependem de natureza e de outras peças.
4. **(feita)** Turno completo e ligado ao `main.py` pela ponte `vgc_ai/bridge/`; falta aposentar o `battle/` antigo (`docs/partes/09-fase4-ligacao.md`).
5. IA (estado, recompensa e treino): ambiente e DQN feitos em `vgc_ai/rl/` (`docs/partes/10-ia-dqn.md`).
