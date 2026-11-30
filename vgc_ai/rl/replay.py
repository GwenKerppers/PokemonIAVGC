"""Buffer circular de experiências (obs, ação, recompensa, próxima obs/máscara, fim)."""
import numpy as np


class ReplayBuffer:
    def __init__(self, capacity, obs_size, action_size):
        self.capacity = capacity
        self.obs = np.zeros((capacity, obs_size), dtype=np.float32)
        self.next_obs = np.zeros((capacity, obs_size), dtype=np.float32)
        self.mask = np.zeros((capacity, action_size), dtype=bool)
        self.next_mask = np.zeros((capacity, action_size), dtype=bool)
        self.action = np.zeros(capacity, dtype=np.int64)
        self.reward = np.zeros(capacity, dtype=np.float32)
        self.done = np.zeros(capacity, dtype=np.float32)
        self.size = 0
        self._next = 0

    def __len__(self):
        return self.size

    def add(self, obs, mask, action, reward, next_obs, next_mask, done):
        i = self._next
        self.obs[i], self.mask[i], self.action[i], self.reward[i] = obs, mask, action, reward
        self.next_obs[i], self.next_mask[i], self.done[i] = next_obs, next_mask, float(done)
        self._next = (i + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size, rng):
        idx = rng.integers(0, self.size, size=batch_size)
        return (self.obs[idx], self.mask[idx], self.action[idx], self.reward[idx], self.next_obs[idx],
                self.next_mask[idx], self.done[idx])


class LabelBuffer:
    """Buffer circular só de rótulos do especialista (obs, máscara, ação) — usado pelo DAgger.

    Não guarda recompensa nem próximo estado: a ação rotulada não foi a executada, então esses
    campos não valeriam para ela. Gasta metade da memória do `ReplayBuffer`.
    """

    def __init__(self, capacity, obs_size, action_size):
        self.capacity = capacity
        self.obs = np.zeros((capacity, obs_size), dtype=np.float32)
        self.mask = np.zeros((capacity, action_size), dtype=bool)
        self.action = np.zeros(capacity, dtype=np.int64)
        self.size = 0
        self._next = 0

    def __len__(self):
        return self.size

    def add(self, obs, mask, action):
        i = self._next
        self.obs[i], self.mask[i], self.action[i] = obs, mask, action
        self._next = (i + 1) % self.capacity
        self.size = min(self.size + 1, self.capacity)

    def sample(self, batch_size, rng):
        idx = rng.integers(0, self.size, size=batch_size)
        return self.obs[idx], self.mask[idx], self.action[idx]
