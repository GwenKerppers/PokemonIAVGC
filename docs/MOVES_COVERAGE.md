# Cobertura de golpes

Gerado por `python scripts/moves_report.py`. Não edite à mão.

- Golpes no catálogo (Gen 9): **685**
- Prontos só com os dados: **525**
- Prontos com regra própria implementada: **153**
- Pendentes: **7**

`Prontos só com os dados` assume que o catálogo descreve o golpe por inteiro; golpes com regra escondida (funções do Showdown) só são detectados pela lista manual.

## Pendências por motivo

- campo `basePowerCallback` (4): Fire Pledge, Grass Pledge, Tera Blast, Water Pledge
- campo `hasSheerForceBoost` (1): Order Up
- campo `smartTarget` (1): Dragon Darts
- regra própria (lista manual) (1): Tera Starstorm
