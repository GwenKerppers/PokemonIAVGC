# Parte 11 — Pokémon Champions (o formato competitivo atual)

Leia este doc para mexer no catálogo do Champions, nas regras dele ou na Mega Evolução. Estado em **2026-12-02** (dia em que a M-D começou).

## Por que existe
O VGC oficial passou a ser jogado no **Pokémon Champions** (lançado em 8/04/2026), não mais no Scarlet/Violet. Diferenças que importam
para o motor: **Mega Evolution no lugar da Terastalização** (o Tera segue previsto para regulações futuras, mas hoje está desligado),
as Megas do Legends Z-A (**Z-Megas**) e **regras de batalha próprias** (status, PP, stats). O motor foi escrito para o Gen 9 com Tera,
então o Champions é um **ruleset novo**, não um ajuste. O jogo base (`gen9`) continua existindo e é o padrão.

## Regulações (fonte: https://victoryroad.pro/champions-regulations/)
| Regulação | Período | Novidades |
|---|---|---|
| M-A | 08/04 a 17/06/2026 | lançamento |
| M-B | 17/06 a 09/09/2026 | +22 Pokémon |
| M-C | 09/09 a 02/12/2026 | +29 Pokémon e 6 Megas: Absol Z, Salamence, Garchomp Z, Lucario Z, Golisopod, Baxcalibur |
| **M-D** (atual) | 02/12/2026 a 03/03/2027 | +24 Pokémon (Cobalion, Cryogonal, Dondozo, Flamigo, Flygon, Grafaiai, Greninja Bond, Grumpig, Heatran, Kecleon, Latias, Latios, Porygon-Z, Regice, Regidrago, Regieleki, Regigigas, Regirock, Registeel, Seviper, Tatsugiri, Terrakion, Virizion, Zangoose) e 4 Megas (Heatran, Latias, Latios, Tatsugiri), mais 8 itens (Adrenaline Orb, Assault Vest, Choice Band, Choice Specs, Flame Orb, Mirror Herb, Toxic Orb, Weakness Policy) |

Regras do formato (M-B e M-C): duplas, nível 50, 6 Pokémon e escolhe 4, Species Clause e Item Clause, uma Mega por batalha e por lado,
Mega Stone obrigatória. As listas de Pokémon legais do site são imagens; a legalidade vem do validador do Showdown (abaixo).
Houve uma atualização de balanceamento do jogo em 02/12/2026; o Showdown a incorporou ao mod `champions` no commit usado (conferir `meta.json`).

## Catálogo (`data/catalog/champions/`)
Gerado do **mod `champions` do Pokémon Showdown** (desde 02/12 o mod é o da M-D; `championsregmb` = M-B), já com as heranças aplicadas. Os dados (golpes, habilidades, itens, learnsets) são os do mod atual; as regulações antigas só diferem na lista de legais.
- Gerar: `python scripts/build_champions_catalog.py [--commit HASH] [--skip-build]` (precisa de internet, `git`, `node` 22+ e `npm`; o Showdown
  fica em `.cache/showdown`, fora do git). O script baixa e compila o Showdown e roda `scripts/export_showdown_catalog.js`.
- Arquivos: `pokedex.json` (espécies legais em alguma regulação e suas formas), `moves.json` (com `maxpp`), `abilities.json`, `items.json`
  (Mega Stones com `megaStone`), `learnsets.json`, `legal.json` (por regulação: formato, regras, `species` e `megas` legais) e `meta.json`
  (**commit do Showdown usado**, contagens e mecânicas).
- Legalidade: calculada com o `TeamValidator` do próprio Showdown (formatos `[Gen 9 Champions] VGC 2026 Reg M-B` e `Reg M-D`), não à mão. **A M-C está congelada** em `scripts/champions_frozen_pools.json`: desde 02/12 o formato M-C do Showdown só bane 12 itens e não bane as espécies da M-D, então a lista de espécies dele deixou de valer; a lista congelada vem do commit `52ccb7aed1` (01/12), quando o mod ainda era o da M-C. Cada regulação em `legal.json` traz `banned_items` (os itens banidos: a M-C bane os que entraram na M-D) e `pool_source` (`showdown-validator` ou `frozen`).
- Seleção no Python (`vgc_ai/engine/catalog.py`): `catalog.set_ruleset("champions")`, `with catalog.using_ruleset("champions"):` ou a variável de
  ambiente `VGC_RULESET=champions`. `catalog.load_regulation("M-C")` e `catalog.load_meta()` leem o resto. O padrão continua `gen9`.
- Atual (commit `fa76963dc1`, 2026-12-02): M-B 264 espécies e 76 Megas; M-C 293 espécies e 82 Megas (congelada); **M-D 319 espécies e 88 Megas**; 938 golpes, 322 abilities e 587 itens no mod (os "atuais" filtrados pelo `catalog.py` são menos).
- **Atualizar** quando sair uma regulação nova ou um patch: rode o script de novo (sem `--commit`), confira `meta.json` e rode `verify.py`. Adicione a regulação em
  `REGULATIONS` no exportador e, se o Showdown deixar de modelar uma antiga, congele a lista dela em `champions_frozen_pools.json` antes de atualizar.

## Conferência com fontes externas
- M-C em relação à M-B: +29 espécies (contando formas) e as 6 Megas acima, nenhuma saiu: igual ao Victory Road (`tests/test_champions_catalog.py`).
- M-D em relação à M-C: 26 entradas de espécie = **24 Pokémon** (Tatsugiri tem 3 formas) e 6 entradas de Mega = **4 Megas**, nenhuma saiu: igual ao Victory Road.
- Mega Absol Z: tipos Dark/Ghost, stats 65/154/60/75/60/151, habilidade Sharpness: igual a duas fontes independentes (RankedBoost e a wiki da Nintendo).
- Garchomp não tem Nasty Plot no Champions (tinha no Legends Z-A): o conjunto de golpes é do Champions, não de outro jogo.
- Não verificado de forma independente: os stats das demais Megas novas (vêm só do Showdown) e como as Z-Megas diferem mecanicamente das Megas comuns.

## Regras do Champions lidas no mod do Showdown (ainda NÃO implementadas no nosso motor)
Fonte: `data/mods/champions/` (`scripts.ts`, `conditions.ts`, `abilities.ts`...) no commit acima.
- **Terastalização desligada** (`canTerastallize` devolve `null`). **Mega Evolution** por item (`item.megaStone`); a Mega **não reverte** ao desmaiar.
- **Stat Points** no lugar de EVs: 66 no total, no máximo 32 por stat, IVs sempre 31. HP = base + SP + 75; demais stats = base + SP + 20, depois a natureza (nível 50).
- **PP** = `(PP/5 + 1) * 4` (PP base limitado a 20, salvo golpes sem PP Up); já está em `maxpp` no catálogo.
- **Status**: paralisia impede de agir 1 vez em 8 (jogo base: 1 em 4); sono dura pouco (acorda no 2º ou 3º turno); congelamento termina até o 3º turno
  (25% de chance de descongelar por turno).
- Habilidades novas das Megas e ajustes de habilidades/golpes: ver `abilities.ts` e `moves.ts` do mod. Eject Button não impede mais U-turn/Volt Switch (Bulbapedia).

## Mega Evolution e Tera no motor (feito)
Ver `docs/partes/02-nucleo-do-motor.md` (seção "Rulesets e mecânicas"). Resumo: `Battle.rules` escolhe Tera (`gen9`) ou Mega (`champions`); `BattlePokemon.mega`
(`MegaForme`, montado com `attach_mega` a partir do catálogo) guarda a forma; `Battle.mega_evolve` troca espécie, tipos, peso, stats e habilidade, é permanente e
uma por lado; a pedra não pode ser tirada; a ação `mega=True` evolui antes dos golpes, por velocidade, sem recalcular a ordem dos golpes (Gen 9); a observação e o
espaço de ações têm os campos da Mega; a heurística evolui assim que pode. Testes em `tests/test_mega.py`.
Itens: os 182 itens atuais do Champions estão cobertos (85 Mega Stones pela mecânica, mais a Leek). A cobertura de itens e o `verify.py` consideram os itens de todos os rulesets.

## Times, Stat Points e PP do Champions (feito)
- **Stat Points** (`engine/stats.py`: `compute_stats_sp`, `validate_stat_points`): 66 no total, no máximo 32 por stat, IV fixo 31, nível 50. HP = base + SP + 75; os outros =
  base + SP + 20 e depois a natureza (+10% / -10%, truncado): é o `statModify` do mod `champions`. `BattlePokemon.stat_points` (None = EV/IV do jogo base) faz o
  `recalc_stats` (Mega Evolution) usar a conta certa. Cada SP soma 1 ao stat; 32 SP rendem o mesmo que 252 EVs no nível 50.
- **PP**: `Move.from_showdown` usa `maxpp` quando o catálogo o traz (Champions): Protect 8, Fake Out 12, Earthquake 12. O jogo base não muda.
- **`ChampionsTeamGenerator`** (`engine/teams.py`): times legais de uma regulação (`catalog.load_regulation`): espécies legais com habilidade implementada, golpes do learnset do Champions,
  itens legais da regulação (calculados pelo validador do Showdown e guardados em `legal.json` -> `items`) sem repetir (Item Clause), sem espécie repetida, Stat Points no padrão
  32/32/2, sem Tera. Com `mega_chance` (0,85) o time tem um Pokémon com a Mega Stone da forma dele (até `max_megas`, 1 por padrão) já ligado com `attach_mega`.
  `new_generator(rng, regulation=)` escolhe o gerador pelo ruleset ativo; `battle_data(gerador)` devolve as regras, golpes e itens para montar a `Battle`.
- **Linha de comando**: `python main.py --ruleset champions [--regulation M-C]` e `python scripts/train_dqn.py --ruleset champions [--regulation ...]`; `VGC_RULESET=champions` vale para
  `fuzz_battles.py` e para qualquer script. O `verify.py` roda um fuzz do Champions (item 6b).
- Atenção: a observação tem o mesmo tamanho nos dois rulesets, então um modelo treinado em um carrega no outro **sem erro**, mas não vale (Tera x Mega). Treine um por ruleset.

## O que falta no motor para a M-D (medido em 2026-12-02 sobre o que os legais da regulação atual usam)
- **18 habilidades**: Special Order (Mega Tatsugiri), Aura Guard (Lucario Z), Dragonize (Feraligatr), Eelevate (Eelektross), Fairy Aura (Floette), Fire Mane (Pyroar), Mega Sol (Meganium),
  Parental Bond (Kangaskhan), Piercing Drill (Excadrill), Spicy Spray (Scovillain) e, do jogo base, Battle Bond, Emergency Exit, Forecast, Mimicry,
  Screen Cleaner, Stance Change, Wandering Spirit, Zero to Hero. (Dá para portar do Showdown com fidelidade.)
- **4 golpes**: Electrify, Light of Ruin, Octolock, Dragon Darts. Os outros 517 que os legais aprendem já estão prontos.
- **Regras**: status do Champions (paralisia 1/8, sono curto, congelamento até o 3º turno) e os ajustes de habilidades/golpes do mod.
- **IA**: o clone precisa ser retreinado (a observação mudou: `OBS_SIZE` 520). Os resultados de `10-ia-dqn.md` são do Gen 9 com Tera.
- Pequenos: Truant contando a Mega como ação; os dois pedidos de Mega no mesmo turno só são evitados pelas políticas (o motor ignora o segundo em silêncio).

## Estado e pendências
- Feito: catálogo do Champions (M-B e M-C), seletor de ruleset, script de geração reprodutível, regras por ruleset (`engine/rules.py`), Mega Evolution, Leek,
  testes (`tests/test_champions_catalog.py`, `tests/test_mega.py`) e item 3b do `verify.py`.
- Feito também: Stat Points, PP do Champions, gerador de times por regulação, `--ruleset`/`--regulation` e fuzz do Champions no `verify.py`.
- Próximo: as 18 habilidades e 4 golpes; os status do Champions; depois a IA (novo clone em duplas, com avaliação pareada).
