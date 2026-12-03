"""Ambiente de treino: o agente controla o lado 0 de uma batalha contra uma política do lado 1.

Interface estilo Gym, mas com **máscara de ações**: `reset()` e `step()` devolvem
`(obs, mask, ...)`. Uma "decisão" é a escolha de um Pokémon (em duplas, duas por turno, em ordem)
ou uma troca forçada depois de um desmaio (máscara só com trocas e `obs[ativo.presente] == 0`).

Recompensa: +1 por vitória, -1 por derrota, 0 por empate/turnos esgotados; mais `ko_bonus` por
adversário que desmaia e menos `ko_bonus` por Pokémon seu que desmaia (padrão 0,1). Opcional
(`hp_weight`, padrão 0): `hp_weight` x (HP que o adversário perdeu - HP que você perdeu), em fração
do HP total dos times, a cada turno (recompensa densa).
Limites: a troca por U-turn/Volt Switch do agente é escolhida pela heurística (não é decisão do
agente), e a segunda decisão do turno em duplas não vê a escolha da primeira.
"""
import random

from vgc_ai.bridge.policy import HeuristicPolicy, Policy, make_policy
from vgc_ai.engine import catalog
from vgc_ai.engine.battle import Battle
from vgc_ai.engine.actions import legal_actions
from vgc_ai.engine.observe import (ACTION_SIZE, OBS_SIZE, decode_action, encode_action, legal_mask, observe,
                                   replacement_mask)
from vgc_ai.engine.teams import battle_data, new_generator
from vgc_ai.engine.turn import run_turn

FORMATS = {"singles": 1, "doubles": 2}
_ZERO_OBS = [0.0] * OBS_SIZE
_ZERO_MASK = [0] * ACTION_SIZE


def _load_items():
    try:
        return catalog.load_items()
    except FileNotFoundError:
        return {}


class BattleEnv:
    def __init__(self, *, format="singles", opponent="random", bring=4, pool_size=6, max_turns=100,
                 ko_bonus=0.1, hp_weight=0.0, generator=None):
        if format not in FORMATS:
            raise ValueError(f"formato desconhecido: {format}")
        self.format = format
        self.opponent_spec = opponent
        self.bring, self.pool_size, self.max_turns = bring, pool_size, max_turns
        self.ko_bonus, self.hp_weight = ko_bonus, hp_weight
        self.generator = generator or new_generator(random.Random(0))
        self._rules, self._moves, items = battle_data(self.generator)
        self._items = items if items is not None else _load_items()
        self._fallback = HeuristicPolicy()
        self.battle = None
        self.done = True

    # --------------------------------------------------------------- ciclo
    def reset(self, seed=None):
        seed = 0 if seed is None else seed
        rng = random.Random(seed)
        self.generator.rng = rng
        pools = (self.generator.team(self.pool_size), self.generator.team(self.pool_size))
        self.opponent = self._make_opponent(random.Random(seed + 1))
        teams = (list(pools[0][:self.bring]), self.opponent.select_team(pools[1], self.bring))
        self.battle = Battle(teams[0], teams[1], active_count=FORMATS[self.format],
                             rng=random.Random(seed + 1000), rules=self._rules)
        self.battle.catalog_moves = self._moves
        self.battle.catalog_items = self._items
        self.battle.start()
        self.turns, self.done, self.winner = 0, False, None
        self._replacements = []
        self._foes_down = self._mine_down = 0
        self._foe_hp, self._own_hp = self._team_hp(1), self._team_hp(0)
        self._begin_turn()
        return self._observation()

    def _make_opponent(self, rng):
        spec = self.opponent_spec
        if isinstance(spec, Policy):
            return spec
        if callable(spec):
            return spec(rng)
        return make_policy(spec, rng)

    def _begin_turn(self):
        self.battle.begin_turn()
        side = self.battle.sides[0]
        self._pending = [p for p in side.active if p is not None and not p.fainted and p.moves]
        self._chosen, self._taken = [], []
        if not self._pending:                      # ninguém do agente pode agir: só joga o turno do outro lado
            self._pending = []

    # ----------------------------------------------------------- decisões
    def _decision(self):
        """("replace", Pokémon desmaiado, slot) ou ("action", Pokémon, None)."""
        if self._replacements:
            slot = self._replacements[0]
            return "replace", self.battle.sides[0].active[slot], slot
        return "action", self._pending[0], None

    def _observation(self):
        kind, p, _ = self._decision()
        obs = observe(self.battle, 0, p)
        if kind == "replace":
            mask, self._index_map = replacement_mask(self.battle, self.battle.sides[0])
        else:
            mask, self._index_map = legal_mask(self.battle, p, taken_switches=self._taken,
                                               mega_taken=any(a.mega for a in self._chosen))
        return obs, mask

    def expert_index(self, policy=None):
        """Índice que a heurística (ou outra `HeuristicPolicy`) escolheria na decisão atual."""
        policy = policy or self._fallback
        kind, p, slot = self._decision()
        if kind == "replace":
            options = self.battle.available_switches(self.battle.sides[0])
            chosen = policy.choose_replacement(self.battle, 0, slot, options)
            return next(i for i, q in self._index_map.items() if q is chosen)
        options = legal_actions(self.battle, p, taken_switches=self._taken, mega_taken=any(a.mega for a in self._chosen))
        return encode_action(self.battle, p, policy.choose_for(self.battle, p, options))

    @property
    def decision_kind(self):
        return self._decision()[0] if not self.done else None

    # -------------------------------------------------------------- passo
    def step(self, index):
        if self.done:
            raise RuntimeError("episódio terminado: chame reset()")
        if index not in self._index_map:
            raise ValueError(f"ação ilegal: {index}")
        kind, p, slot = self._decision()
        if kind == "replace":
            self.battle.replace_fainted(self.battle.sides[0], slot, self._index_map[index])
            return self._settle()
        action = decode_action(self._index_map, index)
        if action.kind == "switch":
            self._taken.append(action.switch_to)
        self._chosen.append(action)
        self._pending.pop(0)
        if self._pending:
            return self._next(0.0, {})
        return self._play_turn()

    def _play_turn(self):
        b = self.battle

        def choose_replacement(bt, pokemon):
            si = 0 if pokemon.side is bt.sides[0] else 1
            options = bt.available_switches(bt.sides[si])
            if not options:
                return None
            slot = bt.sides[si].active.index(pokemon) if pokemon in bt.sides[si].active else 0
            policy = self._fallback if si == 0 else self.opponent
            return policy.choose_replacement(bt, si, slot, options)

        actions = list(self._chosen) + self.opponent.choose_actions(b, 1)
        result = run_turn(b, actions, choose_replacement=choose_replacement)
        self.turns += 1
        return self._settle(result.winner)

    # ----------------------------------------------------------- liquidação
    def _ko_reward(self):
        b = self.battle
        foes = sum(1 for q in b.sides[1].team if q.fainted)
        mine = sum(1 for q in b.sides[0].team if q.fainted)
        reward = self.ko_bonus * ((foes - self._foes_down) - (mine - self._mine_down))
        self._foes_down, self._mine_down = foes, mine
        if self.hp_weight:
            foe_hp, own_hp = self._team_hp(1), self._team_hp(0)
            reward += self.hp_weight * ((self._foe_hp - foe_hp) - (self._own_hp - own_hp))
            self._foe_hp, self._own_hp = foe_hp, own_hp
        return reward

    def _team_hp(self, si):
        """HP total do time como fração do tamanho do time (0..1)."""
        team = self.battle.sides[si].team
        return sum(q.hp / q.max_hp for q in team) / len(team)

    def _vacant(self, si):
        b = self.battle
        side = b.sides[si]
        n_options = len(b.available_switches(side))
        slots = [i for i, cur in enumerate(side.active) if cur is None or cur.fainted]
        return slots[:n_options]

    def _settle(self, winner=None):
        """Depois de um turno ou de uma troca: KOs, vitória, trocas do adversário (imediatas, e
        podem derrubar quem entra por hazards) e trocas do agente (viram decisões)."""
        b = self.battle
        reward, info = 0.0, {"turns": self.turns}
        for _ in range(12):
            reward += self._ko_reward()
            winner = winner if winner is not None else b.winner()
            if winner is not None:
                self.done, self.winner = True, winner
                reward += {0: 1.0, 1: -1.0}.get(winner, 0.0)
                info["winner"] = winner
                return list(_ZERO_OBS), list(_ZERO_MASK), reward, True, info
            slots = self._vacant(1)
            if not slots:
                break
            options = b.available_switches(b.sides[1])
            b.replace_fainted(b.sides[1], slots[0], self.opponent.choose_replacement(b, 1, slots[0], options))
        self._replacements = self._vacant(0)
        if self.turns >= self.max_turns and not self._replacements:
            self.done = True
            info["truncated"] = True
            return list(_ZERO_OBS), list(_ZERO_MASK), reward, True, info
        if not self._replacements:
            self._begin_turn()
        return self._next(reward, info)

    def _next(self, reward, info):
        obs, mask = self._observation()
        return obs, mask, reward, False, info
