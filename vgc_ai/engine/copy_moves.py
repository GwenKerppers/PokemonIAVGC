"""Golpes que copiam algo do alvo: Mimic, Sketch, Transform, Reflect Type.

As mudanças são desfeitas ao sair de campo por `Battle.revert_forms` (Sketch é permanente).
"""
from vgc_ai.engine.special_moves import MoveHandler, special_move


def _last_move_of(battle, target):
    """Objeto Move do último golpe usado por `target` (ou None)."""
    mid = target.last_move
    if not mid:
        return None
    found = next((m for m in target.moves if m.id == mid), None)
    return found or battle.catalog_moves.get(mid)


def _replace_slot(battle, attacker, slot_id, new_move, permanent):
    ids = [m.id for m in attacker.moves]
    if slot_id not in ids:
        return False
    idx = ids.index(slot_id)
    new = new_move.copy()
    if permanent:
        attacker.moves[idx] = new
        if attacker.base_moves is not None:
            attacker.base_moves[idx] = new
    else:
        if attacker.base_moves is None:
            attacker.base_moves = list(attacker.moves)
        attacker.moves = list(attacker.moves)
        attacker.moves[idx] = new
    attacker.pp[new.id] = new.pp
    return True


@special_move("Mimic")
class Mimic(MoveHandler):
    """Troca o slot do Mimic pelo último golpe do alvo, até o Pokémon sair de campo."""
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        if attacker.transform_backup:
            return False
        last = _last_move_of(battle, target)
        if last is None or last.flags.get("failmimic") or last.id in [m.id for m in attacker.moves]:
            return False
        if not _replace_slot(battle, attacker, "mimic", last, permanent=False):
            return False
        battle.log(f"{attacker.name} copiou {last.name}.")
        return True


@special_move("Sketch")
class Sketch(MoveHandler):
    """Aprende para sempre o último golpe do alvo no lugar do Sketch."""
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        if attacker.transform_backup:
            return False
        last = _last_move_of(battle, target)
        if last is None or last.flags.get("nosketch") or last.id in [m.id for m in attacker.moves]:
            return False
        if not _replace_slot(battle, attacker, "sketch", last, permanent=True):
            return False
        battle.log(f"{attacker.name} desenhou {last.name}.")
        return True


@special_move("Transform")
class Transform(MoveHandler):
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        return battle.transform_into(attacker, target)


@special_move("Reflect Type")
class ReflectType(MoveHandler):
    skip_generic = True

    def on_hit(self, battle, attacker, target, move):
        species = attacker.species.lower()
        if species.startswith(("arceus", "silvally")):
            return False
        types = [t for t in target.current_types() if t != "???"]
        if not types or not battle.set_types(attacker, types):
            return False
        battle.log(f"{attacker.name} virou do tipo {'/'.join(types)}.")
        return True
