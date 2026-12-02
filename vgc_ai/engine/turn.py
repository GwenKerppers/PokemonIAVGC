"""Um turno completo: ordem das ações, trocas, execução e fim de turno."""
import random
from dataclasses import dataclass, field

from vgc_ai.engine.executor import run_move
from vgc_ai.engine.special_moves import SPECIAL_MOVES


# voláteis que o Baton Pass passa ao reserva
BATON_VOLATILES = {"focusenergy", "dragoncheer", "aquaring", "ingrain", "lockon", "substitute",
                   "magnetrise", "powertrick", "healblock", "gastroacid"}


@dataclass
class Action:
    kind: str                       # "move" | "switch"
    pokemon: object
    move: object = None
    target: object = None           # alvo escolhido (opcional)
    switch_to: object = None        # reserva que entra (kind == "switch")
    terastallize: bool = False      # terastalizar antes de agir (kind == "move")
    mega: bool = False              # fazer a Mega Evolução antes de agir (kind == "move")


@dataclass
class TurnResult:
    results: list = field(default_factory=list)        # (Action, MoveResult | None)
    needs_switch: list = field(default_factory=list)   # (índice do lado, slot) sem Pokémon em campo
    winner: object = None                              # 0, 1, -1 (empate) ou None


def action_speed(battle, p):
    speed = min(battle.get_stat(p, "spe"), 10000)
    if "trickroom" in battle.pseudo_weather:
        speed = 10000 - speed
    return speed


def order_actions(battle, actions):
    """Trocas primeiro; depois prioridade do golpe (com ajuste fino), velocidade e sorteio."""
    keyed = []
    for a in actions:
        p = a.pokemon
        if a.kind == "switch":
            order, prio = 1, 0.0
        else:
            m = battle.prepare_move(p, a.move)              # cópia: não suja o golpe do catálogo
            prio = battle.get_priority(p, m) + battle.get_fractional_priority(p, m)
            order = 2
        key = (order, -prio, -action_speed(battle, p), battle.rng.randrange(1_000_000))
        keyed.append((key, a))
    keyed.sort(key=lambda kv: kv[0])
    return [a for _, a in keyed]


def _first_available(battle, p):
    options = battle.available_switches(p.side)
    return options[0] if options else None


def run_turn(battle, actions, choose_replacement=None):
    """Executa um turno. `actions`: uma Action por Pokémon em campo que vai agir.

    `choose_replacement(battle, pokemon)` escolhe quem entra após U-turn e semelhantes
    (padrão: o primeiro reserva disponível).
    """
    choose = choose_replacement or _first_available
    battle.begin_turn()
    battle.current_actions = {a.pokemon: a for a in actions}
    battle.turn_pending = {a.pokemon for a in actions if a.kind == "move"}
    for a in actions:
        if a.kind == "move":
            h = SPECIAL_MOVES.get(a.move.id)
            if h is not None and hasattr(h, "before_turn"):
                h.before_turn(battle, a.pokemon, a.move)

    battle.turn_queue = order_actions(battle, actions)
    result = TurnResult()
    tera_done = False
    i = 0
    while i < len(battle.turn_queue):
        battle.turn_index = i
        act = battle.turn_queue[i]
        i += 1
        p = act.pokemon
        battle.turn_pending.discard(p)
        if p.fainted or p not in battle.active_pokemon():
            continue
        if "commanding" in p.volatiles:                 # Tatsugiri dentro do Dondozo não age
            continue
        if act.kind == "switch":
            if act.switch_to is not None and not act.switch_to.fainted and battle.can_switch(p):
                battle.switch_out(p, replacement=act.switch_to)
            result.results.append((act, None))
            continue
        if not tera_done:                              # depois das trocas e antes do 1º golpe: Mega, depois Tera
            tera_done = True
            _mega_evolve_actions(battle, actions)
            _terastallize_actions(battle, actions)
        move = act.move
        forced = battle.forced_move(p)
        if forced:
            move = next((m for m in p.moves if m.id == forced), move)
        res = run_move(battle, p, move, act.target)
        result.results.append((act, res))
        _after_move_switches(battle, p, res, choose)
        if battle.winner() is not None:
            break

    battle.end_of_turn()
    for si, side in enumerate(battle.sides):
        for slot, pk in enumerate(side.active):
            if (pk is None or pk.fainted) and battle.available_switches(side):
                result.needs_switch.append((si, slot))
    result.winner = battle.winner()
    battle.current_actions, battle.turn_pending, battle.turn_queue = {}, set(), []
    return result


def _mega_evolve_actions(battle, actions):
    """Mega Evolução de quem pediu, por velocidade (Trick Room inverte; empate sorteado), uma por lado.
    No Gen 9 a ordem dos golpes NÃO é recalculada com a velocidade da Mega (só no Gen 7)."""
    wanting = [a.pokemon for a in actions if a.kind == "move" and a.mega]
    if len(wanting) > 1:
        wanting.sort(key=lambda q: (-action_speed(battle, q), battle.rng.randrange(1_000_000)))
    for p in wanting:
        if not p.fainted and p in battle.active_pokemon():
            battle.mega_evolve(p)


def _terastallize_actions(battle, actions):
    """Terastaliza, em ordem de Speed, quem pediu (uma vez por lado e por batalha)."""
    wanting = [a.pokemon for a in actions if a.kind == "move" and a.terastallize]
    for p in sorted(wanting, key=lambda q: -battle.get_stat(q, "spe")):
        if not p.fainted and p in battle.active_pokemon():
            battle.terastallize(p)


def _after_move_switches(battle, p, res, choose):
    """U-turn/Volt Switch (usuário sai) e Roar/Dragon Tail (alvo é arrastado)."""
    if res.self_switch and not p.fainted:
        repl = choose(battle, p)
        if repl is not None:
            carry = None
            if res.self_switch == "copyvolatile":
                carry = {"boosts": dict(p.boosts),
                         "volatiles": {v: dict(s) for v, s in p.volatiles.items() if v in BATON_VOLATILES}}
            elif p.pending_carry is not None:
                carry, p.pending_carry = p.pending_carry, None
            battle.switch_out(p, replacement=repl, carry=carry)
    for t in res.force_switch:
        if t.fainted or not battle.can_drag_out(t):
            continue
        options = battle.available_switches(t.side)
        if options:
            battle.switch_out(t, replacement=battle.rng.choice(options))
    pending, battle.pending_switches = battle.pending_switches, []
    for q, kind in pending:                       # Eject Button/Pack (escolhe) e Red Card (arrasta)
        if q.fainted or q not in battle.active_pokemon():
            continue
        if kind == "drag":
            options = battle.available_switches(q.side)
            if options and battle.can_drag_out(q):
                battle.switch_out(q, replacement=battle.rng.choice(options))
        else:
            repl = choose(battle, q)
            if repl is not None:
                battle.switch_out(q, replacement=repl)


def turn_reorder(battle, target, where):
    """After You (`next`) e Quash (`last`): muda a ordem das ações que ainda não rodaram."""
    q = battle.turn_queue
    idx = next((i for i, a in enumerate(q)
                if a.pokemon is target and a.kind == "move" and i > battle.turn_index), None)
    if idx is None:
        return False
    act = q.pop(idx)
    if where == "next":
        q.insert(battle.turn_index + 1, act)
    else:
        q.append(act)
    return True
