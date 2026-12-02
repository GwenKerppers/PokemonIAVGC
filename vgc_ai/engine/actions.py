"""Ações legais de um Pokémon no turno: golpes (com PP, sem trava) e alvos, trocas e Tera.

`legal_actions` devolve `Action`s prontas para `turn.run_turn`; a IA (ou o fuzz) escolhe uma por
Pokémon em campo. Só motor.
"""
from vgc_ai.engine.move import Move
from vgc_ai.engine.turn import Action

STRUGGLE = {
    "id": "struggle", "name": "Struggle", "type": "Normal", "category": "Physical", "base_power": 50,
    "accuracy": True, "target": "randomNormal", "pp": 1, "struggle_recoil": True,
    "flags": {"contact": 1, "protect": 1},
}

# alvos que o jogador escolhe em duplas; os demais não pedem escolha
_NEEDS_FOE_OR_ALLY = ("normal", "any")
_NEEDS_FOE = ("adjacentFoe",)


def struggle_move(battle=None):
    """O golpe Struggle (do catálogo, se carregado)."""
    catalog_moves = getattr(battle, "catalog_moves", None) or {}
    found = catalog_moves.get("struggle")
    return found.copy() if found is not None else Move(**STRUGGLE)


def pp_left(p, move):
    """PP restante (o dicionário `p.pp` só existe depois do primeiro golpe)."""
    return p.pp.get(move.id, move.pp) if p.pp else move.pp


def usable_moves(battle, p):
    """Golpes escolhíveis: com PP e sem Choice lock/Taunt/Disable...; Struggle se não sobrar nenhum."""
    moves = [m for m in p.moves if pp_left(p, m) > 0 and not battle.is_move_disabled(p, m)]
    return moves or [struggle_move(battle)]


def move_targets(battle, p, move):
    """Alvos que o jogador pode escolher para `move`; [None] quando o golpe não pede escolha."""
    foes = [q for q in battle.foes(p) if not q.fainted]
    allies = [q for q in battle.allies(p) if not q.fainted]
    t = move.target
    if t in _NEEDS_FOE_OR_ALLY:
        choices = foes + allies
    elif t in _NEEDS_FOE:
        choices = foes
    elif t == "adjacentAlly":
        choices = allies
    elif t == "adjacentAllyOrSelf":
        choices = allies + [p]
    else:
        return [None]
    return choices or [None]


def _forced_move(battle, p):
    mid = battle.forced_move(p)
    if not mid:
        return None
    return next((m for m in p.moves if m.id == mid), None) or (battle.catalog_moves or {}).get(mid) \
        or (p.moves[0] if p.moves else struggle_move(battle))


def legal_actions(battle, p, *, include_tera=True, include_mega=True, taken_switches=(), mega_taken=False):
    """Todas as ações que `p` pode escolher agora.

    `taken_switches`: reservas que o parceiro já vai trocar (em duplas dois Pokémon não entram
    no mesmo lugar). `mega_taken`: um aliado já vai fazer a Mega Evolução neste turno (só uma por lado).
    Pokémon com golpe obrigatório (Outrage, carga de 2 turnos, Encore) só têm
    essa ação e não podem trocar.
    """
    can_tera = include_tera and battle.can_terastallize(p)
    can_mega = include_mega and not mega_taken and battle.can_mega_evolve(p)
    forced = _forced_move(battle, p)
    moves = [forced] if forced is not None else usable_moves(battle, p)
    actions = []
    for m in moves:
        for target in ([None] if forced is not None else move_targets(battle, p, m)):
            actions.append(Action("move", p, move=m, target=target))
            if can_tera:
                actions.append(Action("move", p, move=m, target=target, terastallize=True))
            if can_mega:
                actions.append(Action("move", p, move=m, target=target, mega=True))
    if forced is None and battle.can_switch(p):
        taken = {id(q) for q in taken_switches}
        for r in battle.available_switches(p.side):
            if id(r) not in taken:
                actions.append(Action("switch", p, switch_to=r))
    return actions


def legal_replacements(battle, side):
    """Reservas que podem entrar no lugar de um Pokémon desmaiado."""
    return battle.available_switches(side)
