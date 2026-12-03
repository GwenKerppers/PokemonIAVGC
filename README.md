# Pokémon VGC AI

Simulador de batalhas Pokémon (formato VGC, duplas) com agentes de aprendizado por reforço.
Usa a PokéAPI (via `pokebase`) e o Firestore como fonte de dados, e TensorFlow para os modelos.

## Estrutura do projeto

```
PokemonIAVGC/
├── main.py                     # ponto de entrada: simula partidas pelo motor novo (padrão) ou o fluxo antigo (--legacy)
├── requirements.txt
├── CLAUDE.md                   # guia para o Claude em chats novos (leia primeiro)
├── scripts/
│   ├── verify.py               # verificação geral: testes, isolamento do motor, catálogo, cobertura, fuzz
│   ├── train_dqn.py            # treina e avalia o agente DQN (demonstrações, DAgger, reforço, self-play)
│   ├── build_champions_catalog.py  # gera data/catalog/champions/ a partir do Pokémon Showdown (veja docs/partes/11-champions.md)
│   ├── fuzz_battles.py         # N batalhas aleatórias; lista exceções do motor
│   ├── coverage_report.py, moves_report.py, items_report.py   # geram os relatórios em docs/
│   ├── seed_pokemon_types.py   # popula o Firestore com os tipos dos Pokémon
│   └── check_gpu.py            # confere se o TensorFlow enxerga a GPU
├── tests/                      # testes automatizados do motor (veja docs/partes/07-testes.md)
├── docs/
│   ├── ENGINE.md               # referência técnica do motor
│   ├── partes/                 # um doc por parte do projeto, com como verificar
│   ├── COVERAGE.md, MOVES_COVERAGE.md, ITEMS_COVERAGE.md   # gerados por scripts, não editar
│   └── legacy/                 # material antigo, só para consulta
├── models_saved/               # modelos treinados (ignorado pelo git)
└── vgc_ai/
    ├── config.py               # caminhos, credenciais e constantes
    ├── data/
    │   ├── firebase_client.py  # inicialização única do Firebase
    │   ├── repository.py       # leituras do Firestore (bans, tipos, naturezas...)
    │   ├── pokeapi.py          # consultas à PokéAPI
    │   └── team_builder.py     # geração aleatória de times
    ├── models/
    │   ├── pokemon.py          # classe Pokemon (stats, status, agente RL)
    │   ├── move.py             # classe Move e cálculo de dano
    │   └── ability.py          # habilidades
    ├── battle/
    │   ├── battle.py           # laço da batalha
    │   ├── rules.py            # regras (nível, tamanho do time, restrições)
    │   ├── trainer.py          # treinador e seus turnos
    │   ├── weather.py          # clima
    │   └── terrain.py          # terreno
    ├── ai/
    │   └── persistence.py      # salvar/carregar objetos com pickle
    ├── bridge/                 # políticas (aleatória, heurística) e runner de partidas: liga o motor ao main.py
    ├── rl/                     # IA: ambiente de treino, DQN em numpy, demonstrações e DAgger (veja docs/partes/10-ia-dqn.md)
    └── engine/                 # NOVO motor de efeitos (veja docs/ENGINE.md)
        ├── battle.py           # estado, eventos e primitivas
        ├── abilities/          # abilities por tema
        ├── items/              # itens por tema (Choice, berries, Life Orb...)
        ├── catalog.py          # leitura do catálogo (ruleset gen9 ou champions)
        ├── stats.py            # fórmula dos stats e naturezas (compute_stats)
        ├── teams.py            # gerador de times aleatórios pelo catálogo
        ├── actions.py          # ações legais por Pokémon (golpes/alvos/trocas/Tera)
        ├── observe.py          # ações discretas com máscara e vetor de observação (base da IA)
        ├── estimate.py         # dano esperado sem efeitos colaterais
        ├── simulate.py         # batalhas aleatórias completas (fuzz)
        ├── item_moves.py       # golpes que dependem de itens (Knock Off, Trick, Fling...)
        ├── copy_moves.py       # Mimic, Sketch, Transform, Reflect Type
        ├── situational_moves.py # Struggle, Retaliate, Spite, Tidy Up, Uproar...
        └── coverage.py, move_coverage.py, item_coverage.py   # relatórios do que está implementado
```

## Como executar

1. Crie o ambiente e instale as dependências:
   ```bash
   python -m venv .venv
   source .venv/bin/activate        # no Windows: .venv\Scripts\activate
   pip install -r requirements.txt
   ```
2. Configure as credenciais do Firebase, de uma das duas formas:
   - salve o arquivo como `firebase-credentials.json` na raiz do projeto; ou
   - aponte para ele com a variável de ambiente `FIREBASE_CREDENTIALS`.

   Esse arquivo é secreto e já está no `.gitignore`.
3. (Opcional) defina `MODELS_DIR` para mudar onde os modelos treinados são salvos
   (padrão: `models_saved/`).
4. Baixe o catálogo de golpes/abilities (uma vez, precisa de internet) e confira a cobertura:
   ```bash
   python scripts/build_catalog.py
   python scripts/build_champions_catalog.py     # catálogo do Pokémon Champions (precisa de node 22+; opcional, já vem no repositório)
   python scripts/coverage_report.py
   python -m unittest discover -s tests -t .
   python scripts/verify.py          # roda tudo de uma vez
   ```
5. Rode o simulador a partir da raiz do projeto. Por padrão ele joga partidas pelo motor novo, sem internet, TensorFlow nem Firebase:
   ```bash
   python main.py                                   # 20 partidas em duplas: heurística x aleatória
   python main.py --battles 100 --format singles --p1 heuristic --p2 heuristic
   python main.py --ruleset champions               # Pokémon Champions: Mega Evolution, Stat Points (regulação mais recente)
   python main.py --ruleset champions --regulation M-C
   python main.py --legacy                          # fluxo antigo (PokéAPI + Firestore + redes por Pokémon)
   ```

## Licença

Esse produto foi feito apenas para ser apresentado como um TCC e como uma ferramenta para auxiliar jogadores competitivos do VGC, produto feito sem qualquer visão de lucro que possa prejudicar de alguma forma as empresas: **The Pokémon Company**; **Game Freak**; **Nintendo**.