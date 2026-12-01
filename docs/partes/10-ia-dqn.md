# Parte 10 — IA: ambiente de treino e agente DQN (`vgc_ai/rl/`)

Primeira IA sobre o motor novo (fase 5). **Só numpy** (rede, retropropagação e Adam escritos à mão): roda em qualquer máquina, sem GPU e sem TensorFlow, e os testes incluem uma checagem numérica do gradiente. O agente fica atrás de uma interface pequena (`DQNAgent.act/learn/save/load`), então trocar o miolo por TensorFlow ou PyTorch depois é uma mudança localizada.

## Arquivos
| Arquivo | Papel |
|---|---|
| `rl/env.py` | `BattleEnv`: o agente joga o lado 0 contra uma política do lado 1; `reset/step` devolvem `(obs, mask, ...)` |
| `rl/nn.py` | `MLP` (ReLU, backprop manual) e `Adam` (com corte de gradiente) |
| `rl/replay.py` | `ReplayBuffer` circular (obs, máscara, ação, recompensa, próxima obs/máscara, fim) e `LabelBuffer` (só obs, máscara e ação: rótulos do DAgger) |
| `rl/dqn.py` | `DQNAgent`: Double DQN com máscara de ações, Huber, rede alvo, ε-gulosa, demonstrações e rótulos do DAgger com perda de margem (DQfD simplificado), `save/load` (`.npz`) |
| `rl/train.py` | `train`, `collect_demos` (a heurística joga no lugar do agente), `collect_dagger` (o agente joga e a heurística rotula), `evaluate` (partidas completas), `make_env` |
| `bridge/dqn_policy.py` | `DQNPolicy`: usa o agente como `Policy` (`main.py --p1 dqn:caminho.npz`) |
| `scripts/train_dqn.py` | linha de comando de treino e avaliação |

## Demonstrações e DAgger
A cópia pura da heurística (`collect_demos` + `pretrain`) só vê estados que a heurística visita; quando o agente erra, cai em estados que nunca viu e erra mais (desvio acumulado). O **DAgger** corrige isso: o agente joga (gulosamente), a heurística diz em cada estado visitado qual teria sido a ação certa, e os rótulos entram no treino.
- `collect_dagger(agent, env, episodes, beta=..., seed=...)`: em cada decisão, com probabilidade `beta` executa a ação da heurística, senão a do agente. Se o agente executou a mesma ação da heurística, a transição completa vai para `agent.demo`; se não, só `(obs, máscara, ação certa)` vai para `agent.labels` (`add_label`). Devolve `win_rate`, `decisions`, `labels` e `agreement` (fração das decisões do agente iguais às da heurística: a métrica a acompanhar).
- Rótulo **não tem recompensa nem próximo estado válidos** (a ação rotulada não foi a executada), então entra só na perda de margem: `learn_on(..., td_mask=...)` zera o termo TD dessas amostras. O lote do especialista mistura `demo` e `labels` na proporção de tamanho dos buffers, tanto no `pretrain` quanto em `learn`.
- No script, cada rodada faz `collect_dagger` com `beta = --dagger-beta * 0.5**rodada` e depois `--dagger-steps` passos de `pretrain`. `--dagger-iters` exige `--demo-episodes`. Os rótulos não são salvos no `.npz`.
- Memória: cada transição de demonstração custa ~3,8 KB (obs 478 floats x2); cada rótulo ~1,9 KB. Ajuste `--demo-capacity` (20.000) e `--label-capacity` (60.000).

## Avaliação e checkpoint
- **Avaliação com intervalo de confiança.** O script imprime `135/300 (45%, IC95% 39%–51%)` (`describe_tally`, intervalo de Wilson). Com `n` partidas o desvio da taxa de vitória é ~`50/sqrt(n)` pontos: **~5 pontos com 100 partidas, ~3 com 300**. Diferenças menores que o intervalo não são resultado. `--eval-n` agora vale 200 por padrão.
- **Sementes em faixas separadas** (`rl/train.py`): `EVAL_SEED = 700_000_000` (número final) e `VALID_SEED = 900_000_000` (escolha de checkpoint). A semente também define os times, então as faixas ficam longe das sementes de treino (episódios `0..`, demonstrações `500.000..`, DAgger `700.000..`) para não haver vazamento de times. Mesmo agente + mesma semente = mesmas partidas (a avaliação é determinística). Os números das tabelas antigas deste doc usaram a semente 10.000 e 40–60 partidas.
- **Checkpoint (`--checkpoint`).** Valida contra a heurística (`--valid-n`, padrão 300) depois do arranque, de cada rodada de DAgger e a cada `--checkpoint-every` episódios de reforço (padrão 500, mais o último episódio); guarda os pesos do melhor (`BestModel`; empate fica com o mais antigo) e, no fim, **restaura o melhor antes de salvar `--out`**. A avaliação final é feita numa amostra que não participou da escolha (escolher o melhor e reportar na mesma amostra infla o resultado). Se o melhor não for o último, o script também avalia o último modelo, para mostrar se a escolha valeu a pena.
- **Cuidado com o tamanho da validação.** Com `--valid-n 100` o checkpoint escolheu o `arranque` (47%) e o último modelo foi melhor na avaliação independente (51% contra 45%): a escolha era ruído. Com 300 o ruído cai para ~3 pontos, mas **se os checkpoints são parecidos entre si, a escolha continua arbitrária** (ver medições do DAgger). O checkpoint protege contra um treino que piora, não distingue modelos equivalentes.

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

# arranque + DAgger (sem fase de reforço: --episodes 0)
python scripts/train_dqn.py --demo-episodes 1200 --pretrain-steps 6000 --dagger-iters 8 --dagger-episodes 400 \
    --dagger-steps 3000 --episodes 0 --opponent random,heuristic --format singles --eval-n 100 \
    --demo-capacity 40000 --checkpoint --eval-n 300 --out models_saved/dqn.npz   # --checkpoint: salva o melhor, não o último

# jogar o modelo salvo
python main.py --p1 dqn:models_saved/dqn.npz --p2 heuristic --format singles --battles 50
```
`models_saved/` está no `.gitignore`. Opções úteis: `--format doubles`, `--hidden 256,128`, `--lr`, `--gamma`, `--train-every`, `--ko-bonus`, `--eval-n` (partidas de avaliação por adversário; 0 pula), `--dagger-*`, `--demo-capacity`, `--label-capacity`, `--checkpoint`, `--valid-n`, `--checkpoint-every`. Se rodar reforço (`--episodes > 0`) depois do DAgger, use `--eps-start 0.1` para não jogar o modelo fora com exploração alta.

## Medições (singles, 4 Pokémon por lado, lados alternados; o ruído é de ±6 pontos com 60 partidas)
| Agente | contra aleatória | contra heurística |
|---|---|---|
| referência: heurística | 49/60 (82%) | espelho: ~50% |
| DQN do zero, 1.500 episódios contra aleatória | 50% | ~10% |
| arranque só com 300 episódios de demonstração (3.000 passos) | 29/40 (73%) | 11/40 (28%) |
| arranque com 1.200 episódios (buffer de 20.000 transições) + 6.000 passos | 47/60 (78%) | 22/60 (37%) |
| o mesmo + 1.500 episódios de reforço (ε 0,05) | 44/60 (73%) | 19/60 (32%) |

**DAgger** (singles; arranque de 1.200 episódios + 6.000 passos, depois 8 rodadas de 400 episódios x 3.000 passos, `--demo-capacity 40000`, ~6 min na CPU). Duas amostras independentes de 300 partidas contra a heurística, mesmos modelos:

| Modelo | avaliação (`EVAL_SEED`) | validação (`VALID_SEED`) |
|---|---|---|
| arranque (sem DAgger) | 135/300 (45%, IC95% 39%–51%) | 139/300 (46%) |
| DAgger, rodada 8 (último) | 154/300 (51%, IC95% 46%–57%) | 131/300 (44%) |

Contra a aleatória: 86% (257–258/300) nos dois. Na validação, os 9 checkpoints (arranque + 8 rodadas) ficaram entre 42% e 46%. **Conclusão: o DAgger não deu ganho mensurável.** Uma rodada de 100 partidas chegou a mostrar 39/100 → 44/100, mas era ruído (a nova linha de base do arranque é 45%); numa amostra o último modelo parece melhor (+6 pontos), na outra, pior (-2), e todos os intervalos se sobrepõem. A concordância com a heurística ficou **estável em ~65%** nas 8 rodadas (67, 65, 65, 64, 63, 65, 67, 65%) e a perda em ~0,15: o limite é a observação, não a falta de dados. Para detectar diferenças de 3–5 pontos seriam necessárias ~1.000 partidas por modelo. Diagnóstico por tipo de decisão (150 episódios, modelo final):

| Decisão da heurística | decisões | concordância |
|---|---|---|
| golpe de dano | ~2.100 | 70–86% |
| golpe de status | ~400 | 19–33% |
| golpe com Tera | 76 | 0–11% |
| troca forçada | 306 | 90% |
| troca voluntária | 20 | 0–12% |

Hipóteses (não testadas ainda): (1) a observação do golpe não traz o que decide os golpes de status da heurística (cura, boost, status, clima/campo) nem se o golpe nocauteia (a heurística soma +0,3 por nocaute, e o dano esperado está truncado em 1,0); (2) a regra do Tera é "tipo do golpe = Tera type do Pokémon", um cruzamento de dois one-hots espalhados no vetor, e só ~3% das decisões; (3) a troca voluntária é rara demais. Mexer na observação muda `OBS_SIZE` e invalida modelos salvos.

Leitura honesta: o DQN **do zero** ainda não aprende em 1.500 episódios (o jogo tem recompensa esparsa e muito ruído); o **arranque pela heurística** leva o agente a ~75% contra a aleatória e ~35% contra a heurística; o refinamento por reforço de 1.500 episódios **não melhorou de forma mensurável**. Para passar da heurística vão ser necessários muito mais episódios (dezenas de milhares), mais demonstrações, ajuste de hiperparâmetros e, provavelmente, self-play. Tudo isso roda na CPU (cerca de 0,1 s por episódio de singles); se ficar lento, o próximo passo é trocar o backend por TensorFlow na GPU.

## Verificar
```bash
python -m unittest tests.test_rl          # rede (gradiente numérico), buffer, DQN, ambiente, demonstrações, política e script
python scripts/verify.py                  # engine e rl não podem importar TensorFlow/Firebase/código antigo
```

## Estado e pendências
- Feito: ambiente, DQN com máscara, demonstrações, `DQNPolicy`, script de treino. Testado em singles e duplas.
- Feito (DAgger): `collect_dagger`, `LabelBuffer`, `add_label`, `td_mask` e as opções `--dagger-*` do script. Sem ganho mensurável ainda; ver medições.
- Feito (avaliação): intervalo de confiança nos relatórios, faixas de semente separadas para validação e avaliação, `--checkpoint` com `BestModel`.
- Próximo passo sugerido: enriquecer a observação dos golpes (flags de nocaute, cura/boost/status, "tipo do golpe = Tera type") e repetir o DAgger; a concordância (65%) e as vitórias contra a heurística (45–51%, IC ±6) são o que comparar, com 300+ partidas.
- A fazer (a decidir com o dono): self-play (agente contra versões antigas de si mesmo), treino longo em duplas, ajuste de hiperparâmetros, backend TensorFlow/GPU, uma rede por jogador vs. uma por Pokémon (o código antigo usava uma por Pokémon).
