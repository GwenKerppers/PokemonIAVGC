# Parte 10 — IA: ambiente de treino e agente DQN (`vgc_ai/rl/`)

Primeira IA sobre o motor novo (fase 5). **Só numpy** (rede, retropropagação e Adam escritos à mão): roda em qualquer máquina, sem GPU e sem TensorFlow, e os testes incluem uma checagem numérica do gradiente. O agente fica atrás de uma interface pequena (`DQNAgent.act/learn/save/load`), então trocar o miolo por TensorFlow ou PyTorch depois é uma mudança localizada.

## Arquivos
| Arquivo | Papel |
|---|---|
| `rl/env.py` | `BattleEnv`: o agente joga o lado 0 contra uma política do lado 1; `reset/step` devolvem `(obs, mask, ...)` |
| `rl/nn.py` | `MLP` (ReLU, backprop manual) e `Adam` (com corte de gradiente) |
| `rl/replay.py` | `ReplayBuffer` circular (obs, máscara, ação, recompensa, próxima obs/máscara, fim) |
| `rl/dqn.py` | `DQNAgent`: Double DQN com máscara de ações, Huber, rede alvo, ε-gulosa, demonstrações com perda de margem (DQfD simplificado), `save/load` (`.npz`) |
| `rl/train.py` | `train`, `collect_demos` (a heurística joga no lugar do agente), `evaluate` (partidas completas), `make_env` |
| `bridge/dqn_policy.py` | `DQNPolicy`: usa o agente como `Policy` (`main.py --p1 dqn:caminho.npz`) |
| `scripts/train_dqn.py` | linha de comando de treino e avaliação |

## O ambiente
- Uma **decisão** é a escolha de um Pokémon (em duplas, dois por turno, em ordem) ou uma **troca forçada** depois de um desmaio (máscara só com trocas; `obs[ativo.presente] == 0`). Espaço de ações e observação: `docs/partes/09-fase4-ligacao.md` seção 9.
- **Recompensa**: +1 vitória, -1 derrota, 0 empate/turnos esgotados; `ko_bonus` (padrão 0,1) por adversário nocauteado e menos `ko_bonus` por Pokémon seu nocauteado; `hp_weight` (padrão 0) opcional: diferença de HP total dos times a cada turno.
- Depois de cada turno ou troca o ambiente **liquida** o estado: nocautes, vitória, trocas do adversário e novas vagas do agente. Um Pokémon que entra e cai na hora por hazards (e o jogo que acaba assim) é tratado.
- Adversário: nome de política (`random`, `heuristic`, `dqn:modelo.npz`), uma instância de `Policy` ou uma função `rng -> Policy` (o script sorteia entre vários).
- Limites: o U-turn/Volt Switch do agente é escolhido pela heurística; a segunda decisão do turno em duplas não vê a escolha da primeira.

## Treinar
```bash
# do zero (aprende devagar: ver medições)
python scripts/train_dqn.py --episodes 3000 --format singles --opponent random

# com arranque pela heurística (recomendado): demonstrações + margem, depois reforço
python scripts/train_dqn.py --demo-episodes 1200 --pretrain-steps 6000 --episodes 1500 \
    --eps-start 0.1 --eps-decay 8000 --hp-weight 0.5 --format singles --opponent random,heuristic \
    --out models_saved/dqn.npz

# jogar o modelo salvo
python main.py --p1 dqn:models_saved/dqn.npz --p2 heuristic --format singles --battles 50
```
`models_saved/` está no `.gitignore`. Opções úteis: `--format doubles`, `--hidden 256,128`, `--lr`, `--gamma`, `--train-every`, `--ko-bonus`, `--eval-n` (partidas de avaliação por adversário; 0 pula).

## Medições (singles, 4 Pokémon por lado, lados alternados; o ruído é de ±6 pontos com 60 partidas)
| Agente | contra aleatória | contra heurística |
|---|---|---|
| referência: heurística | 49/60 (82%) | espelho: ~50% |
| DQN do zero, 1.500 episódios contra aleatória | 50% | ~10% |
| arranque só com 300 episódios de demonstração (3.000 passos) | 29/40 (73%) | 11/40 (28%) |
| arranque com 1.200 episódios (buffer de 20.000 transições) + 6.000 passos | 47/60 (78%) | 22/60 (37%) |
| o mesmo + 1.500 episódios de reforço (ε 0,05) | 44/60 (73%) | 19/60 (32%) |

Leitura honesta: o DQN **do zero** ainda não aprende em 1.500 episódios (o jogo tem recompensa esparsa e muito ruído); o **arranque pela heurística** leva o agente a ~75% contra a aleatória e ~35% contra a heurística; o refinamento por reforço de 1.500 episódios **não melhorou de forma mensurável**. Para passar da heurística vão ser necessários muito mais episódios (dezenas de milhares), mais demonstrações, ajuste de hiperparâmetros e, provavelmente, self-play. Tudo isso roda na CPU (cerca de 0,1 s por episódio de singles); se ficar lento, o próximo passo é trocar o backend por TensorFlow na GPU.

## Verificar
```bash
python -m unittest tests.test_rl          # rede (gradiente numérico), buffer, DQN, ambiente, demonstrações, política e script
python scripts/verify.py                  # engine e rl não podem importar TensorFlow/Firebase/código antigo
```

## Estado e pendências
- Feito: ambiente, DQN com máscara, demonstrações, `DQNPolicy`, script de treino. Testado em singles e duplas.
- A fazer (a decidir com o dono): self-play (agente contra versões antigas de si mesmo), treino longo em duplas, ajuste de hiperparâmetros, backend TensorFlow/GPU, uma rede por jogador vs. uma por Pokémon (o código antigo usava uma por Pokémon).
