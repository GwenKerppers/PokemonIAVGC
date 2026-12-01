# Parte 10 — IA: ambiente de treino e agente DQN (`vgc_ai/rl/`)

Primeira IA sobre o motor novo (fase 5). **Só numpy** (rede, retropropagação e Adam escritos à mão): roda em qualquer máquina, sem GPU e sem TensorFlow, e os testes incluem uma checagem numérica do gradiente. O agente fica atrás de uma interface pequena (`DQNAgent.act/learn/save/load`), então trocar o miolo por TensorFlow ou PyTorch depois é uma mudança localizada.

## Arquivos
| Arquivo | Papel |
|---|---|
| `rl/env.py` | `BattleEnv`: o agente joga o lado 0 contra uma política do lado 1; `reset/step` devolvem `(obs, mask, ...)` |
| `rl/nn.py` | `MLP` (ReLU, backprop manual) e `Adam` (com corte de gradiente) |
| `rl/replay.py` | `ReplayBuffer` circular (obs, máscara, ação, recompensa, próxima obs/máscara, fim) `LabelBuffer` (só obs, máscara e ação: rótulos do DAgger) e `NStepAccumulator` (retornos de n passos) |
| `rl/dqn.py` | `DQNAgent` (e `FrozenAgent`, cópia congelada só para jogar): Double DQN com máscara de ações, Huber, rede alvo, ε-gulosa, demonstrações e rótulos do DAgger com perda de margem (DQfD simplificado), `save/load` (`.npz`) |
| `rl/train.py` | `train`, `collect_demos` (a heurística joga no lugar do agente), `collect_dagger` (o agente joga e a heurística rotula), `evaluate` (partidas completas), `make_env`, `OpponentPool` (adversários-base e versões antigas do agente) |
| `bridge/dqn_policy.py` | `DQNPolicy`: usa o agente como `Policy` (`main.py --p1 dqn:caminho.npz`) |
| `scripts/train_dqn.py` | linha de comando de treino e avaliação |

## Demonstrações e DAgger
A cópia pura da heurística (`collect_demos` + `pretrain`) só vê estados que a heurística visita; quando o agente erra, cai em estados que nunca viu e erra mais (desvio acumulado). O **DAgger** corrige isso: o agente joga (gulosamente), a heurística diz em cada estado visitado qual teria sido a ação certa, e os rótulos entram no treino.
- `collect_dagger(agent, env, episodes, beta=..., seed=...)`: em cada decisão, com probabilidade `beta` executa a ação da heurística, senão a do agente. Se o agente executou a mesma ação da heurística, a transição completa vai para `agent.demo`; se não, só `(obs, máscara, ação certa)` vai para `agent.labels` (`add_label`). Devolve `win_rate`, `decisions`, `labels` e `agreement` (fração das decisões do agente iguais às da heurística: a métrica a acompanhar).
- Rótulo **não tem recompensa nem próximo estado válidos** (a ação rotulada não foi a executada), então entra só na perda de margem: `learn_on(..., td_mask=...)` zera o termo TD dessas amostras. O lote do especialista mistura `demo` e `labels` na proporção de tamanho dos buffers, tanto no `pretrain` quanto em `learn`.
- No script, cada rodada faz `collect_dagger` com `beta = --dagger-beta * 0.5**rodada` e depois `--dagger-steps` passos de `pretrain`. `--dagger-iters` exige `--demo-episodes`. Os rótulos não são salvos no `.npz`.
- Memória: cada transição de demonstração custa ~4,1 KB (obs 510 floats x2); cada rótulo ~2,0 KB. Ajuste `--demo-capacity` (20.000) e `--label-capacity` (60.000).

## Reforço: n passos, self-play e `--init`
- **Retornos de n passos** (`train(..., n_step=n)`, `--n-step`): a recompensa esparsa do fim do jogo chega mais rápido aos estados anteriores. `NStepAccumulator` junta os passos de cada episódio; a transição de `s_t` carrega `R = r_t + g*r_(t+1) + ... + g^(n-1)*r_(t+n-1)` e o estado `s_(t+n)`. Para não mudar o formato do buffer, a coluna `done` guarda `1 - g^(n-1)` nas janelas cheias (o alvo de Bellman `R + g*(1-done)*V` vira `R + g^n*V`), `1` nas que terminam o episódio e `0` com n = 1 (idêntico ao Q-learning de um passo). Cada decisão gera exatamente uma transição. Só o reforço usa n passos; demonstrações e DAgger continuam de um passo (cada amostra traz o seu desconto, então os dois convivem no mesmo lote).
- **Adversários com versões antigas** (`OpponentPool`, `--self-play F`): com probabilidade `F` o episódio é jogado contra uma cópia congelada do agente (`agent.snapshot()` -> `FrozenAgent`, leve: só a rede), senão contra uma base (`--opponent`). A cada `--snapshot-every` episódios entra uma cópia nova; ficam as `--max-snapshots` mais recentes. O clone entra como primeira cópia. As bases continuam no sorteio como âncora e a validação do checkpoint continua sendo contra a heurística.
- **`--init modelo.npz`**: parte dos pesos de um modelo salvo (a arquitetura vem do arquivo). Fluxo: treinar o clone uma vez (arranque + DAgger, `--out`) e rodar o reforço depois, com `--demo-episodes N --pretrain-steps 0` para recolher demonstrações novas (o âncora de margem do reforço) sem repetir o arranque. O modelo inicial é avaliado e validado como candidato a checkpoint, então o resultado final nunca é pior que ele pela validação.

- **Aquecimento do crítico** (`--warmup-episodes E --warmup-steps S`, `agent.warmup`, `collect_greedy`): o clone joga `E` episódios gulosos e a rede Q é treinada `S` passos para **avaliar a política do clone**: o alvo usa a ação que o clone escolheria no estado seguinte (`targets(..., policy=)`), não o máximo da própria Q, e a margem mantém a ação tomada acima das outras, então o argmax não muda. Só a escala dos valores Q passa a refletir retornos. Roda depois do `--init`/arranque e antes do reforço; o resultado vira candidato a checkpoint.
- **Especialista decrescente** (`--expert-decay N --expert-floor F`, `agent.set_expert_scale`): durante o reforço, a fração de demonstrações no lote e o peso da margem são multiplicados por `max(F, 1 - episódio/N)`. Com 0 o reforço é puro. Sem `--expert-decay` o peso fica em 1 (comportamento anterior).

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
    --dagger-steps 3000 --episodes 0 --opponent random,heuristic --format singles \
    --demo-capacity 40000 --checkpoint --eval-n 300 --out models_saved/clone.npz   # --checkpoint: salva o melhor, não o último

# reforço a partir do clone: n passos + 50% dos episódios contra versões antigas do agente
python scripts/train_dqn.py --init models_saved/clone.npz --demo-episodes 1200 --pretrain-steps 0 \
    --demo-capacity 40000 --episodes 20000 --eps-start 0.1 --hp-weight 0.5 --n-step 3 --self-play 0.5 \
    --snapshot-every 1500 --opponent random,heuristic --format singles --checkpoint --checkpoint-every 1500 \
    --valid-n 300 --eval-n 500 --out models_saved/rl.npz

# jogar o modelo salvo
python main.py --p1 dqn:models_saved/dqn.npz --p2 heuristic --format singles --battles 50
```
`models_saved/` está no `.gitignore`. Opções úteis: `--format doubles`, `--hidden 256,128`, `--lr`, `--gamma`, `--train-every`, `--ko-bonus`, `--eval-n` (partidas de avaliação por adversário; 0 pula), `--dagger-*`, `--demo-capacity`, `--label-capacity`, `--checkpoint`, `--valid-n`, `--checkpoint-every`, `--init`, `--n-step`, `--self-play`, `--snapshot-every`, `--max-snapshots`, `--warmup-episodes`, `--warmup-steps`, `--expert-decay`, `--expert-floor`. Se rodar reforço (`--episodes > 0`) depois do DAgger, use `--eps-start 0.1` para não jogar o modelo fora com exploração alta.

## Medições (singles, 4 Pokémon por lado, lados alternados; o ruído é de ±6 pontos com 60 partidas)
| Agente | contra aleatória | contra heurística |
|---|---|---|
| referência: heurística | 49/60 (82%) | espelho: ~50% |
| DQN do zero, 1.500 episódios contra aleatória | 50% | ~10% |
| arranque só com 300 episódios de demonstração (3.000 passos) | 29/40 (73%) | 11/40 (28%) |
| arranque com 1.200 episódios (buffer de 20.000 transições) + 6.000 passos | 47/60 (78%) | 22/60 (37%) |
| o mesmo + 1.500 episódios de reforço (ε 0,05) | 44/60 (73%) | 19/60 (32%) |

**DAgger com a observação antiga (478 floats, antes das flags dos golpes)** (singles; arranque de 1.200 episódios + 6.000 passos, depois 8 rodadas de 400 episódios x 3.000 passos, `--demo-capacity 40000`, ~6 min na CPU). Duas amostras independentes de 300 partidas contra a heurística, mesmos modelos:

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

Causas (confirmadas pelo experimento seguinte): (1) a observação do golpe não trazia o que decide os golpes de status da heurística (cura, boost, status, clima/campo) nem se o golpe nocauteia; a heurística soma +0,3 por nocaute (`dano * max_hp >= 0,95 * hp` do alvo), uma comparação entre o dano esperado e o HP do alvo, que ficam em partes distantes do vetor (o dano esperado já é limitado ao HP do alvo, então não há truncamento); (2) a regra do Tera é "tipo do golpe = Tera type do Pokémon", um cruzamento de dois one-hots, e só ~3% das decisões; (3) a troca voluntária é rara demais.

**Observação enriquecida (510 floats, 8 flags novas por golpe: `nocaute_foe0/1`, `cura`, `boost_proprio`, `reduz_alvo`, `status_alvo`, `campo`, `tipo_tera`).** Mesma receita (arranque + 8 rodadas de DAgger, checkpoint), avaliação em 500 partidas e validação em 300:

| | 478 floats (antes) | 510 floats (agora) |
|---|---|---|
| perda do arranque (final) | 0,173 | 0,089 |
| concordância com a heurística, rodada 1 → 8 | 67% → 65% (parada) | 76% → 82% (sobe) |
| arranque contra a heurística | 135/300 (45%, IC95% 39%–51%) | 242/500 (48%, IC95% 44%–53%) |
| DAgger, rodada 8, contra a heurística | 154/300 (51%, IC95% 46%–57%) | 247/500 (49%, IC95% 45%–54%) |
| modelo salvo pelo checkpoint | arranque (validação 46%) | DAgger 2 (validação 156/300, 52%): avaliação 253/500 (51%, IC95% 46%–55%) |
| contra a aleatória | 86% | 88–89% |

Diagnóstico por tipo de decisão, modelo salvo (150 episódios, 2.996 decisões, concordância total 78%; antes 65%):

| Decisão da heurística | concordância antes | concordância agora |
|---|---|---|
| golpe de dano | 70–86% | 80–93% |
| golpe de status | 19–33% | 34–61% |
| golpe com Tera (55 decisões) | 0–11% | 18–88% |
| troca forçada | 90% | 81% |
| troca voluntária (22 decisões) | 0–12% | 0–29% |

Leitura: as flags resolveram o gargalo de **imitação** (concordância 65% → 82%, perda pela metade, e agora o DAgger faz a concordância subir a cada rodada). Em **vitórias** o resultado é o esperado de uma cópia: ~50% contra a própria heurística (48–51%, todos os intervalos se sobrepõem; os 9 checkpoints ficaram entre 48% e 52% na validação, então "DAgger 2" foi escolhido por uma diferença de ~3 pontos que é ruído). Imitar a heurística não passa de ~50% contra ela; para ir além é preciso reforço ou self-play. Ainda fracos: golpes de status quando o Pokémon tem um só golpe de dano (34%) e troca forçada (81%, abaixo dos 90% de antes; **causa não investigada**: em singles a heurística e a observação usam o mesmo critério, o melhor dano da reserva contra o adversário, então podem ser empates de valor ou o modelo salvo ser o da rodada 2, anterior às últimas). Modelos treinados com a observação de 478 floats não carregam mais (erro "retreine o modelo").

**Reforço a partir do clone** (singles, `--hp-weight 0.5`, `--eps-start 0.1`, demonstrações novas de 1.200 episódios, mesmo clone nas três rodadas: 253/500 = 51% contra a heurística e 89% contra a aleatória; validação do clone: 52%). Todas as validações contra a heurística (`VALID_SEED`) depois do início ficaram **abaixo** do clone:

| Variante | episódios | validações (contra a heurística) | último modelo, avaliação de 500 partidas |
|---|---|---|---|
| A: 1 passo, só `random,heuristic` (`lr` 5e-4) | 3.000 | 46–48% (200 partidas cada) | 228/500 (46%) contra a heurística; 87% contra a aleatória |
| B: 3 passos + 50% contra versões antigas (`lr` 5e-4) | 3.000 | 44–48% (200 partidas cada) | 234/500 (47%) contra a heurística; 83% contra a aleatória |
| C: como B, `lr` 1e-4, cópias a cada 1.500 | 12.000 (interrompido no 9.000: o processo foi encerrado) | 45–49% (300 partidas cada, 6 pontos de 1.500 em 1.500) | não chegou à avaliação final |
| D: como C + aquecimento do crítico (400 episódios, 4.000 passos) + especialista caindo de 1 a 0,1 em 3.000 episódios | 3.000 | 49% após o aquecimento; 51, 50, 51, 46, 41, 40% a cada 500 episódios | **190/500 (38%, IC95% 34%–42%)** contra a heurística; 79% contra a aleatória |

Nas rodadas A, B e D o checkpoint devolveu o modelo inicial (validação 52%), então o reforço não estragou o resultado salvo, mas **também não melhorou nada**. Velocidade: ~0,08 s por episódio de reforço, 20.000 episódios levam ~25 min de CPU.

**O que o D mostra.** O aquecimento funcionou: a perda caiu de 0,433 para 0,084 e a política praticamente não mudou (50% contra a heurística, antes 51%). Enquanto o especialista ainda pesava no lote (até ~1.500 episódios), o modelo ficou em 50–51%; **conforme o apoio caía para 0,1, a validação caiu até 40%** e o último modelo ficou em 38% na avaliação (IC95% 34%–42%, contra 51% do clone: diferença significativa). Ou seja, a hipótese de que o problema era a calibração dos valores Q **não se confirmou**: com os valores calibrados, o reforço sozinho ainda empurra a política para pior. Quem segurava o modelo em ~50% era a margem de demonstração. Hipóteses (não testadas): (1) o máximo sobre ações que o clone quase nunca toma é superestimado (erro de aproximação, clássico em Q-learning) e, sem a margem, essas ações passam a ser escolhidas; (2) a recompensa moldada por HP (`--hp-weight 0.5`) pode não estar alinhada com ganhar a partida; (3) retornos de n passos com exploração ε são enviesados (fora da política); (4) o self-play contra cópias que mudam torna o alvo não estacionário. Nenhuma das quatro foi isolada ainda. Experimentos baratos para isolá-las (3.000 episódios, ~15 min cada, independentes, podem rodar em paralelo): `--hp-weight 0` (só vitória/derrota), `--n-step 1`, `--self-play 0` e `--expert-decay 0` (margem sempre ligada), cada um mudando uma coisa em relação ao D.

Leitura honesta: o DQN **do zero** ainda não aprende em 1.500 episódios (o jogo tem recompensa esparsa e muito ruído); o **arranque pela heurística** (com a observação enriquecida) leva o agente a ~88% contra a aleatória e ~50% contra a heurística (antes das flags eram ~75% e ~35%, medidas com poucas partidas); o refinamento por reforço de 1.500 episódios **não melhorou de forma mensurável**. Para passar da heurística vão ser necessários muito mais episódios (dezenas de milhares), mais demonstrações, ajuste de hiperparâmetros e, provavelmente, self-play. Tudo isso roda na CPU (cerca de 0,1 s por episódio de singles); se ficar lento, o próximo passo é trocar o backend por TensorFlow na GPU.

## Verificar
```bash
python -m unittest tests.test_rl          # rede (gradiente numérico), buffer, DQN, ambiente, demonstrações, política e script
python scripts/verify.py                  # engine e rl não podem importar TensorFlow/Firebase/código antigo
```

## Estado e pendências
- Feito: ambiente, DQN com máscara, demonstrações, `DQNPolicy`, script de treino. Testado em singles e duplas.
- Feito (DAgger): `collect_dagger`, `LabelBuffer`, `add_label`, `td_mask` e as opções `--dagger-*` do script. Com a observação enriquecida a concordância sobe a cada rodada; ver medições.
- Feito (avaliação): intervalo de confiança nos relatórios, faixas de semente separadas para validação e avaliação, `--checkpoint` com `BestModel`.
- Feito (observação): 8 flags por golpe (`OBS_SIZE` 478 → 510); concordância com a heurística 65% → 82%, vitórias contra ela ~50% (equivalente).
- Próximo passo sugerido: reforço e self-play partindo do clone (ele já empata com a heurística; só o reforço pode passar de 50%). Usar `--checkpoint` com `--valid-n 300` ou mais, `--eps-start` baixo (0,05–0,1) e `--eval-n` de 500+ para enxergar ganhos de 3–5 pontos.
- Feito (reforço): retornos de n passos, self-play com versões antigas (`OpponentPool`/`FrozenAgent`), `--init`, aquecimento do crítico e especialista decrescente; testados, **sem ganho mensurável em 3.000–9.000 episódios, e com o especialista decrescendo a política piora** (ver medições).
- Próximo passo sugerido: isolar a causa com os experimentos de uma variável (hp-weight 0, n-step 1, self-play 0, margem sempre ligada); se o reforço por Q-learning não passar de ~50%, trocar por uma política com gradiente de política regularizada pelo clone (PPO com penalidade de KL), que não depende de máximos sobre ações raras.
- A fazer (a decidir com o dono): treino longo em duplas, ajuste de hiperparâmetros, backend TensorFlow/GPU, uma rede por jogador vs. uma por Pokémon (o código antigo usava uma por Pokémon).
