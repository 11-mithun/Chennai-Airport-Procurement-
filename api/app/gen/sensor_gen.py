"""Learned sensor/degradation generator. FITTED to a corpus of run-to-failure units:
 - lifetime ~ lognormal (MLE on log T)
 - mean sensor curve vs normalised life u=t/T (binned regression)
 - engine-level offsets ~ multivariate normal (covariance estimated)
 - within-engine residual dynamics ~ VAR(1) (least squares) + Gaussian innovations
 - operating regime settings ~ learned GMM"""
from dataclasses import dataclass
import numpy as np
from .gmm import DiagGMM

NB = 24


@dataclass
class EngineState:
    T: int
    offset: np.ndarray
    resid: np.ndarray


class SensorGenerator:
    def fit(self, units, seed: int = 0) -> "SensorGenerator":
        rng = np.random.default_rng(seed)
        lifes = np.array([len(u) for u in units], float)
        self.mu_logT, self.sd_logT = np.log(lifes).mean(), max(np.log(lifes).std(), 0.05)
        self.Tmin, self.Tmax = int(lifes.min()), int(lifes.max())
        ops = np.vstack([u[:, :3] for u in units])
        self.regime = DiagGMM(k=3, seed=seed).fit(ops)
        d = units[0].shape[1] - 3
        self.d = d
        edges = np.linspace(0, 1, NB + 1)
        acc = np.zeros((NB, d)); cnt = np.zeros(NB)
        for u in units:
            T = len(u); uu = np.arange(1, T + 1) / T
            b = np.minimum((uu * NB).astype(int), NB - 1)
            for j in range(NB):
                m = b == j
                if m.any():
                    acc[j] += u[m, 3:].sum(0); cnt[j] += m.sum()
        self.centres = (edges[:-1] + edges[1:]) / 2
        self.curve = acc / np.maximum(cnt, 1)[:, None]
        offs, X0, X1, = [], [], []
        for u in units:
            T = len(u); uu = np.arange(1, T + 1) / T
            res = u[:, 3:] - self._mean(uu)
            offs.append(res.mean(0))
            r = res - res.mean(0)
            X0.append(r[:-1]); X1.append(r[1:])
        offs = np.array(offs)
        self.off_cov = np.cov(offs.T) + 1e-6 * np.eye(d)
        X0, X1 = np.vstack(X0), np.vstack(X1)
        self.A = np.linalg.lstsq(X0, X1, rcond=None)[0]
        E = X1 - X0 @ self.A
        self.innov_cov = np.cov(E.T) + 1e-8 * np.eye(d)
        self.L_off, self.L_in = np.linalg.cholesky(self.off_cov), np.linalg.cholesky(self.innov_cov)
        return self

    def _mean(self, u):
        u = np.atleast_1d(u)
        return np.stack([np.interp(u, self.centres, self.curve[:, j]) for j in range(self.d)], 1)

    def new_engine(self, rng: np.random.Generator) -> EngineState:
        T = int(np.clip(round(float(np.exp(rng.normal(self.mu_logT, self.sd_logT)))), self.Tmin, self.Tmax))
        return EngineState(T, self.L_off @ rng.standard_normal(self.d), np.zeros(self.d))

    def step(self, st: EngineState, cycle: int, rng: np.random.Generator):
        """Advance one cycle; returns (ops[3], sensors[d])."""
        st.resid = st.resid @ self.A + self.L_in @ rng.standard_normal(self.d)
        s = self._mean(min(1.0, cycle / st.T))[0] + st.offset + st.resid
        return self.regime.sample(1, rng)[0], s
