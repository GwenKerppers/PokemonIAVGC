"""Reflexo de golpes de status (Magic Coat e Magic Bounce)."""


def reflect_status(battle, holder, attacker, move):
    """Reflete o golpe de volta a quem o usou. True se refletiu."""
    if attacker is holder or move.category != "Status" or move.has_bounced \
            or not move.flags.get("reflectable"):
        return False
    from vgc_ai.engine.executor import use_move          # import tardio: evita ciclo
    bounced = move.copy()
    bounced.has_bounced = True
    bounced.prankster_boosted = False
    battle.log(f"{holder.name} refletiu {move.name}!")
    use_move(battle, holder, bounced, chosen_target=attacker, deduct_pp=False)
    return True
