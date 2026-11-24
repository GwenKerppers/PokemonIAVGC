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
| `engine/item_coverage.py`, `scripts/items_report.py` | relatório `docs/ITEMS_COVERAGE.md` (gerado) |

## Como funciona
- `Battle.run_event` agora tem uma **fase de itens** (depois das abilities e antes das condições). `ctx.holder` é o dono do item.
- `battle.item_of(p)` devolve o item **ativo** (None se vazio, desconhecido ou ignorado). `battle.has_item(p, "id")` é o atalho; **use sempre isso em vez de `p.item == ...`**, porque respeita Embargo, Magic Room e Klutz (`ignoring_item`).
- **Klutz**: flag `ignores_item=True` na ability. Itens com `ignore_klutz=True` (Iron Ball, Macho Brace) continuam valendo.
- `battle.use_item(p)`: gasta um consumível (executa `item.on_use(battle, p)`, depois zera `p.item` e guarda em `p.last_item`).
- `battle.eat_item(p)`: berries. Executa `on_eat(battle, p)`, respeita o evento `try_eat_item` (**Unnerve/As One** bloqueiam) e dispara `eat_item`.
- `battle.take_item(p)` / `set_item(p, id)`: para Knock Off, Trick etc. (golpes ainda pendentes). Tirar o item **não** conta como usar (`last_item` não muda).
- **`update`**: evento de "reavalie seus gatilhos de estado" (berries de HP, Lum, abilities como Protosynthesis). É chamado por `battle.update_all()` **depois de cada golpe, no fim do turno e ao entrar em campo**, como o `onUpdate` do Showdown. Itens/abilities que reagem a estado usam `on_update`.
- Novos eventos: `update`, `eat_item`, `use_item` (void); `try_eat_item`, `modify_terrain_duration`, `modify_side_duration` (relay). `after_move` agora traz `ctx.damage` (dano total) e `ctx.hits` (lista de `HitResult`).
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
- **105 itens** implementados (103 completos, 2 com pendência: Ability Shield e Booster Energy). `items.json` **não está no catálogo**: rode `python scripts/build_catalog.py` (internet) para o relatório listar o que falta.
- Ainda não implementados (próximos lotes): Eject Button, Eject Pack, Red Card, Throat Spray, Room Service, Mental Herb, White Herb, Power Herb, Mirror Herb, Loaded Dice, Punching Glove, Grip Claw, Binding Band, Eviolite (precisa saber se o Pokémon evolui), Metronome (item), berries de cura por fração (Figy...; dependem de natureza), Starf, Leppa, berries de status (Cheri...), Custap, Enigma, Jaboca/Rowap, Adamant/Lustrous/Griseous Orb, Plates em Judgment/Multi-Attack, Memory/Drive/Mask de Ogerpon, Berry Juice.
- Golpes que dependem de itens e já podem ser feitos: Knock Off, Trick/Switcheroo, Fling, Bug Bite/Pluck, Recycle, Natural Gift. Abilities: Unburden, Pickup, Pickpocket, Magician, Sticky Hold, Symbiosis, Harvest, Cud Chew, Ripen, Gluttony, Cheek Pouch.
- Ability Shield só protege de Gastro Acid e Neutralizing Gas (não de Mold Breaker); bloquear troca/cópia de ability fica para quando Skill Swap/Mummy existirem. Conferir contra o Showdown quando houver internet.
- A rolagem de eventos entre item e ability do mesmo Pokémon segue a ordem "ability, item", sem o desempate por velocidade/subordem do Showdown.
