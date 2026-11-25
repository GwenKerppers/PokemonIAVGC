"""Golpes que dependem de itens: Knock Off, Trick, Thief, Bug Bite, Fling, Recycle, Belch...

Registrados com @special_move (ver special_moves.py para os ganchos). Os itens em si ficam em
`engine/items/`; aqui só mora a regra do golpe. Usa as primitivas do Battle: `can_take_item`,
`steal_item`, `set_item`, `eat_stolen_berry`, `consume_item`.
"""
from vgc_ai.engine.conditions import ConditionBase, condition
from vgc_ai.engine.modifiers import modify
from vgc_ai.engine.registry import ITEMS
from vgc_ai.engine.special_moves import MoveHandler, special_move

_MENTAL_VOLATILES = ("attract", "taunt", "torment", "encore", "disable", "healblock")


@special_move("Knock Off")
class KnockOff(MoveHandler):
    """+50% de poder se o alvo tem um item que pode ser tirado; o item é removido depois do dano."""

    def base_power(self, battle, attacker, target, move):
        if battle.can_take_item(target, attacker, move):
            return modify(move.base_power, 6144, 4096)
        return move.base_power

    def on_hit(self, battle, attacker, target, move):
        if attacker.fainted or not target.item:
            return
        item = battle.steal_item(target, attacker, move)
        if item:
            battle.log(f"{attacker.name} derrubou {item} de {target.name}.")


@special_move("Trick", "Switcheroo")
class Trick(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        return bool(targets)

    def on_hit(self, battle, attacker, target, move):
        mine, yours = attacker.item, target.item
        if not mine and not yours:
            return False
        if mine and not battle.item_removable(attacker):
            return False
        if yours and not battle.can_take_item(target, attacker, move):
            return False
        battle.set_item(attacker, yours)
        battle.set_item(target, mine)
        battle.log(f"{attacker.name} trocou de item com {target.name}.")
        return True


@special_move("Thief", "Covet")
class Thief(MoveHandler):
    def on_hit(self, battle, attacker, target, move):
        if attacker.fainted or attacker.item or "gem" in attacker.volatiles:
            return
        item = battle.steal_item(target, attacker, move)
        if item:
            battle.set_item(attacker, item)
            battle.log(f"{attacker.name} roubou {item} de {target.name}.")


@special_move("Bug Bite", "Pluck")
class BugBite(MoveHandler):
    """Rouba e come a berry do alvo na hora (só o efeito da berry, sem Unnerve)."""

    def on_hit(self, battle, attacker, target, move):
        it = ITEMS.get(target.item)
        if attacker.fainted or it is None or not it.is_berry:
            return
        berry = battle.steal_item(target, attacker, move)
        if berry:
            battle.eat_stolen_berry(attacker, berry, by=move.id)


@special_move("Incinerate")
class Incinerate(MoveHandler):
    """Queima berries (e gems) do alvo."""

    def on_hit(self, battle, attacker, target, move):
        it = ITEMS.get(target.item)
        if it is None or not (it.is_berry or it.id.endswith("gem")):
            return
        item = battle.steal_item(target, attacker, move)
        if item:
            battle.log(f"{target.name} teve {item} queimado.")


@special_move("Recycle")
class Recycle(MoveHandler):
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        if attacker.item or not attacker.last_item:
            return False
        battle.set_item(attacker, attacker.last_item)
        battle.log(f"{attacker.name} reciclou {attacker.item}.")
        attacker.last_item = ""
        return True


@special_move("Poltergeist")
class Poltergeist(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        return any(t.item for t in targets)


@special_move("Stuff Cheeks")
class StuffCheeks(MoveHandler):
    skip_generic = True

    def on_try(self, battle, attacker, move, targets):
        it = ITEMS.get(attacker.item)
        return it is not None and it.is_berry

    def on_hit(self, battle, attacker, target, move):
        if not battle.boost(attacker, {"def": 2}, source=attacker, effect="stuffcheeks"):
            return False
        battle.eat_item(attacker, force=True)
        return True


@special_move("Teatime")
class Teatime(MoveHandler):
    skip_generic = True

    def on_hit_field(self, battle, attacker, move):
        results = [battle.eat_item(p) for p in battle.active_pokemon()]
        return any(results)


@special_move("Belch")
class Belch(MoveHandler):
    def on_try(self, battle, attacker, move, targets):
        return attacker.ate_berry


@condition("Fling")
class FlingUsed(ConditionBase):
    """Marca que o item do portador foi arremessado; é gasto no próximo `update`."""

    def start(self, battle, target, source, state, effect):
        state["turns"] = None
        return True

    def on_update(self, ctx):
        p = ctx.subject
        p.volatiles.pop("fling", None)
        ctx.battle.consume_item(p)


@special_move("Fling")
class Fling(MoveHandler):
    """Poder e efeito vêm do campo `fling` do catálogo de itens (`battle.catalog_items`).

    O item é gasto mesmo que o golpe erre ou seja bloqueado (condição `fling`).
    """

    @staticmethod
    def _data(battle, item_id):
        entry = battle.catalog_items.get(item_id) or {}
        return entry.get("fling")

    def on_try(self, battle, attacker, move, targets):
        item = attacker.item
        if not item or battle.ignoring_item(attacker) or not battle.item_removable(attacker):
            return False
        if not self._data(battle, item):
            return False
        attacker.volatiles["fling"] = {"turns": None, "source": attacker, "item": item}
        return True

    def base_power(self, battle, attacker, target, move):
        item = attacker.volatiles.get("fling", {}).get("item", attacker.item)
        return (self._data(battle, item) or {}).get("basePower", 0)

    def on_hit(self, battle, attacker, target, move):
        item = attacker.volatiles.get("fling", {}).get("item")
        data = self._data(battle, item) if item else None
        if not data or target.fainted:
            return
        it = ITEMS.get(item)
        if it is not None and it.is_berry:
            battle.eat_stolen_berry(target, item, by="fling")
        elif item == "whiteherb":
            for stat, v in target.boosts.items():
                if v < 0:
                    target.boosts[stat] = 0
        elif item == "mentalherb":
            for v in _MENTAL_VOLATILES:
                target.volatiles.pop(v, None)
        if data.get("status"):
            battle.set_status(target, data["status"], source=attacker, effect="fling", move=move)
        if data.get("volatileStatus"):
            battle.add_volatile(target, data["volatileStatus"], source=attacker, effect="fling", move=move)


_PLATE_TYPES = {
    "flameplate": "Fire", "splashplate": "Water", "zapplate": "Electric", "meadowplate": "Grass",
    "icicleplate": "Ice", "fistplate": "Fighting", "toxicplate": "Poison", "earthplate": "Ground",
    "skyplate": "Flying", "mindplate": "Psychic", "insectplate": "Bug", "stoneplate": "Rock",
    "spookyplate": "Ghost", "dracoplate": "Dragon", "dreadplate": "Dark", "ironplate": "Steel",
    "pixieplate": "Fairy",
}


@special_move("Judgment")
class Judgment(MoveHandler):
    """O tipo vem da Plate que o usuário segura (se o item funciona)."""

    def on_modify_move(self, battle, attacker, move):
        it = battle.item_of(attacker)
        if it is not None and it.id in _PLATE_TYPES:
            move.type = _PLATE_TYPES[it.id]
