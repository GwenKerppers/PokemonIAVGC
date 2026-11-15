# Cobertura de golpes

Gerado por `python scripts/moves_report.py`. Não edite à mão.

- Golpes no catálogo (Gen 9): **685**
- Prontos só com os dados: **522**
- Prontos com regra própria implementada: **87**
- Pendentes: **76**

`Prontos só com os dados` assume que o catálogo descreve o golpe por inteiro; golpes com regra escondida (funções do Showdown) só são detectados pela lista manual.

## Pendências por motivo

- regra própria (lista manual) (37): Baton Pass, Chilly Reception, Court Change, Destiny Bond, Doom Desire, Follow Me, Freeze Shock, Future Sight, Gastro Acid, Helping Hand, Ice Burn, Imprison, Instruct, Judgment, Knock Off...
- campo `condition` sem condição conhecida (11): Ally Switch, Bounce, Dig, Dive, Fling, Fly, Lock-On, Perish Song, Phantom Force, Shadow Force, Throat Chop
- campo `basePowerCallback` (7): Beat Up, Fire Pledge, Grass Pledge, Spit Up, Tera Blast, Water Pledge, Water Shuriken
- campo `slotCondition` (4): Healing Wish, Lunar Dance, Revival Blessing, Wish
- campo `callsMove` (3): Copycat, Metronome, Sleep Talk
- campo `hasSheerForceBoost` (2): Electro Shot, Order Up
- campo `onDamagePriority` (1): False Swipe
- campo `smartTarget` (1): Dragon Darts
- condição `curse` (1): Curse
- condição `glaiverush` (1): Glaive Rush
- condição `healingwish` (1): Healing Wish
- condição `lunardance` (1): Lunar Dance
- condição `magicroom` (1): Magic Room
- condição `powertrick` (1): Power Trick
- condição `revivalblessing` (1): Revival Blessing
- condição `sparklingaria` (1): Sparkling Aria
- condição `stockpile` (1): Stockpile
- condição `syrupbomb` (1): Syrup Bomb
- condição `tarshot` (1): Tar Shot
- condição `uproar` (1): Uproar
- condição `wish` (1): Wish
- condição `wonderroom` (1): Wonder Room
