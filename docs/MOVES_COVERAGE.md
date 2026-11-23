# Cobertura de golpes

Gerado por `python scripts/moves_report.py`. Não edite à mão.

- Golpes no catálogo (Gen 9): **685**
- Prontos só com os dados: **534**
- Prontos com regra própria implementada: **127**
- Pendentes: **24**

`Prontos só com os dados` assume que o catálogo descreve o golpe por inteiro; golpes com regra escondida (funções do Showdown) só são detectados pela lista manual.

## Pendências por motivo

- regra própria (lista manual) (15): Judgment, Knock Off, Mimic, Population Bomb, Reflect Type, Retaliate, Sketch, Spite, Struggle, Switcheroo, Tera Starstorm, Tidy Up, Topsy-Turvy, Transform, Trick
- campo `basePowerCallback` (4): Fire Pledge, Grass Pledge, Tera Blast, Water Pledge
- campo `condition` sem condição conhecida (1): Fling
- campo `hasSheerForceBoost` (1): Order Up
- campo `smartTarget` (1): Dragon Darts
- condição `uproar` (1): Uproar
- condição `wonderroom` (1): Wonder Room
