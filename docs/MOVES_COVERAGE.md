# Cobertura de golpes

Gerado por `python scripts/moves_report.py`. Não edite à mão.

- Golpes no catálogo (Gen 9): **685**
- Prontos só com os dados: **524**
- Prontos com regra própria implementada: **141**
- Pendentes: **20**

`Prontos só com os dados` assume que o catálogo descreve o golpe por inteiro; golpes com regra escondida (funções do Showdown) só são detectados pela lista manual.

## Pendências por motivo

- regra própria (lista manual) (12): Judgment, Mimic, Population Bomb, Reflect Type, Retaliate, Sketch, Spite, Struggle, Tera Starstorm, Tidy Up, Topsy-Turvy, Transform
- campo `basePowerCallback` (4): Fire Pledge, Grass Pledge, Tera Blast, Water Pledge
- campo `hasSheerForceBoost` (1): Order Up
- campo `smartTarget` (1): Dragon Darts
- condição `uproar` (1): Uproar
- condição `wonderroom` (1): Wonder Room
