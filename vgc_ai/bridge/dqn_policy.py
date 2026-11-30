"""Política que usa um agente DQN treinado (jogada gulosa) como `Policy` da ponte."""
from vgc_ai.bridge.policy import Policy
from vgc_ai.engine.observe import legal_mask, observe, replacement_mask


class DQNPolicy(Policy):
    name = "dqn"

    def __init__(self, agent):
        self.agent = agent

    def choose_actions(self, battle, side_index):
        side = battle.sides[side_index]
        actions, taken = [], []
        for p in side.active:
            if p is None or p.fainted or not p.moves:
                continue
            mask, by_index = legal_mask(battle, p, taken_switches=taken)
            idx = self.agent.act(observe(battle, side_index, p), mask, greedy=True)
            choice = by_index[idx]
            if choice.kind == "switch":
                taken.append(choice.switch_to)
            actions.append(choice)
        return actions

    def choose_replacement(self, battle, side_index, slot, options):
        side = battle.sides[side_index]
        mask, by_index = replacement_mask(battle, side)
        if not by_index:
            return options[0]
        fainted = side.active[slot] if slot < len(side.active) and side.active[slot] is not None else None
        if fainted is None:
            return options[0]
        idx = self.agent.act(observe(battle, side_index, fainted), mask, greedy=True)
        return by_index[idx]


def load_dqn_policy(path):
    from vgc_ai.rl.dqn import DQNAgent
    return DQNPolicy(DQNAgent.load(path))
