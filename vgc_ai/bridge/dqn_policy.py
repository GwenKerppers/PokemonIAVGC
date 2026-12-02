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
            mask, by_index = legal_mask(battle, p, taken_switches=taken, mega_taken=any(a.mega for a in actions))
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
    """Carrega um modelo salvo; falha com mensagem clara se ele foi treinado com outra observação/ação."""
    from vgc_ai.engine.observe import ACTION_SIZE, OBS_SIZE
    from vgc_ai.rl.dqn import DQNAgent
    agent = DQNAgent.load(path)
    if (agent.obs_size, agent.action_size) != (OBS_SIZE, ACTION_SIZE):
        raise ValueError(f"o modelo {path} foi treinado com observação de {agent.obs_size} floats e {agent.action_size} "
                         f"ações, mas o motor atual usa {OBS_SIZE} e {ACTION_SIZE}: retreine o modelo")
    return DQNPolicy(agent)
