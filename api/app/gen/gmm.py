"""Diagonal-covariance Gaussian mixture trained by EM (numpy only). A learned density we can sample from."""
import numpy as np


class DiagGMM:
    def __init__(self, k: int = 3, iters: int = 80, seed: int = 0) -> None:
        self.k, self.iters, self.seed = k, iters, seed
        self.w = self.mu = self.var = None

    def fit(self, X: np.ndarray) -> "DiagGMM":
        rng = np.random.default_rng(self.seed)
        n, d = X.shape
        k = min(self.k, n)
        mu = X[rng.choice(n, k, replace=False)].copy()
        var = np.tile(X.var(axis=0) + 1e-6, (k, 1))
        w = np.full(k, 1.0 / k)
        for _ in range(self.iters):
            logp = -0.5 * (((X[:, None, :] - mu) ** 2) / var + np.log(2 * np.pi * var)).sum(2) + np.log(w)
            logp -= logp.max(1, keepdims=True)
            r = np.exp(logp)
            r /= r.sum(1, keepdims=True)
            nk = r.sum(0) + 1e-9
            w = nk / n
            mu = (r.T @ X) / nk[:, None]
            var = (r.T @ (X ** 2)) / nk[:, None] - mu ** 2 + 1e-6
            var = np.maximum(var, 1e-6)
        self.w, self.mu, self.var = w, mu, var
        return self

    def sample(self, n: int, rng: np.random.Generator) -> np.ndarray:
        comp = rng.choice(len(self.w), size=n, p=self.w)
        return self.mu[comp] + rng.standard_normal((n, self.mu.shape[1])) * np.sqrt(self.var[comp])
