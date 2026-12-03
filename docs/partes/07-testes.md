# Parte 7 — Testes

## O que é
Testes automatizados (`unittest`, sem dependências extras) do motor novo. Rodam sem internet, sem GPU e sem Firebase, em menos de 1 segundo.

## Arquivos
| Arquivo | Cobre |
|---|---|
| `tests/helpers.py` | `FixedRng`, `mk` (cria `BattlePokemon`), `battle`, `move` |
| `test_core.py` | tabela de tipos e aritmética de modificadores |
| `test_catalog.py` | leitura do catálogo, `is_current`, cobertura de abilities |
| `test_abilities.py`, `test_abilities2.py` | abilities (dois arquivos, em duas levas de implementação) |
| `test_items.py` | 1º lote de itens: acesso (Klutz/Embargo/Magic Room), Choice lock, poder, recuperação, berries, defesa, campo, Booster Energy, cobertura |
| `test_teams.py` | gerador de times: filtros do pool, learnset com pré-evoluções, itens e EVs, determinismo, legalidade em 60 times do catálogo real |
| `test_rl.py` | rede numpy (checagem numérica do gradiente), Adam, buffer, DQN (Double DQN, margem, máscara, salvar/carregar, bandit de brinquedo), ambiente (recompensa, trocas forçadas, duplas), demonstrações, `DQNPolicy` e o script de treino |
| `test_observe.py` | codificação de ações (índices, máscara, ida e volta), conteúdo do vetor de observação, ausência de efeitos colaterais e propriedade em batalhas aleatórias |
| `test_bridge.py` | políticas (aleatória e heurística), dano esperado sem efeitos colaterais, runner/partidas/séries e o `main.py` novo |
| `test_actions.py` | `legal_actions`: PP, Struggle, trava Choice/Taunt/Vest, golpe obrigatório, trocas, preso, alvos em duplas |
| `test_simulate.py` | batalhas aleatórias completas (singles e duplas) sem exceção e determinísticas |
| `test_stats.py` | fórmula de stats (valores conhecidos do Showdown), tabela de naturezas, validação de IV/EV, `recalc_stats` |
| `test_commander_illusion.py` | Commander + Order Up, Opportunist, Mirror Herb, Illusion, Comatose |
| `test_mega.py` | Mega Evolution: dados da forma (catálogo do Champions), regras por ruleset, efeitos (stats, tipos, habilidade, HP), uma por lado, pedra irremovível, Klutz/Embargo, ordem no turno (Gen 9), ações, observação, políticas e batalhas aleatórias |
| `test_champions_catalog.py` | catálogo do Champions: seletor de ruleset, `meta.json`, regulações M-B/M-C/M-D (contra o Victory Road), Megas e pedras, PP, itens banidos |
| `test_champions_teams.py` | Stat Points, PP do Champions, gerador de times do Champions (legalidade, Mega Stone, regulações antigas), fábrica por ruleset, partidas e ambiente de treino, opções `--ruleset`/`--regulation` |
| `test_tera.py` | Terastalização: estado, STAB, defesa, piso de 60, ordem do turno, tipos que não mudam, Tera Blast/Starstorm, Teraform Zero, Embody Aspect |
| `test_copy_moves.py` | Mimic, Sketch, Transform, Imposter, Reflect Type, Struggle, Retaliate, Spite, Topsy-Turvy, Tidy Up, Population Bomb, Uproar, Judgment |
| `test_item_abilities.py` | abilities que reagem a itens (Unburden, Pickup, Pickpocket, Magician, Symbiosis, Harvest, Cud Chew, Ripen, Cheek Pouch) |
| `test_item_moves.py` | golpes que dependem de itens (Knock Off, Trick, Thief, Bug Bite, Fling, Recycle, Belch...) e itens de espécie |
| `test_items_triggers.py` | 2º lote: status, gatilhos de golpe/estágio/campo, Eject Button/Pack e Red Card, itens de poder, berries especiais, Power Herb |
| `test_moves.py` | dano, alvos, executor genérico |
| `test_special_moves.py` | golpes com regra própria |
| `test_volatiles.py` | voláteis, status, "pode agir?" |
| `test_charge_slots.py` | golpes de 2 turnos, condições de posição, golpes que chamam golpes |
| `test_turn.py` | ordem do turno, trocas, fim de turno |

## Como escrever um teste
```python
from tests.helpers import mk, battle, move, FixedRng
from vgc_ai.engine.executor import use_move

def test_volt_absorb(self):
    atacante = mk("A", ("Electric",))
    alvo = mk("B", ("Normal",), ability="Volt Absorb")
    b = battle(atacante, alvo, FixedRng(0))
    alvo.hp = 50
    use_move(b, atacante, move("Thunderbolt", "Electric", "Special", 90), chosen_target=alvo)
    self.assertGreater(alvo.hp, 50)
```
- `FixedRng(0)`: todo sorteio "dá certo" (inclusive crítico e efeitos secundários; para evitar crítico use `FixedRng(99, roll=0)`). `FixedRng(roll=15)` fixa a rolagem de dano. Valor grande faz sorteios falharem.
- Monte o cenário **mínimo** e verifique um efeito por teste.
- Teste de ability/golpe vai no arquivo do tema; não crie `test_xxx3.py` sem necessidade.

## Verificar
```bash
python -m unittest discover -s tests -t .      # tudo
python -m unittest tests.test_turn -v          # um arquivo
python scripts/verify.py
```
Em 2026-11-28: 682 testes, todos passando (abilities 116, rl 33, bridge 28, observe 18, actions 24, teams 16, stats 15, simulate 3, commander_illusion 16, tera 26, copy_moves 26, item_abilities 25, items 57, moves 49, items_triggers 42, volatiles 41, item_moves 36, turn 40, charge_slots 30, special_moves 19, core 15, catalog 8).
Nos testes de dano use atacante de tipo diferente do golpe (ex.: `types=("Water",)` com golpe Normal) para não somar STAB; `mk()` usa Normal por padrão.

## Estado e pendências
Não há testes do código antigo (parte 6). O `main.py` novo é coberto em `test_bridge.py`. Se alguém quiser medir cobertura de linhas, usar `coverage run -m unittest discover -s tests -t .` (precisa instalar `coverage`).
