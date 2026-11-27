"""Bootstrap prior corpus, used ONLY when real public data (NASA C-MAPSS) has not been downloaded.
It is a documented stochastic prior (Wiener-style degradation), labelled corpus='bootstrap'.
The generators in sensor_gen/ledger_gen are then FITTED to whichever corpus is available."""
import numpy as np

N_SENS = 14
REGIONS = ["Chennai metro", "Sriperumbudur-Oragadam", "Hosur belt", "Rest of India", "Overseas EU", "Overseas US", "Overseas Asia"]
# prior (region -> lead-time median days, share of suppliers); documented assumptions, replaced by real data when supplied
_REGION_PRIOR = {"Chennai metro": (6, .12), "Sriperumbudur-Oragadam": (9, .14), "Hosur belt": (12, .12),
                 "Rest of India": (18, .17), "Overseas EU": (42, .17), "Overseas US": (55, .14), "Overseas Asia": (35, .14)}


def sensor_corpus(rng: np.random.Generator, n_units: int = 100):
    """Return (units, corpus_name). Each unit: array (T, 3+14) = 3 op settings + 14 sensors, run to failure."""
    sign = rng.choice([-1.0, 1.0], N_SENS)
    base = rng.normal(0, 1, N_SENS) * 20 + 100
    gain = rng.uniform(0.5, 6.0, N_SENS)
    power = rng.uniform(1.5, 3.5, N_SENS)
    noise = rng.uniform(0.15, 0.6, N_SENS)
    regimes = np.array([[0.0, 0.0, 100.0], [25.0, 0.62, 60.0], [42.0, 0.84, 100.0]])
    units = []
    for _ in range(n_units):
        T = int(np.clip(rng.lognormal(np.log(210), 0.25), 120, 380))
        u = np.arange(1, T + 1) / T
        reg = regimes[rng.integers(0, 3, T)] + rng.normal(0, [0.2, 0.002, 0.5], (T, 3))
        off = rng.normal(0, 0.6, N_SENS)
        S = base + off + sign * gain * u[:, None] ** power + rng.normal(0, 1, (T, N_SENS)) * noise
        units.append(np.hstack([reg, S]))
    return units, "bootstrap"


def supplier_table(rng: np.random.Generator, n: int = 400):
    """Rows: region_idx, log_base_lead, sigma, delay_p, log_delay_scale, tier."""
    rows = []
    for _ in range(n):
        ri = rng.choice(len(REGIONS), p=np.array([_REGION_PRIOR[r][1] for r in REGIONS]) / sum(v[1] for v in _REGION_PRIOR.values()))
        med = _REGION_PRIOR[REGIONS[ri]][0] * rng.lognormal(0, 0.25)
        overseas = REGIONS[ri].startswith("Overseas")
        sigma = rng.uniform(0.08, 0.35) * (1.3 if overseas else 1.0)
        delay_p = rng.beta(2, 12) * (1.6 if overseas else 1.0)
        rows.append([ri, np.log(med), sigma, min(delay_p, 0.6), np.log(rng.uniform(2, 12) * (1.5 if overseas else 1)), rng.choice([1, 2, 3], p=[.5, .35, .15])])
    return np.array(rows), "bootstrap"


def price_corpus(rng: np.random.Generator, n_days: int = 1500):
    out = {}
    for name, level, vol in [("aluminium_7075", 2.9, .012), ("titanium_sponge", 11.0, .008), ("nickel", 17.0, .018), ("cfrp_prepreg", 28.0, .006)]:
        x, lp = [], np.log(level)
        for _ in range(n_days):
            lp += 0.03 * (np.log(level) - lp) + rng.normal(0, vol)
            x.append(np.exp(lp))
        out[name] = np.array(x)
    return out, "bootstrap"
