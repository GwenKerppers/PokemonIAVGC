"""Políticas: quem decide as ações de um lado. `Policy` é a interface; `RandomPolicy` e
`HeuristicPolicy` não precisam de TensorFlow nem de internet."""
import random

from vgc_ai.engine.actions import legal_actions
from vgc_ai.engine.stats import BATTLE_STATS  # noqa: F401  (documenta de onde vêm os stats)


class Policy:
    """Interface mínima. Uma política atende um lado da batalha."""

    name = "policy"

    def select_team(self, team, size):
        """Escolhe quais Pokémon levar (VGC: 6 apresentados, 4 levados). Padrão: os primeiros."""
        return list(team[:size])

    def choose_actions(self, battle, side_index):
        """Uma `Action` por Pokémon em campo do lado `side_index`."""
        raise NotImplementedError

    def choose_replacement(self, battle, side_index, slot, options):
        """Quem entra no lugar de um Pokémon desmaiado (ou que saiu por U-turn)."""
        return options[0]


def _side_actions(battle, side, pick):
    """Monta as ações do lado chamando `pick(pokemon, options, taken)` para cada Pokémon."""
    actions, taken = [], []
    for p in side.active:
        if p is None or p.fainted or not p.moves:
            continue
        options = legal_actions(battle, p, taken_switches=taken)
        choice = pick(p, options, taken)
        if choice.kind == "switch":
            taken.append(choice.switch_to)
        actions.append(choice)
    return actions


class RandomPolicy(Policy):
    name = "random"

    def __init__(self, rng=None, tera_chance=0.15, switch_chance=0.1):
        self.rng = rng or random.Random()
        self.tera_chance, self.switch_chance = tera_chance, switch_chance

    def select_team(self, team, size):
        return self.rng.sample(list(team), min(size, len(team)))

    def choose_actions(self, battle, side_index):
        def pick(p, options, taken):
            switches = [a for a in options if a.kind == "switch"]
            plain = [a for a in options if a.kind == "move" and not a.terastallize]
            tera = [a for a in options if a.kind == "move" and a.terastallize]
            if switches and self.rng.random() < self.switch_chance:
                return self.rng.choice(switches)
            if tera and self.rng.random() < self.tera_chance:
                return self.rng.choice(tera)
            return self.rng.choice(plain)
        return _side_actions(battle, battle.sides[side_index], pick)

    def choose_replacement(self, battle, side_index, slot, options):
        return self.rng.choice(options)


# ----------------------------------------------------------------------- heurística
def expected_damage_fraction(battle, attacker, defender, move):
    """Fração do HP máximo do alvo que o golpe tira em média (sem rolar dados e sem efeitos).

    Fórmula do dano com STAB, efetividade, estágios (via `get_stat`), precisão e Tera; ignora
    clima, itens de dano, abilities e críticos. Serve só para comparar golpes.
    """
    if move.category == "Status" or defender.fainted:
        return 0.0
    bp = move.base_power or 60                        # golpes de poder variável: valor médio
    if move.damage_fixed:
        dmg = attacker.level if move.damage_fixed == "level" else int(move.damage_fixed)
    elif move.ohko:
        dmg = defender.hp * 0.3
    else:
        if move.category == "Physical":
            atk = battle.get_stat(attacker, "atk")
            dfn = battle.get_stat(defender, "def")
        else:
            atk = battle.get_stat(attacker, "spa")
            dfn = battle.get_stat(defender, "spd")
        if move.override_defensive_stat:
            dfn = battle.get_stat(defender, move.override_defensive_stat)
        level = attacker.level
        base = ((2 * level // 5 + 2) * bp * atk // max(1, dfn)) // 50 + 2
        dmg = base * battle.get_stab(attacker, move) * battle.type_effectiveness(
            move.type, defender, attacker, move) * 0.925        # rolagem média (85..100)
    dmg = min(dmg, defender.hp)
    accuracy = 1.0 if move.accuracy is True else (move.accuracy or 100) / 100
    return dmg / defender.max_hp * accuracy


def _target_list(battle, attacker, move, chosen):
    from vgc_ai.engine.executor import resolve_targets
    try:
        return resolve_targets(battle, attacker, move, chosen)
    except Exception:                                  # nunca deixar a avaliação derrubar a partida
        return [chosen] if chosen is not None else battle.foes(attacker)[:1]


def score_move(battle, p, action):
    """Nota de uma ação de golpe: dano causado menos dano ao aliado, bônus por nocautear."""
    move = action.move
    targets = _target_list(battle, p, move, action.target)
    if move.category != "Status":
        score = 0.0
        for t in targets:
            frac = expected_damage_fraction(battle, p, t, move)
            if t.side is p.side and t is not p:
                score -= frac * 1.5                    # não bater no aliado
            elif t is not p:
                score += frac + (0.3 if frac * t.max_hp >= t.hp * 0.95 else 0.0)
        return score
    # golpes de status: valores pequenos e simples, só para não ficarem paralisados
    hp_frac = p.hp / p.max_hp
    if move.heal:
        return 0.55 if hp_frac < 0.5 else (0.0 if p.hp >= p.max_hp else 0.1)
    if move.boosts and (move.target == "self" or move.self_boost) and sum(p.boosts.values()) < 2:
        return 0.3
    if move.status and targets and all(not t.status for t in targets if t.side is not p.side):
        return 0.3
    if move.weather or move.terrain or move.side_condition:
        return 0.2
    return 0.02


class HeuristicPolicy(Policy):
    """Escolhe o golpe com mais dano esperado (e nocautes); troca só se estiver sem opção boa."""

    name = "heuristic"

    def __init__(self, tera=True, switch_threshold=0.04):
        self.tera = tera
        self.switch_threshold = switch_threshold

    def choose_actions(self, battle, side_index):
        def pick(p, options, taken):
            moves = [a for a in options if a.kind == "move" and not a.terastallize]
            scored = [(score_move(battle, p, a), -i, a) for i, a in enumerate(moves)]
            best_score, _, best = max(scored, key=lambda x: (x[0], x[1]))
            switches = [a for a in options if a.kind == "switch"]
            if switches and best_score < self.switch_threshold:
                return self._best_switch(battle, p, switches)
            if self.tera and best.move.type == (p.tera_type or "") and best.move.category != "Status":
                tera = [a for a in options if a.terastallize and a.move is best.move and a.target is best.target]
                if tera:
                    return tera[0]
            return best
        return _side_actions(battle, battle.sides[side_index], pick)

    def _best_switch(self, battle, p, switches):
        foes = [f for f in battle.foes(p) if not f.fainted]

        def value(action):
            r = action.switch_to
            return max((expected_damage_fraction(battle, r, f, m) for f in foes for m in r.moves), default=0.0)
        return max(switches, key=value)

    def choose_replacement(self, battle, side_index, slot, options):
        foes = [f for f in battle.sides[1 - side_index].active if f is not None and not f.fainted]

        def value(r):
            return max((expected_damage_fraction(battle, r, f, m) for f in foes for m in r.moves), default=0.0)
        return max(options, key=value)


POLICIES = {"random": RandomPolicy, "heuristic": HeuristicPolicy}


def make_policy(name, rng=None):
    """Cria uma política pelo nome ("random", "heuristic")."""
    if name not in POLICIES:
        raise ValueError(f"Política desconhecida: {name}. Opções: {', '.join(sorted(POLICIES))}")
    cls = POLICIES[name]
    return cls(rng) if cls is RandomPolicy else cls()
