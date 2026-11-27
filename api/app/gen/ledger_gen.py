"""Learned ledger generators: supplier population (class-conditional GMM), lead-time draws, commodity OU prices."""
import numpy as np
from .bootstrap import REGIONS
from .gmm import DiagGMM


class LedgerGenerator:
    def fit_suppliers(self, table: np.ndarray, seed: int = 0) -> "LedgerGenerator":
        ri = table[:, 0].astype(int)
        self.region_p = np.bincount(ri, minlength=len(REGIONS)) / len(ri)
        self.cond = {}
        for r in range(len(REGIONS)):
            X = table[ri == r][:, 1:5]
            if len(X) >= 6:
                self.cond[r] = DiagGMM(k=2, seed=seed).fit(X)
        self.tier_p = np.array([(table[:, 5] == t).mean() for t in (1, 2, 3)])
        self.tier_p = self.tier_p / self.tier_p.sum()
        return self

    def sample_supplier(self, rng):
        r = int(rng.choice(len(REGIONS), p=self.region_p))
        while r not in self.cond:
            r = int(rng.choice(len(REGIONS), p=self.region_p))
        lb, sg, dp, lds = self.cond[r].sample(1, rng)[0]
        return dict(region=REGIONS[r], tier=int(rng.choice([1, 2, 3], p=self.tier_p)), base_lead_days=float(np.exp(lb)),
                    gen_sigma=float(np.clip(sg, 0.03, 0.6)), gen_delay_p=float(np.clip(dp, 0.0, 0.7)), gen_delay_scale=float(np.exp(np.clip(lds, 0.3, 3.5))))

    @staticmethod
    def lead_time(sup: dict, rng) -> tuple[int, str]:
        base = sup["base_lead_days"] * np.exp(rng.normal(0, sup["gen_sigma"]))
        cause = "none"
        if rng.random() < sup["gen_delay_p"]:
            base += rng.exponential(sup["gen_delay_scale"])
            overseas = sup["region"].startswith("Overseas")
            cause = str(rng.choice(["supplier", "customs", "transport", "documentation"], p=[.4, .3 if overseas else .05, .2, .1 if overseas else .35] if overseas else [.5, .05, .25, .2]))
        return max(1, int(round(base))), cause

    def fit_prices(self, series: dict) -> "LedgerGenerator":
        self.ou = {}
        for name, p in series.items():
            lp = np.log(p); x0, x1 = lp[:-1], lp[1:]
            b, a = np.polyfit(x0, x1, 1)  # x1 = a + b x0 (AR(1)) -> OU
            kappa = float(np.clip(1 - b, 1e-4, 0.5)); theta = float(a / max(kappa, 1e-4))
            sigma = float((x1 - (a + b * x0)).std())
            self.ou[name] = (kappa, theta, sigma, float(lp[-1]))
        return self

    def price_step(self, name, lp, rng):
        k, th, sg, _ = self.ou[name]
        return lp + k * (th - lp) + rng.normal(0, sg)
