"""Buffer circular de experiências (obs, ação, recompensa, próxima obs/máscara, fim)."""
from collections import deque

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


class NStepAccumulator:
    """Transforma passos de um episódio em transições com retorno de até `n` passos.

    A transição de `s_t` carrega `R = r_t + g*r_(t+1) + ... + g^(n-1)*r_(t+n-1)` e o estado `s_(t+n)`.
    O alvo de Bellman do agente é `R + g * (1 - done) * V`, então a coluna `done` guarda, para
    manter esse alvo sem mudar o formato do buffer:
        1.0                  se a transição termina o episódio (sem valor futuro);
        1 - g^(n-1)          caso contrário (o alvo vira R + g^n * V);
        0.0 com n = 1        (o Q-learning de um passo de sempre).
    No fim do episódio descarrega as janelas mais curtas, todas terminais.
    """

    def __init__(self, n, gamma):
        if n < 1:
            raise ValueError("n deve ser >= 1")
        self.n, self.gamma = n, gamma
        self.window = deque()

    def _emit(self, next_obs, next_mask, done_value):
        ret = sum(self.gamma ** k * step[3] for k, step in enumerate(self.window))
        obs, mask, action, _ = self.window[0]
        return (obs, mask, action, ret, next_obs, next_mask, done_value)

    def push(self, obs, mask, action, reward, next_obs, next_mask, done):
        """Registra um passo e devolve a lista (possivelmente vazia) de transições prontas."""
        self.window.append((obs, mask, action, reward))
        out = []
        if done:
            while self.window:
                out.append(self._emit(next_obs, next_mask, 1.0))
                self.window.popleft()
        elif len(self.window) == self.n:
            out.append(self._emit(next_obs, next_mask, 1.0 - self.gamma ** (self.n - 1)))
            self.window.popleft()
        return out
