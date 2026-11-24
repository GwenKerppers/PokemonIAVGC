# Parte 8 — Itens

## O que é
Itens segurados (Choice, Leftovers, Life Orb, berries, Focus Sash...). Cada item é uma classe com os **mesmos ganchos `on_<evento>`** das abilities, registrada com `@item("Nome")`. Ficam em `vgc_ai/engine/items/`.

## Arquivos
| Arquivo | Itens |
|---|---|
| `items/power.py` | boosters de tipo (Charcoal, Plates, Incenses...), Muscle Band, Wise Glasses, Life Orb, Expert Belt, Scope Lens, Razor Claw, Wide Lens, Zoom Lens, Bright Powder, Quick Claw |
| `items/choice.py` | Choice Band/Specs/Scarf (+ volátil `choicelock`), Assault Vest |
| `items/recovery.py` | Leftovers, Black Sludge, Shell Bell, Focus Sash, Focus Band |
| `items/berries.py` | Sitrus, Oran, Lum, 18 berries de resistência (Occa...Chilan), berries de emergência (Liechi, Ganlon, Salac, Petaya, Apicot) |
| `items/defense.py` | Rocky Helmet, Weakness Policy, Air Balloon, Covert Cloak, Clear Amulet, Safety Goggles, Ability Shield, Iron Ball, Macho Brace, Heavy-Duty Boots, Protective Pads, Shed Shell, Utility Umbrella |
| `items/field.py` | Damp/Heat/Smooth/Icy Rock, Terrain Extender, Light Clay |
| `items/misc.py` | Booster Energy (o efeito está nas abilities Protosynthesis/Quark Drive) |
| `items/status.py` | berries de status (Cheri, Chesto, Pecha, Rawst, Aspear, Persim), Mental Herb, White Herb, Power Herb, Toxic Orb, Flame Orb, Sticky Barb |
| `items/triggers.py` | itens de um uso que reagem a golpe/estágio/campo: Absorb Bulb, Luminous Moss, Cell Battery, Snowball, Kee/Maranga, Jaboca/Rowap, Enigma, Seeds de terreno, Room Service, Throat Spray, Adrenaline Orb, Blunder Policy, Eject Button, Eject Pack, Red Card |
| `items/power.py` (2º lote) | King's Rock, Razor Fang, Lagging Tail, Float Stone, Punching Glove, itens Power (velocidade pela metade), Loaded Dice, Normal Gem |
| `items/berries.py` (2º lote) | Starf, Lansat, Custap, Micle, Leppa; berries de emergência passam a respeitar Gluttony |
| `items/recovery.py` (2º lote) | Big Root |
| `engine/item_coverage.py`, `scripts/items_report.py` | relatório `docs/ITEMS_COVERAGE.md` (gerado) |

## Como funciona
- `Battle.run_event` agora tem uma **fase de itens** (depois das abilities e antes das condições). `ctx.holder` é o dono do item.
- `battle.item_of(p)` devolve o item **ativo** (None se vazio, desconhecido ou ignorado). `battle.has_item(p, "id")` é o atalho; **use sempre isso em vez de `p.item == ...`**, porque respeita Embargo, Magic Room e Klutz (`ignoring_item`).
- **Klutz**: flag `ignores_item=True` na ability. Itens com `ignore_klutz=True` (Iron Ball, Macho Brace) continuam valendo.
- `battle.use_item(p)`: gasta um consumível (executa `item.on_use(battle, p)`, depois zera `p.item` e guarda em `p.last_item`).
- `battle.eat_item(p)`: berries. Executa `on_eat(battle, p)`, respeita o evento `try_eat_item` (**Unnerve/As One** bloqueiam) e dispara `eat_item`.
- `battle.take_item(p)` / `set_item(p, id)`: para Knock Off, Trick etc. (golpes ainda pendentes). Tirar o item **não** conta como usar (`last_item` não muda).
- **`update`**: evento de "reavalie seus gatilhos de estado" (berries de HP, Lum, abilities como Protosynthesis). É chamado por `battle.update_all()` **depois de cada golpe, no fim do turno e ao entrar em campo**, como o `onUpdate` do Showdown. Itens/abilities que reagem a estado usam `on_update`.
- **Trocas pedidas por item** (Eject Button, Eject Pack, Red Card): o item chama `battle.request_switch(p, "choose"|"drag")`; `turn._after_move_switches` executa o pedido ao fim do golpe (`choose` = o dono escolhe quem entra; `drag` = aleatório, respeita Suction Cups). Fora de `run_turn` o pedido fica pendente em `battle.pending_switches`.
- **Efeito no núcleo, item vazio**: Power Herb (`executor._power_herb`), Loaded Dice (`executor._hit_count`), Punching Glove sem contato (`Battle.makes_contact`), Iron Ball (chão), Heavy-Duty Boots, Protective Pads, Shed Shell, Utility Umbrella.
- Novos eventos: `update`, `miss`, `eat_item`, `use_item` (void); `try_eat_item`, `modify_terrain_duration`, `modify_side_duration` (relay). `after_move` agora traz `ctx.damage` (dano total) e `ctx.hits` (lista de `HitResult`).
- Estado do item: `p.item_state` (zerado ao perder o item) e `p.last_item`.

## Como adicionar
```python
@item("Sitrus Berry", is_berry=True)
class SitrusBerry(ItemBase):
    def on_update(self, ctx):
        p = ctx.subject
        if p.hp * 2 <= p.max_hp:
            ctx.battle.eat_item(p)

    def on_eat(self, battle, p):
        battle.heal(p, p.max_hp // 4, effect="sitrusberry")
```
Várias famílias usam fábricas (boosters de tipo, berries de resistência), por isso o número de `@item` no código é menor que o de itens registrados.

## Regras
- Escolha o arquivo pelo **tipo de efeito**.
- Dano/cura causados por item usam `effect_type="item"` (Magic Guard ignora, Heal Block etc. valem).
- Novo item ⇒ teste em `tests/test_items.py`; depois `python scripts/verify.py`.
- Efeito que depende de golpe/ability ainda inexistente ⇒ `pending="..."`.
- Item que não faz nada sozinho (efeito mora no núcleo) vira classe vazia com docstring dizendo onde está o efeito (ex.: Heavy-Duty Boots → `conditions._hazard_immune`).

## Verificar
```bash
python -m unittest tests.test_items
python scripts/items_report.py       # regenera docs/ITEMS_COVERAGE.md
python scripts/verify.py
```

## Estado e pendências
- **150 itens** registrados (148 completos, 2 com pendência: Ability Shield e Booster Energy). Itens que não existem na Gen 9 (Macho Brace, Incensos) foram removidos.
- O catálogo de itens vem de `items.js` (`build_catalog.py`). O relatório `docs/ITEMS_COVERAGE.md` separa: completos, com pendência, **sem efeito em batalha** (pedras de evolução, doces, berries de EV...), **faltando que dependem de outra peça** e **faltando a fazer**. Hoje não sobra nada em "a fazer".
- Dependem de outra peça (lista com o motivo em `engine/item_coverage.py::DEPENDS`):
  - espécie do Pokémon (`BattlePokemon.species`): Adamant/Lustrous/Griseous Orb e Crystal/Globe/Core, Legend Plate, Light Ball, Soul Dew, Eviolite, máscaras do Ogerpon, Rusted Sword/Shield;
  - natureza: Figy, Wiki, Mago, Aguav, Iapapa;
  - Metronome (contador de golpes), Ring Target (anular imunidades), Mirror Herb, Grip Claw, Binding Band (golpes de prender), Destiny Knot (Attract).
- Golpes que dependem de itens e já podem ser feitos: Knock Off, Trick/Switcheroo, Fling, Bug Bite/Pluck, Recycle, Natural Gift. Abilities: Unburden, Pickup, Pickpocket, Magician, Sticky Hold, Symbiosis, Harvest, Cud Chew, Ripen, Cheek Pouch (Gluttony já feita).
- Ability Shield só protege de Gastro Acid e Neutralizing Gas (não de Mold Breaker); bloquear troca/cópia de ability fica para quando Skill Swap/Mummy existirem. Conferir contra o Showdown quando houver internet.
- A ordem entre item e ability do mesmo Pokémon segue "ability, item", sem o desempate por velocidade/subordem do Showdown.
- Plates e Incensos só reforçam golpes do tipo; o efeito sobre Judgment/Multi-Attack depende da espécie do Arceus/Silvally.
