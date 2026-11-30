"""Rede neural mínima em numpy: MLP com ReLU, retropropagação manual e otimizador Adam."""
import numpy as np


class MLP:
    """Camadas densas com ReLU; a última camada é linear. Tudo em float32."""

    def __init__(self, sizes, rng):
        self.sizes = tuple(sizes)
        self.W = [(rng.standard_normal((i, o)) * np.sqrt(2.0 / i)).astype(np.float32)
                  for i, o in zip(sizes[:-1], sizes[1:])]
        self.b = [np.zeros(o, dtype=np.float32) for o in sizes[1:]]

    def params(self):
        out = []
        for w, b in zip(self.W, self.b):
            out += [w, b]
        return out

    def forward(self, x, keep=False):
        """Saída (n, sizes[-1]); com `keep=True` devolve também o cache para `backward`."""
        a = np.asarray(x, dtype=np.float32)
        inputs, pre = [], []
        for i, (w, b) in enumerate(zip(self.W, self.b)):
            inputs.append(a)
            z = a @ w + b
            pre.append(z)
            a = np.maximum(z, 0.0) if i < len(self.W) - 1 else z
        return (a, (inputs, pre)) if keep else a

    def backward(self, cache, dout):
        """Gradientes [dW0, db0, dW1, db1, ...] dado dLoss/dSaída."""
        inputs, pre = cache
        grads = [None] * (2 * len(self.W))
        dz = np.asarray(dout, dtype=np.float32)
        for i in reversed(range(len(self.W))):
            grads[2 * i] = inputs[i].T @ dz
            grads[2 * i + 1] = dz.sum(axis=0)
            if i > 0:
                dz = (dz @ self.W[i].T) * (pre[i - 1] > 0)
        return grads

    def copy_from(self, other):
        for dst, src in zip(self.params(), other.params()):
            dst[...] = src


class Adam:
    def __init__(self, params, lr=1e-3, beta1=0.9, beta2=0.999, eps=1e-8, clip=None):
        self.params, self.lr, self.b1, self.b2, self.eps, self.clip = params, lr, beta1, beta2, eps, clip
        self.m = [np.zeros_like(p) for p in params]
        self.v = [np.zeros_like(p) for p in params]
        self.t = 0

    def step(self, grads):
        if self.clip:
            norm = float(np.sqrt(sum(float((g.astype(np.float64) ** 2).sum()) for g in grads)))
            if norm > self.clip:
                scale = self.clip / (norm + 1e-12)
                grads = [g * scale for g in grads]
        self.t += 1
        for p, g, m, v in zip(self.params, grads, self.m, self.v):
            m *= self.b1
            m += (1 - self.b1) * g
            v *= self.b2
            v += (1 - self.b2) * g * g
            mh = m / (1 - self.b1 ** self.t)
            vh = v / (1 - self.b2 ** self.t)
            p -= self.lr * mh / (np.sqrt(vh) + self.eps)
