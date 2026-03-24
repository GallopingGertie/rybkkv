import numpy as np


class ZipfDistribution:
    def __init__(self, n: int, alpha: float = 1.2):
        self.n = n
        self.alpha = alpha
        self._weights = np.array([1.0 / (i + 1) ** alpha for i in range(n)])
        self._weights /= self._weights.sum()

    def sample(self, size: int = 1) -> np.ndarray:
        return np.random.choice(self.n, size=size, p=self._weights)


class UniformDistribution:
    def __init__(self, n: int):
        self.n = n

    def sample(self, size: int = 1) -> np.ndarray:
        return np.random.randint(0, self.n, size=size)


def create_distribution(dist_type: str, num_keys: int, **kwargs):
    if dist_type == "zipf":
        alpha = kwargs.get("zipf_alpha", 1.2)
        return ZipfDistribution(num_keys, alpha)
    elif dist_type == "uniform":
        return UniformDistribution(num_keys)
    else:
        return UniformDistribution(num_keys)
