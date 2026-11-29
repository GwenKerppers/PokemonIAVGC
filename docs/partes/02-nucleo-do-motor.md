# Parte 2 — Núcleo do motor

## O que é
O estado da batalha, o despacho de eventos e as primitivas (`boost`, `heal`, `damage`, `set_status`...). Todo efeito (ability, condição, volátil) é um conjunto de ganchos `on_<evento>` que o núcleo chama via `battle.run_event(...)`.

## Arquivos
| Arquivo | Papel |
|---|---|
| `engine/battle.py` | `Battle`, `Side`, `EventCtx`, `EVENT_MODES`, `run_event`, todas as primitivas |
| `engine/pokemon.py` | `BattlePokemon` (stats finais, `boosts`, `status`, `volatiles`, `ability_state`, histórico do turno) |
| `engine/modifiers.py` | `modify` e `chain`: aritmética em 4096avos, igual aos jogos |
| `engine/damage.py` | `calc_damage` (ordem do Showdown) |
| `engine/typechart.py` | tabela de tipos Gen 9 **estática** (não usa Firestore) |
| `engine/teams.py` | `TeamGenerator`: times aleatórios legais da Gen 9 a partir do catálogo (ver `docs/partes/09-fase4-ligacao.md`) |
| `engine/estimate.py` | `expected_damage_fraction`: dano esperado sem efeitos colaterais (heurística e features da IA) |
| `engine/observe.py` | codificação para IA: espaço de ações discreto com máscara (`legal_mask`, `encode_action`, `decode_action`) e vetor de observação (`observe`, `OBS_SIZE`) |
| `engine/actions.py` | `legal_actions`, `usable_moves`, `move_targets`, `struggle_move`, `legal_replacements`: o que cada Pokémon pode fazer no turno (ver `docs/partes/09-fase4-ligacao.md`) |
| `engine/simulate.py` | `play_random_battle(seed, active_count)`: batalha completa com política aleatória (fuzz) |
| `engine/stats.py` | fórmula dos stats (HP, demais stats, naturezas, validação de IV/EV), `compute_stats(base, ivs, evs, natureza, nível)` |
| `engine/registry.py` | `to_id`, `AbilityBase`, `@ability`, `ABILITIES` |
| `engine/move.py` | dataclass `Move` (formato Showdown), `Move.from_showdown` |

## Como funciona
- `EVENT_MODES` classifica cada evento: **chain** (handlers chamam `ctx.chain_modify(n, d)`), **relay** (retornam novo valor, ou `False` para bloquear) ou **void** (só executam).
- O prefixo do método define quem recebe: `on_X`, `on_attacker_X`, `on_defender_X`, `on_attacker_ally_X`, `on_defender_ally_X`, `on_foe_X`, `on_ally_X`, `on_any_X` (tabela completa em `docs/ENGINE.md`).
- `run_event` percorre quatro fases: abilities, **itens**, condições do Pokémon (voláteis/status) e campo/lado. `CONDITIONS_FIRST = {"try_hit"}` faz Protect e guardas valerem **antes** das absorções de ability.
- `battle.weather()` devolve o clima **efetivo**: Cloud Nine/Air Lock (`suppresses_weather`) o anulam; `battle.field_weather` é o clima bruto.
- `BattlePokemon` aceita `ivs`, `evs` e `nature` (opcionais) além dos `stats` finais; `recalc_stats(novos_base_stats, hp=False)` recalcula os stats de batalha com os mesmos IV/EV/natureza/nível (base das abilities que mudam de forma). O HP só muda com `hp=True`.
- **Terastalização** (`Battle.can_terastallize`, `terastallize`, `set_types`): o Pokémon precisa de `tera_type` (vem do montador de times); cada lado terastaliza **uma vez por batalha**. Ao terastalizar, `p.types = [tera]` (defesa) e `p.base_types` continuam dando STAB (`get_stab`: 1,5x; 2x se o tipo Tera é também original; Adaptability 2,25x nesse caso). Golpes do tipo Tera com poder < 60 (sem prioridade, sem multi-hit, sem callback de poder) valem 60. O estado persiste ao trocar (`p.terastallized`). Tipos não mudam mais sob Tera: use `battle.set_types(p, tipos)`, que falha nesse caso (Soak, Reflect Type, Protean e Color Change já respeitam). Transform também falha para quem terastalizou. No turno, `Action(..., terastallize=True)` terastaliza antes do primeiro golpe (depois das trocas, por Speed). Evento `terastallize` (void) para abilities. **Stellar não é suportada** (`can_terastallize` recusa).
- `Battle.transform_into(p, alvo)` copia espécie, stats (menos HP), tipos, ability, estágios e golpes (5 PP); `Battle.revert_forms(p)` desfaz Transform, Mimic e mudanças de tipo ao sair de campo. `Side.fainted_last_turn` (Retaliate) é atualizado em `begin_turn`.
- RNG é injetável (`Battle(..., rng=...)`), o que permite testes determinísticos (`FixedRng`).

## Regras
- Novo evento: registre em `EVENT_MODES` **e** documente em `docs/ENGINE.md`.
- Nunca multiplique modificadores por float direto; use `modify`/`chain`.
- Mudar a ordem das fases ou de `CONDITIONS_FIRST` afeta o jogo inteiro: rode **todos** os testes.
- O núcleo não pode importar `models/`, `battle/`, `data/`, `ai/` (checado por `verify.py`).

## Verificar
```bash
python -m unittest tests.test_core tests.test_moves
python scripts/verify.py
```
`test_core` cobre tipos e aritmética; `test_moves` cobre dano e alvos.

## Estado e pendências
Núcleo e dano completos. O que depende de **itens** (Choice, Life Orb, bagas...) ainda não existe; veja as pendências `(itens)` em `docs/COVERAGE.md`.
