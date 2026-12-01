# Parte 11 — Pokémon Champions (o formato competitivo atual)

Leia este doc para mexer no catálogo do Champions, nas regras dele ou na Mega Evolução. Estado em **2026-12-01**.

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
| **M-D** | 02/12/2026 a 03/03/2027 | +24 Pokémon e 4 Megas, **ainda não publicados** nem no Showdown (verificado em 01/12) |

Regras do formato (M-B e M-C): duplas, nível 50, 6 Pokémon e escolhe 4, Species Clause e Item Clause, uma Mega por batalha e por lado,
Mega Stone obrigatória. As listas de Pokémon legais do site são imagens; a legalidade vem do validador do Showdown (abaixo).
Há uma atualização de balanceamento do jogo em 02/12/2026 (ainda não está no Showdown).

## Catálogo (`data/catalog/champions/`)
Gerado do **mod `champions` do Pokémon Showdown** (`championsregmb` = M-B, `champions` = M-C), já com as heranças aplicadas.
- Gerar: `python scripts/build_champions_catalog.py [--commit HASH] [--skip-build]` (precisa de internet, `git`, `node` 22+ e `npm`; o Showdown
  fica em `.cache/showdown`, fora do git). O script baixa e compila o Showdown e roda `scripts/export_showdown_catalog.js`.
- Arquivos: `pokedex.json` (espécies legais em alguma regulação e suas formas), `moves.json` (com `maxpp`), `abilities.json`, `items.json`
  (Mega Stones com `megaStone`), `learnsets.json`, `legal.json` (por regulação: formato, regras, `species` e `megas` legais) e `meta.json`
  (**commit do Showdown usado**, contagens e mecânicas).
- Legalidade: calculada com o `TeamValidator` do próprio Showdown (formatos `[Gen 9 Champions] VGC 2026 Reg M-B/M-C`), não à mão.
- Seleção no Python (`vgc_ai/engine/catalog.py`): `catalog.set_ruleset("champions")`, `with catalog.using_ruleset("champions"):` ou a variável de
  ambiente `VGC_RULESET=champions`. `catalog.load_regulation("M-C")` e `catalog.load_meta()` leem o resto. O padrão continua `gen9`.
- Atual (commit `52ccb7aed1`, 2026-12-01): M-B 264 espécies e 76 Megas; M-C 293 espécies e 82 Megas; 515 golpes, 317 abilities, 170 itens "atuais".
- **Atualizar** quando sair a M-D ou o patch: rode o script de novo (sem `--commit`), confira `meta.json` e rode `verify.py`. Cada regulação nova vira
  um mod no Showdown; adicione-a em `REGULATIONS` no exportador.

## Conferência com fontes externas
- M-C em relação à M-B: +29 espécies (contando formas) e as 6 Megas acima, nenhuma saiu: igual ao Victory Road (`tests/test_champions_catalog.py`).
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

## O que falta no motor para a M-C (medido em 2026-12-01 sobre o que os legais usam)
- **Mega Evolution** (mecânica): 81 Mega Stones sem efeito (+ `Leek`), formas, uma por lado, momento de ativação, recálculo de velocidade, ability da Mega.
- **17 habilidades**: Aura Guard (Lucario Z), Dragonize (Feraligatr), Eelevate (Eelektross), Fairy Aura (Floette), Fire Mane (Pyroar), Mega Sol (Meganium),
  Parental Bond (Kangaskhan), Piercing Drill (Excadrill), Spicy Spray (Scovillain) e, do jogo base, Battle Bond, Emergency Exit, Forecast, Mimicry,
  Screen Cleaner, Stance Change, Wandering Spirit, Zero to Hero. (Dá para portar do Showdown com fidelidade.)
- **4 golpes**: Electrify, Light of Ruin, Octolock, Dragon Darts. Os outros 506 que os legais aprendem já estão prontos.
- **Regras**: Stat Points, PP máximo, status do Champions, Tera desligado por ruleset (hoje o motor sempre permite Tera).
- **Times**: o gerador de times ainda usa o catálogo do jogo base; precisa usar `load_regulation()` (6 escolhe 4, nível 50, Mega Stone nas Megas).
- **IA**: observação e ações com Mega (o bit do Tera por golpe vira "mecanismo especial"), regra de Mega na heurística, novo clone. Os resultados de
  `10-ia-dqn.md` são do Gen 9 com Tera.

## Estado e pendências
- Feito: catálogo do Champions (M-B e M-C), seletor de ruleset, script de geração reprodutível, testes (`tests/test_champions_catalog.py`) e item 3b do `verify.py`.
- Próximo: Mega Evolution no motor e Tera desligado por ruleset; depois habilidades, golpes, Stat Points/PP/status; depois times e IA.
