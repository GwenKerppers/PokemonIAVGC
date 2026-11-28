# Parte 6 — Código antigo, IA e ligação com o motor

## O que é
O sistema original: simulação de batalha + agentes de aprendizado por reforço (TensorFlow), com dados no Firestore e PokéAPI. Só roda com `python main.py --legacy`. O `main.py` padrão usa o motor novo pela ponte `vgc_ai/bridge/` (ver `docs/partes/09-fase4-ligacao.md`).

## Arquivos
| Pasta/arquivo | Papel |
|---|---|
| `main.py` | padrão: `run_series` da ponte (motor novo). Com `--legacy`: monta 2 treinadores, sorteia times, roda `start_battle(num_battles=80)`, treina o modelo de cada Pokémon em threads e faz uma batalha final |
| `vgc_ai/models/pokemon.py` | classe `Pokemon`: stats, status **e o agente RL** (`build_model`, `train_model`, `get_qs`, `remember`, `select_move`...). Mistura dados, regra e IA |
| `vgc_ai/models/move.py`, `ability.py` | golpes e abilities do código antigo (usam PokéAPI/pokebase) |
| `vgc_ai/battle/` | `battle.py` (laço), `rules.py`, `trainer.py`, `weather.py`, `terrain.py` |
| `vgc_ai/data/` | `firebase_client.py` (init único), `repository.py` (bans, tipos, naturezas, multiplicadores), `pokeapi.py`, `team_builder.py` |
| `vgc_ai/ai/persistence.py` | salvar/carregar objetos com pickle |
| `vgc_ai/config.py` | caminhos, `FIREBASE_CREDENTIALS`, `MODELS_DIR`, `MAX_POKEMON_ID`, `DEFAULT_LEVEL`, `TEAM_SIZE` |
| `scripts/seed_pokemon_types.py`, `check_gpu.py` | popular tipos no Firestore; conferir GPU no TensorFlow |
| `docs/legacy/codigos_antigo.txt` | versão antiga em um só arquivo, só consulta |

## Regras
- **Não reescrever esta parte antes do motor estar completo e ligado** (decisão do dono). Mudanças aqui devem ser pequenas, organizacionais e verificáveis.
- Credenciais: `firebase-credentials.json` na raiz ou variável `FIREBASE_CREDENTIALS`. Nunca versionar, nunca imprimir.
- O código antigo precisa de internet/Firebase para rodar; **não há testes dele**. Para mexer com segurança, rode ao menos `python -c "import vgc_ai.models.pokemon"` num ambiente com as dependências e descreva o que não deu para verificar.
- Nomes repetidos com o motor (`Battle`, `Move`, `Pokemon`): confira sempre o caminho do import.

## Plano de ligação (fase 4 → 5)
1. Terminar abilities e golpes (partes 3 e 4) e itens (fase 3).
2. Criar um adaptador que monte `BattlePokemon` a partir do time sorteado (`team_builder` + catálogo) e chame `run_turn`.
3. Trocar o laço de `battle/battle.py` pelo motor; só então reescrever a IA (estado, ações, recompensa) sobre `Action`/`TurnResult`.
4. Aposentar `models/move.py`, `models/ability.py`, `battle/weather.py`, `battle/terrain.py` quando nada mais depender deles.

## Verificar
```bash
python scripts/check_gpu.py                          # GPU visível pelo TensorFlow (WSL)
python -c "import vgc_ai.models.pokemon"             # importa sem erro (precisa das dependências)
python scripts/verify.py                             # garante que o motor continua isolado
```
`verify.py` não executa nada desta parte; ele só protege o motor contra dependências daqui.

## Estado e pendências
Funciona como antes; sem testes automatizados. Inconsistência conhecida: `main.py` diz "ao menos 4 Pokémon" mas valida `< 2`.
