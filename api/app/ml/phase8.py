"""Phase 8 (selected upgrades 1-6, 8, 11, 17, 18, 19). numpy/PyTorch only; trained locally.
  1 decision-focused RUL    : trained on the ORDER-TIMING COST (late = AOG days, early = holding days), compared with an MSE model + tuned shift
  2 conformal risk control  : choose the trigger aggressiveness lambda so E[AOG indicator] <= alpha (finite-sample, Angelopoulos et al. CRC)
  3 joint decision engine   : supplier x mode x wait chosen by (1-rho) E[cost] + rho CVaR95 over Monte-Carlo (RUL, lead) scenarios
  4 pareto frontier         : portfolio cost vs AOG risk vs supplier concentration (HHI) as the risk weight and concentration penalty vary
  5 counterfactuals         : smallest change in RUL / lead time / AOG cost that flips order-now vs wait
  8 adaptive conformal      : Gibbs-Candes ACI on the lead-time interval, per transport mode, online
  11 C-MAPSS adapter        : parser + normalisation + NASA score for the real files (cannot be downloaded in the build sandbox)
  17 federated reliability  : FedAvg logistic model across simulated airlines with clipped, noised updates (zCDP epsilon)
  18 pooled spares          : spare allocation across stations with lateral transfers, by Monte Carlo
  19 carbon                 : kg CO2e per mode (assumed factors)
Data are GENERATED; assumptions are labelled where they appear."""
import itertools
import numpy as np
import torch
import torch.nn as nn
from scipy.stats import poisson
from . import rul as rulm
from .common import auc

# ------------------------------------------------------------------ 1. decision-focused RUL
def order_cost(pred, true, c_aog, c_hold):
    """Cost of ordering timed by `pred` when the truth is `true`: overestimate -> late (AOG days), underestimate -> early (holding days)."""
    d = np.asarray(pred) - np.asarray(true)
    return c_aog * np.maximum(d, 0) + c_hold * np.maximum(-d, 0)


def train_dfl(Xtr, ytr, Xva, yva, c_aog, c_hold, epochs=8, seed=0, lr=2e-3):
    """LSTM whose loss IS the decision cost (normalised by c_aog), instead of squared error."""
    torch.manual_seed(seed); m = rulm.ARCHS["lstm"](Xtr.shape[2]); opt = torch.optim.Adam(m.parameters(), lr=lr); Xt, yt = torch.tensor(Xtr), torch.tensor(ytr / rulm.CAP); Xv = torch.tensor(Xva)
    wa, wh = 1.0, c_hold / c_aog; best, bs = 1e9, None
    for _ in range(epochs):
        m.train(); perm = torch.randperm(len(Xt))
        for i in range(0, len(Xt), 128):
            b = perm[i:i + 128]; d = m(Xt[b]) - yt[b]; loss = (wa * torch.relu(d) + wh * torch.relu(-d)).mean(); opt.zero_grad(); loss.backward(); opt.step()
        m.eval()
        with torch.no_grad(): v = float(order_cost(m(Xv).numpy() * rulm.CAP, yva, c_aog, c_hold).mean())
        if v < best: best, bs = v, {k: z.clone() for k, z in m.state_dict().items()}
    m.load_state_dict(bs); return m.eval(), {"val_cost": best}


def compare_dfl(Xtr, ytr, Xva, yva, Xte, yte, c_aog, c_hold, epochs=8, seed=0):
    """Test-slice order-timing cost of: MSE-trained model, MSE model + best constant shift (tuned on validation), decision-focused model."""
    mse, _h = rulm.train("lstm", Xtr, ytr, Xva, yva, epochs=epochs, seed=seed); dfl, _ = train_dfl(Xtr, ytr, Xva, yva, c_aog, c_hold, epochs, seed)
    pm_va, pm_te = rulm.predict(mse, Xva), rulm.predict(mse, Xte); shifts = np.arange(-150, 61, 2.0); sv = [order_cost(pm_va + s, yva, c_aog, c_hold).mean() for s in shifts]; s_best = float(shifts[int(np.argmin(sv))])
    pd_te = rulm.predict(dfl, Xte); c = {"mse": order_cost(pm_te, yte, c_aog, c_hold), "mse_shifted": order_cost(pm_te + s_best, yte, c_aog, c_hold), "dfl": order_cost(pd_te, yte, c_aog, c_hold)}
    late = lambda p: float((p > yte).mean()); n = len(yte); se = lambda a, b: float(1.96 * (a - b).std() / np.sqrt(n))
    met = {"n_test": int(n), "cost_mse": float(c["mse"].mean()), "cost_mse_shifted": float(c["mse_shifted"].mean()), "cost_dfl": float(c["dfl"].mean()), "shift_tuned": s_best,
           "late_rate_mse": late(pm_te), "late_rate_dfl": late(pd_te), "dfl_vs_mse_shifted": float(c["dfl"].mean() - c["mse_shifted"].mean()), "dfl_vs_mse_shifted_ci95": se(c["dfl"], c["mse_shifted"]),
           "dfl_better": bool((c["dfl"] - c["mse_shifted"]).mean() + se(c["dfl"], c["mse_shifted"]) < 0), "c_ratio": float(c_hold / c_aog), "note": "cost = c_aog x late days + c_hold x early days; generated engines"}
    return dfl, met


# ------------------------------------------------------------------ 2. conformal risk control on the trigger
LAMS = np.round(np.arange(0.05, 1.0, 0.01), 2)


def waits_at(Q, taus, lam):
    """Days to wait before ordering when we act on the lam-quantile of the predicted Gap distribution (Q sorted per row)."""
    return np.maximum(0.0, np.floor(np.array([np.interp(lam, taus, r) for r in Q])))


def crc_lambda(Q, y, taus, alpha, lams=LAMS):
    """Largest lam whose adjusted empirical risk (n/(n+1)) R_n + 1/(n+1) <= alpha. Loss = 1[wait > 0 and gap < wait]: AOG CAUSED BY WAITING (AOG that happens even when ordering
    immediately is unavoidable and excluded). Monotone non-decreasing in lam, bounded by 1. Returns None if even the most cautious lam cannot meet alpha."""
    n = len(y); ok = None
    for lam in lams:
        w = waits_at(Q, taus, lam); r = float(((w > 0) & (y < w)).mean())
        if (n / (n + 1)) * r + 1 / (n + 1) <= alpha: ok = float(lam)
    return ok


def crc_table(Qcal, ycal, Qte, yte, taus, alphas=(0.05, 0.1, 0.2)):
    out = {}
    for a in alphas:
        lam = crc_lambda(Qcal, ycal, taus, a)
        if lam is None: out[str(a)] = {"lambda": None, "n_cal": int(len(ycal))}; continue
        w = waits_at(Qte, taus, lam); risk = float(((w > 0) & (yte < w)).mean()); out[str(a)] = {"lambda": lam, "test_aog_rate": risk, "test_mean_wait": float(w.mean()), "n_cal": int(len(ycal)), "n_test": int(len(yte)),
                                                                                  "test_ci95": float(1.96 * np.sqrt(max(risk * (1 - risk), 1e-9) / len(yte)))}
    return out


# ------------------------------------------------------------------ 3-5. joint decision engine, Pareto, counterfactuals
MASS_KG = 25.0   # ASSUMPTION: average part mass (the database has no mass column)
EF = {"air": 0.60, "road": 0.11, "sea": 0.016}  # ASSUMPTION: kg CO2e per tonne-km
DIST_KM = {"Chennai metro": 30, "Sriperumbudur-Oragadam": 50, "Hosur belt": 300, "Rest of India": 1500, "Overseas EU": 8000, "Overseas US": 14000, "Overseas Asia": 3500}  # ASSUMPTION
FREIGHT = {"air": 0.12, "sea": 0.03, "road": 0.05}  # ASSUMPTION: freight as a fraction of unit price
WAITS = (0, 3, 7, 14, 21, 30)


def feasible_modes(region):
    return ("road", "air") if DIST_KM.get(region, 1500) <= 1500 else ("sea", "air")


def carbon_kg(mode, region, qty=1, mass=MASS_KG):
    return float(mass * qty / 1000.0 * DIST_KM.get(region, 1500) * EF[mode])


def plan_stats(rul, lead, wait, price, freight, kg, c_aog, c_hold, crit, qty, carbon_price):
    """Scenario costs of one (supplier, mode, wait) plan. AOG costs c_aog/7 per day scaled by criticality (ASSUMPTION: an AOG week costs c_aog); holding costs c_hold per day per unit."""
    arrive = wait + lead; aog = np.maximum(arrive - rul, 0.0); early = np.maximum(rul - arrive, 0.0)
    cost = price * qty + freight + carbon_price * kg + (c_aog / 7.0) * (crit / 5.0) * aog + c_hold * qty * early
    var = np.quantile(cost, 0.95); cvar = float(cost[cost >= var].mean())
    return {"expected_cost": float(cost.mean()), "cvar95": cvar, "p_aog": float((aog > 0).mean()), "mean_aog_days": float(aog.mean()), "mean_early_days": float(early.mean())}


def enumerate_plans(rul, options, c_aog, c_hold, crit, qty, carbon_price=0.0):
    """options: [{supplier_id, code, region, mode, price, lead (draws)}]. Returns one dict per (option, wait)."""
    out = []
    for o in options:
        fr = FREIGHT[o["mode"]] * o["price"] * qty; kg = carbon_kg(o["mode"], o["region"], qty)
        for w in WAITS:
            s = plan_stats(rul, o["lead"], w, o["price"], fr, kg, c_aog, c_hold, crit, qty, carbon_price); out.append({"supplier_id": o["supplier_id"], "code": o["code"], "mode": o["mode"], "wait_days": w, "carbon_kg": kg, "freight": fr, **s})
    return out


def best_plan(plans, rho):
    j = lambda p: (1 - rho) * p["expected_cost"] + rho * p["cvar95"]
    return min(plans, key=j)


def pareto(rec_plans, rhos=(0.0, 0.25, 0.5, 0.75, 1.0), conc=(0.0, 0.5, 1.0, 2.0)):
    """rec_plans: list (one per pending rec) of plan lists. For each (risk weight rho, concentration penalty) pick plans greedily, supplier concentration penalised by the share already
    given to that supplier. Returns points (total expected cost, mean P(AOG), HHI of supplier shares)."""
    pts = []
    for rho in rhos:
        for c in conc:
            share, chosen = {}, []
            for plans in rec_plans:
                n = sum(share.values()) or 1; scale = np.mean([p["expected_cost"] for p in plans]) * 0.2
                p = min(plans, key=lambda p: (1 - rho) * p["expected_cost"] + rho * p["cvar95"] + c * scale * share.get(p["supplier_id"], 0) / n)
                chosen.append(p); share[p["supplier_id"]] = share.get(p["supplier_id"], 0) + 1
            tot = sum(share.values()); hhi = float(sum((v / tot) ** 2 for v in share.values()))
            pts.append({"rho": rho, "concentration_penalty": c, "total_cost": float(sum(p["expected_cost"] for p in chosen)), "mean_p_aog": float(np.mean([p["p_aog"] for p in chosen])),
                        "hhi": hhi, "suppliers": len(share), "carbon_kg": float(sum(p["carbon_kg"] for p in chosen))})
    return pts


def counterfactuals(rul, options, c_aog, c_hold, crit, qty, rho=0.5, carbon_price=0.0):
    """Smallest lever change that flips the decision class (order now vs wait). Levers: RUL shift (days), lead-time multiplier, AOG cost multiplier."""
    base = best_plan(enumerate_plans(rul, options, c_aog, c_hold, crit, qty, carbon_price), rho); now = base["wait_days"] == 0; out = {"decision": "order now" if now else f"wait {base['wait_days']} days"}
    def flips(r, o, ca):
        return (best_plan(enumerate_plans(r, o, ca, c_hold, crit, qty, carbon_price), rho)["wait_days"] == 0) != now
    res = {}
    for name, grid, mk in (("rul_days", np.arange(1, 61, 2.0) * (-1 if not now else 1), lambda g: (np.maximum(rul + g, 0), options, c_aog)),
                           ("lead_multiplier", np.round(np.arange(1.05, 3.01, 0.05) if not now else np.arange(0.95, 0.19, -0.05), 2), lambda g: (rul, [{**o, "lead": o["lead"] * g} for o in options], c_aog)),
                           ("aog_cost_multiplier", np.round(np.arange(1.1, 10.01, 0.3) if not now else np.arange(0.9, 0.009, -0.05), 2), lambda g: (rul, options, c_aog * g))):
        hit = next((float(g) for g in grid if flips(*mk(g))), None); res[name] = hit
    out["flip_at"] = res
    out["explanation"] = {"rul_days": "change in the engine's remaining life (days) that flips the decision", "lead_multiplier": "factor on every lead time that flips it", "aog_cost_multiplier": "factor on the AOG cost that flips it"}
    return out


# ------------------------------------------------------------------ 8. adaptive conformal inference (lead-time interval)
def _score(q, y):
    return np.maximum((q[:, 0] - y) / np.maximum(q[:, 1] - q[:, 0], 1e-6), (y - q[:, 2]) / np.maximum(q[:, 2] - q[:, 1], 1e-6))


def aci_run(q, y, alpha=0.2, gamma=0.02, warm=10):
    """Gibbs & Candes ACI on the scaled score, sequential over time-ordered observations of ONE group. Returns per-step covered flags, alpha_t trace, and the width factor k for the NEXT prediction."""
    a_t, scores, cov, trace = alpha, [], [], []
    for t in range(len(y)):
        k = float(max(np.quantile(scores, min(max(1 - a_t, 0.0), 1.0)), 0.0)) if len(scores) >= warm else 0.0
        lo, hi = q[t, 0] - k * (q[t, 1] - q[t, 0]), q[t, 2] + k * (q[t, 2] - q[t, 1]); err = float(not (lo <= y[t] <= hi)); cov.append(1 - err); trace.append(a_t)
        a_t = a_t + gamma * (alpha - err); scores.append(float(_score(q[t:t + 1], y[t:t + 1])[0]))
    k_next = float(max(np.quantile(scores, min(max(1 - a_t, 0.0), 1.0)), 0.0)) if len(scores) >= warm else 0.0
    return np.array(cov), np.array(trace), k_next


def aci_by_mode(q, y, mode, modes, alpha=0.2, gamma=0.02, min_n=25):
    """Per-mode ACI over time-ordered rows. Returns (calib per mode, covered flag per row [NaN where uncalibrated], alpha_t trace per mode)."""
    calib, flag, traces = {}, np.full(len(y), np.nan), {}
    for j, name in enumerate(modes):
        s = np.where(mode == j)[0]
        if len(s) < min_n: calib[name] = {"k": 0.0, "n": int(len(s)), "calibrated": False}; continue
        c, tr, k = aci_run(q[s], y[s], alpha, gamma); calib[name] = {"k": k, "n": int(len(s)), "calibrated": True}; flag[s], traces[name] = c, tr
    return calib, flag, traces


# ------------------------------------------------------------------ 11. C-MAPSS adapter (real NASA files)
SENSORS_KEEP = [2, 3, 4, 7, 8, 9, 11, 12, 13, 14, 15, 17, 20, 21]  # standard informative subset (1-based sensor ids)


def parse_cmapss(path):
    """Whitespace-separated NASA file -> array (rows, 26): unit, cycle, op1-3, s1-s21."""
    A = np.loadtxt(path, dtype=np.float64)
    if A.ndim != 2 or A.shape[1] < 26: raise ValueError(f"{path}: expected 26 columns, got {A.shape}")
    return A[:, :26]


def _fit_conditions(ops, k):
    from .phase7 import kmeans
    mu, sd = ops.mean(0), ops.std(0) + 1e-9
    if k <= 1: return {"mu": mu, "sd": sd, "C": None}
    C, _ = kmeans((ops - mu) / sd, k, 0, n_init=4); return {"mu": mu, "sd": sd, "C": C}


def _cond(cm, ops):
    return np.zeros(len(ops), int) if cm["C"] is None else (((ops - cm["mu"]) / cm["sd"])[:, None] - cm["C"][None]).__pow__(2).sum(2).argmin(1)


def prep_cmapss(train, test, k_conditions=1, window=30, cap=125):
    """Per-operating-condition standardisation of the kept sensors (fitted on train), windows of 30 cycles, piecewise-linear RUL target capped at 125."""
    cm = _fit_conditions(train[:, 2:5], k_conditions); cols = [4 + s for s in SENSORS_KEEP]; kc = max(k_conditions, 1)
    c_tr = _cond(cm, train[:, 2:5]); st = {c: (train[c_tr == c][:, cols].mean(0), train[c_tr == c][:, cols].std(0) + 1e-6) for c in range(kc) if (c_tr == c).any()}
    def norm(A):
        c = _cond(cm, A[:, 2:5]); Z = np.zeros((len(A), len(cols)), np.float32)
        for k_, (m_, s_) in st.items(): Z[c == k_] = (A[c == k_][:, cols] - m_) / s_
        return Z
    Ztr, Zte = norm(train), norm(test); X, y, units = [], [], []
    for u in np.unique(train[:, 0]):
        i = np.where(train[:, 0] == u)[0]; last = train[i, 1].max()
        for t in range(window - 1, len(i)): X.append(Ztr[i[t - window + 1:t + 1]]); y.append(min(last - train[i[t], 1], cap)); units.append(u)
    Xt, ids = [], []
    for u in np.unique(test[:, 0]):
        i = np.where(test[:, 0] == u)[0]
        seg = Zte[i[-window:]]
        if len(seg) < window: seg = np.vstack([np.repeat(seg[:1], window - len(seg), axis=0), seg])  # short engine: repeat its first reading so every test engine is scored and stays aligned with the true-RUL file
        Xt.append(seg); ids.append(u)
    return np.array(X, np.float32), np.array(y, np.float32), np.array(units), np.array(Xt, np.float32), np.array(ids)


def nasa_score(pred, true):
    d = np.asarray(pred) - np.asarray(true); return float(np.where(d < 0, np.exp(-d / 13) - 1, np.exp(d / 10) - 1).sum())


def benchmark_cmapss(train, test, rul_true, k_conditions=1, epochs=10, seed=0, cap=125):
    """Train an LSTM on the train file (engines split 85/15 for early stopping) and score the LAST window of every test engine against the supplied true RULs."""
    X, y, units, Xt, ids = prep_cmapss(train, test, k_conditions, cap=cap); ue = np.unique(units); rng = np.random.default_rng(seed); va = set(rng.choice(ue, max(2, int(len(ue) * 0.15)), replace=False).tolist())
    mv = np.array([u in va for u in units]); m, h = rulm.train("lstm", X[~mv], y[~mv], X[mv], y[mv], epochs=epochs, seed=seed); p = rulm.predict(m, Xt); yt = np.minimum(np.asarray(rul_true, float)[:len(p)], cap)
    base = np.full_like(yt, y.mean()); return m, {"rmse": float(np.sqrt(((p - yt) ** 2).mean())), "nasa_score": nasa_score(p, yt), "rmse_mean_baseline": float(np.sqrt(((base - yt) ** 2).mean())), "n_test_engines": int(len(p)),
                                                  "n_train_engines": int(len(ue)), "epochs": epochs, "k_conditions": k_conditions}


# ------------------------------------------------------------------ 17. federated reliability (FedAvg + clipped, noised updates)
def _sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def local_fit(X, y, w, epochs=3, lr=0.3, l2=1e-3):
    for _ in range(epochs):
        p = _sigmoid(X @ w); w = w - lr * (X.T @ (p - y) / len(y) + l2 * w)
    return w


def fedavg(clients, d, rounds=25, clip=1.0, sigma=1.0, seed=0, dp=True):
    """clients: [(X, y)] with a leading bias column already added. Each round every client trains locally from the global model; the update is clipped to `clip` in L2 and the
    server adds Gaussian noise (std sigma*clip/K) to the average. zCDP accounting: rho = rounds / (2 sigma^2) (every client participates every round)."""
    rng = np.random.default_rng(seed); w = np.zeros(d)
    for _ in range(rounds):
        ups = []
        for X, y in clients:
            u = local_fit(X, y, w.copy()) - w
            if dp: u = u * min(1.0, clip / max(np.linalg.norm(u), 1e-12))
            ups.append(u)
        w = w + np.mean(ups, 0) + (rng.normal(0, sigma * clip / len(clients), d) if dp else 0)
    return w


def eps_from_rho(rho, delta=1e-5):
    return float(rho + 2 * np.sqrt(rho * np.log(1 / delta)))


def run_federated(X, y, owner, seed=0, rounds=10, sigma=1.0, sweep=(0.5, 1.0, 2.0, 5.0)):
    """X standardised features, y late flag, owner = airline index per row, rows time-ordered. Train on the first 70% of each airline, test on the last 30% of ALL airlines pooled."""
    K = int(owner.max()) + 1; n = len(y); cut = int(n * 0.7); Xb = np.c_[np.ones(n), X]; tr = np.arange(n) < cut; d = Xb.shape[1]
    clients = [(Xb[tr & (owner == k)], y[tr & (owner == k)]) for k in range(K)]; clients = [c for c in clients if len(c[1]) >= 20]
    if len(clients) < 2: return None, {"skipped": "fewer than 2 airlines with 20+ rows"}
    Xte, yte = Xb[~tr], y[~tr]; score = lambda w: (float(auc(yte, Xte @ w)), float(np.mean((_sigmoid(Xte @ w) - yte) ** 2)))
    local = [local_fit(c[0], c[1], np.zeros(d), epochs=75) for c in clients]; w_c = local_fit(np.vstack([c[0] for c in clients]), np.concatenate([c[1] for c in clients]), np.zeros(d), epochs=75)
    w_f = fedavg(clients, d, rounds, 1.0, sigma, seed, True); w_f0 = fedavg(clients, d, rounds, 1.0, sigma, seed, False)
    loc = [score(w) for w in local]; rho = rounds / (2 * sigma ** 2); base = float(np.mean((yte.mean() - yte) ** 2))
    met = {"n_airlines": len(clients), "rows_per_airline": [int(len(c[1])) for c in clients], "n_test": int(len(yte)), "auc_local_mean": float(np.mean([a for a, _ in loc])), "auc_local_best": float(max(a for a, _ in loc)),
           "auc_federated_dp": score(w_f)[0], "auc_federated_nodp": score(w_f0)[0], "auc_centralised": score(w_c)[0], "brier_federated_dp": score(w_f)[1], "brier_base_rate": base, "rounds": rounds, "noise_multiplier": sigma,
           "epsilon_at_delta_1e-5": eps_from_rho(rho), "note": "airlines are SIMULATED by splitting engines; epsilon is a zCDP bound for the shared updates, not a statement about the data"}
    met["federated_beats_local_mean"] = bool(met["auc_federated_dp"] > met["auc_local_mean"])
    met["dp_sweep"] = [{"noise_multiplier": sg, "epsilon": eps_from_rho(rounds / (2 * sg ** 2)), "auc": score(fedavg(clients, d, rounds, 1.0, sg, seed, True))[0]} for sg in sweep]; return w_f, met


# ------------------------------------------------------------------ 18. pooled spares with lateral transfers
def _compositions(n, k):
    if k == 1: yield (n,); return
    for i in range(n + 1):
        for rest in _compositions(n - i, k - 1): yield (i,) + rest


def simulate_pool(alloc, means, trials=4000, seed=0, phi=0.25):
    """Common random numbers: demand over one turnaround per station ~ Poisson(mean). Shortfalls are first met by lateral transfer from stations with surplus (each transferred unit costs phi of a
    backorder); anything left is a backorder. Returns (E[backorders], E[transfers], P(no backorder anywhere))."""
    rng = np.random.default_rng(seed); D = rng.poisson(np.asarray(means), (trials, len(means))); A = np.asarray(alloc); short = np.maximum(D - A, 0); surplus = np.maximum(A - D, 0)
    cover = np.minimum(short.sum(1), surplus.sum(1)); back = short.sum(1) - cover
    return float(back.mean()), float(cover.mean()), float((back == 0).mean())


def simulate_independent(alloc, means, trials=4000, seed=0):
    rng = np.random.default_rng(seed); D = rng.poisson(np.asarray(means), (trials, len(means))); short = np.maximum(D - np.asarray(alloc), 0).sum(1); return float(short.mean()), 0.0, float((short == 0).mean())


def best_allocation(N, means, pooled, phi=0.25, trials=4000, seed=0):
    best = None
    for a in _compositions(N, len(means)):
        b, t, fill = (simulate_pool(a, means, trials, seed, phi) if pooled else simulate_independent(a, means, trials, seed)); obj = b + phi * t
        if best is None or obj < best[0] - 1e-12: best = (obj, a, b, t, fill)
    return {"allocation": list(best[1]), "expected_backorders": best[2], "expected_transfers": best[3], "p_no_backorder": best[4]}


def spares_for_service(means, target, pooled, phi=0.25, nmax=10, trials=3000, seed=0):
    for N in range(0, nmax + 1):
        r = best_allocation(N, means, pooled, phi, trials, seed)
        if r["p_no_backorder"] >= target: return {"spares": N, **r}
    return {"spares": None, **r}
