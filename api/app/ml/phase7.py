"""Phase 7 models (standard + stretch features). Trained locally; numpy/scipy/PyTorch only. Data are GENERATED.
  fault modes     : k-means on end-of-window regime-normalised sensor deviations; k by silhouette; NO ground-truth fault labels exist, so this is discovery, not classification accuracy
  offline RL      : fitted Q-iteration with a conservative (CQL-style) penalty on logged weekly reorder trajectories from a simulator whose demand and lead-time
                    parameters are fitted to the database; evaluated by fresh simulator rollouts on HELD-OUT parts and by fitted-Q evaluation (FQE)
  rotable transfer: demand net pre-trained on consumables, fine-tuned on rotable removals, vs scratch vs TSB
  seasonality     : monsoon-season (Oct-Dec) lateness test by transport mode, two-proportion z
  FX exposure     : bootstrap VaR from empirical log-returns"""
import numpy as np
import torch
import torch.nn as nn
from scipy.stats import norm
from . import phase6 as p6


# ------------------------------------------------------------------ fault modes
def kmeans(X, k, seed=0, n_init=8, iters=60):
    rng = np.random.default_rng(seed); best = None
    for _ in range(n_init):
        C = X[rng.choice(len(X), k, replace=False)].copy()
        for _ in range(iters):
            lab = ((X[:, None] - C[None]) ** 2).sum(2).argmin(1); newC = np.array([X[lab == j].mean(0) if (lab == j).any() else C[j] for j in range(k)])
            if np.allclose(newC, C): break
            C = newC
        inertia = float(((X - C[lab]) ** 2).sum())
        if best is None or inertia < best[0]: best = (inertia, C, lab)
    return best[1], best[2]


def silhouette(X, lab):
    k = len(set(lab))
    if k < 2: return 0.0
    D = np.sqrt(((X[:, None] - X[None]) ** 2).sum(2)); s = []
    for i in range(len(X)):
        own = lab == lab[i]; a = D[i, own].sum() / max(own.sum() - 1, 1); b = min(D[i, lab == j].mean() for j in set(lab) if j != lab[i])
        s.append((b - a) / max(a, b, 1e-9))
    return float(np.mean(s))


def rand_index(a, b):
    n = len(a); same_a = a[:, None] == a[None]; same_b = b[:, None] == b[None]; iu = np.triu_indices(n, 1)
    return float((same_a[iu] == same_b[iu]).mean())


def discover_fault_modes(X, kmax=4, seed=0, min_sil=0.25, n_boot=8):
    """X: (n_engines, n_channels). Returns dict(k, centroids, labels, silhouette, stability). k=1 if no structure clears min_sil."""
    if len(X) < 8: return {"k": 1, "silhouette": 0.0, "stability": None, "labels": np.zeros(len(X), int), "centroids": X.mean(0, keepdims=True), "note": "too few engines"}
    mu, sd = X.mean(0), X.std(0) + 1e-9; Z = (X - mu) / sd; res = {}
    for k in range(2, min(kmax, len(X) // 3) + 1):
        C, lab = kmeans(Z, k, seed); res[k] = (silhouette(Z, lab), C, lab)
    if not res: return {"k": 1, "silhouette": 0.0, "stability": None, "labels": np.zeros(len(X), int), "centroids": X.mean(0, keepdims=True)}
    k = max(res, key=lambda q: res[q][0]); sil, C, lab = res[k]
    if sil < min_sil: return {"k": 1, "silhouette": sil, "best_k_tried": k, "stability": None, "labels": np.zeros(len(X), int), "centroids": X.mean(0, keepdims=True), "note": f"no distinct modes: best silhouette {sil:.2f} < {min_sil}"}
    rng = np.random.default_rng(seed + 1); st = []
    for _ in range(n_boot):
        idx = rng.choice(len(Z), len(Z)); Cb, _l = kmeans(Z[idx], k, int(rng.integers(1 << 30)), n_init=3); lb = ((Z[:, None] - Cb[None]) ** 2).sum(2).argmin(1); st.append(rand_index(lab, lb))
    return {"k": k, "silhouette": sil, "stability": float(np.mean(st)), "labels": lab, "centroids": C * sd + mu, "mu": mu, "sd": sd}


# ------------------------------------------------------------------ offline RL reorder policy
A_MAX, GAMMA, T_WEEKS = 4, 0.97, 52
RS = 0.05  # reward scale inside fitted-Q regression (keeps targets near unit size); undone when reporting values


class Env:
    """Vectorised weekly reorder environment (one row per part-episode). Reward is cost / c_aog (so ~ -1 means one aircraft-on-ground penalty)."""
    def __init__(self, lam, mu, sig, crit, c_hold, c_short, c_order, rng):
        self.lam, self.mu, self.sig, self.crit, self.ch, self.cs, self.co, self.rng = lam, mu, sig, crit, c_hold, c_short, c_order, rng; self.n = len(lam)
        self.on = np.round(lam * 2).astype(float); self.pipe = np.zeros((self.n, 9)); self.lead_w = np.exp(mu + 0.5 * sig ** 2)

    def state(self):
        sc = np.maximum(1.0, self.lam * 4)
        return np.c_[self.on / sc, self.pipe.sum(1) / sc, self.lam, self.crit / 5.0, self.lead_w / 4.0].astype(np.float32)

    def step(self, a):
        a = np.asarray(a, float); lag = np.clip(np.ceil(np.exp(self.mu + self.sig * self.rng.normal(size=self.n))), 1, 8).astype(int); self.pipe[np.arange(self.n), lag] += a
        arr = self.pipe[:, 0].copy(); self.pipe = np.c_[self.pipe[:, 1:], np.zeros(self.n)]; dem = self.rng.poisson(self.lam); avail = self.on + arr; short = np.maximum(dem - avail, 0); self.on = np.maximum(avail - dem, 0)
        return -(self.ch * self.on + self.cs * short + self.co * (a > 0))


def behaviour_action(env, eps, rng, mult=1.0):
    ip = env.on + env.pipe.sum(1); S = np.ceil(env.lam * (env.lead_w + 2) * mult); s = np.ceil(env.lam * env.lead_w * mult)
    a = np.where(ip <= s, np.minimum(A_MAX, np.maximum(S - ip, 0)), 0).astype(int); rnd = rng.random(len(a)) < eps
    return np.where(rnd, rng.integers(0, A_MAX + 1, len(a)), a)


def rollout(env, policy, T=T_WEEKS):
    """policy(state)->actions. Returns per-env discounted return and mean weekly cost."""
    ret, tot = np.zeros(env.n), np.zeros(env.n)
    for t in range(T):
        r = env.step(policy(env)); ret += GAMMA ** t * r; tot += r
    return ret, tot / T


class QNet(nn.Module):
    def __init__(s, h=64):
        super().__init__(); s.net = nn.Sequential(nn.Linear(5, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, A_MAX + 1))

    def forward(s, x):
        return s.net(x)


def collect(params, n_traj, eps, rng):
    lam, mu, sig, crit, ch, cs, co = [np.repeat(p, n_traj) for p in params]; env = Env(lam, mu, sig, crit, ch, cs, co, rng); S, A, R, S2 = [], [], [], []
    for _ in range(T_WEEKS):
        s = env.state(); a = behaviour_action(env, eps, rng); r = env.step(a); S.append(s); A.append(a); R.append(r); S2.append(env.state())
    return np.concatenate(S), np.concatenate(A), np.concatenate(R).astype(np.float32), np.concatenate(S2)


def fqi(S, A, R, S2, iters=12, steps=60, alpha=0.5, seed=0, policy=None):
    """Fitted Q-iteration. alpha>0 adds the conservative penalty logsumexp_a Q(s,a) - Q(s,a_data). policy=None -> greedy (control); else evaluate that policy's actions (FQE)."""
    torch.manual_seed(seed); q, qt = QNet(), QNet(); S_, A_, R_, S2_ = map(torch.tensor, (S, A, R, S2)); n = len(S_); opt = torch.optim.Adam(q.parameters(), lr=2e-3)
    for _ in range(iters):
        qt.load_state_dict(q.state_dict())
        with torch.no_grad():
            q2 = qt(S2_); v2 = q2.max(1).values if policy is None else q2.gather(1, torch.as_tensor(policy(S2), dtype=torch.long)[:, None])[:, 0]; y = R_ * RS + GAMMA * v2
        for _s in range(steps):
            idx = torch.randint(0, n, (1024,)); qa = q(S_[idx]); qd = qa.gather(1, A_[idx, None])[:, 0]; loss = ((qd - y[idx]) ** 2).mean()
            if alpha > 0 and policy is None: loss = loss + alpha * (torch.logsumexp(qa, 1) - qd).mean()
            opt.zero_grad(); loss.backward(); opt.step()
    return q.eval()


def greedy(q):
    def pol(s):
        with torch.no_grad(): return q(torch.as_tensor(s, dtype=torch.float32)).argmax(1).numpy()
    return pol


def train_rl(params, seed=0, n_traj=12, iters=12, quick=False):
    """params: tuple of arrays (lam, mu, sig, crit, c_hold, c_short, c_order) per part. Parts split 70/30 BY PART; evaluation uses fresh simulator seeds on held-out parts."""
    n = len(params[0])
    if n < 10: return None, {"skipped": f"only {n} parts"}
    rng = np.random.default_rng(seed); idx = rng.permutation(n); cut = int(n * 0.7); tr, te = idx[:cut], idx[cut:]; sub = lambda ix: tuple(p[ix] for p in params)
    S, A, R, S2 = collect(sub(tr), n_traj if not quick else max(n_traj // 2, 4), 0.3, rng)
    q = fqi(S, A, R, S2, iters if not quick else 10, 80 if quick else 150, 0.3, seed)
    def ev(policy_fn, reps=40):  # fresh seeds, held-out parts; paired across policies via the same seed
        rs = []
        for k in range(reps):
            e = Env(*[np.repeat(p, 8) for p in sub(te)], np.random.default_rng(10_000 + k)); rs.append(rollout(e, policy_fn(e)))
        return np.concatenate([r[0] for r in rs]), np.concatenate([r[1] for r in rs])
    pol_q = lambda e: (lambda _e: greedy(q)(_e.state())); pol_b = lambda e: (lambda _e: behaviour_action(_e, 0.0, np.random.default_rng(0))); pol_n = lambda e: (lambda _e: np.zeros(_e.n, int))
    best_m, best_v = 1.0, -1e9
    for m_ in (0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0):  # tuned base-stock multiplier on TRAIN parts (strong classical baseline)
        e = Env(*[np.repeat(p, 8) for p in sub(tr)], np.random.default_rng(5)); v = rollout(e, lambda _e, m_=m_: behaviour_action(_e, 0.0, np.random.default_rng(0), m_))[0].mean()
        if v > best_v: best_m, best_v = m_, v
    pol_t = lambda e: (lambda _e: behaviour_action(_e, 0.0, np.random.default_rng(0), best_m))
    Rq, Cq = ev(pol_q); Rb, Cb = ev(pol_b); Rt, Ct = ev(pol_t); Rn, Cn = ev(pol_n)
    d = Rq - Rt; se = d.std() / np.sqrt(len(d))
    # FQE of the learned policy on the logged data, compared with the true simulator return of that policy on the training parts
    qe = fqi(S, A, R, S2, iters if not quick else 10, 80 if quick else 150, 0.0, seed + 1, policy=greedy(q)); s0 = Env(*[np.repeat(p, 8) for p in sub(tr)], np.random.default_rng(3)).state()
    with torch.no_grad(): fqe = float(qe(torch.as_tensor(s0)).gather(1, torch.as_tensor(greedy(q)(s0), dtype=torch.long)[:, None]).mean()) / RS
    true_tr = float(rollout(Env(*[np.repeat(p, 8) for p in sub(tr)], np.random.default_rng(3)), lambda _e: greedy(q)(_e.state()))[0].mean())
    met = {"n_parts": n, "n_test_parts": int(len(te)), "n_transitions": int(len(S)), "return_rl": float(Rq.mean()), "return_sS_behaviour": float(Rb.mean()), "return_sS_tuned": float(Rt.mean()), "return_never_order": float(Rn.mean()),
           "weekly_cost_rl": float(-Cq.mean()), "weekly_cost_sS_tuned": float(-Ct.mean()), "tuned_multiplier": best_m, "rl_minus_tuned": float(d.mean()), "rl_minus_tuned_ci95": float(1.96 * se),
           "rl_beats_tuned": bool(d.mean() - 1.96 * se > 0), "fqe_estimate": fqe, "true_sim_return_train": true_tr, "fqe_error": float(fqe - true_tr),
           "note": "simulator fitted to the database; learned policy is checked in the simulator, not on real operations"}
    return q, met


def rl_recommend(q, on_hand, pipeline, lam, mu, sig, crit):
    e = Env(np.array([lam]), np.array([mu]), np.array([sig]), np.array([crit]), np.zeros(1), np.zeros(1), np.zeros(1), np.random.default_rng(0)); e.on = np.array([float(on_hand)]); e.pipe[0, 1] = pipeline
    s = e.state(); with_q = q(torch.as_tensor(s)).detach().numpy()[0]; b = int(behaviour_action(e, 0.0, np.random.default_rng(0))[0])
    return {"rl_order": int(with_q.argmax()), "base_stock_order": b, "q_values": [float(x) for x in with_q]}


# ------------------------------------------------------------------ rotable transfer
def transfer_demand(S_src, st_src, S_tgt, st_tgt, seed=0, epochs_ft=60):
    """Pre-train on source series (consumables), fine-tune on target (rotables). Compares zero-shot, fine-tuned, scratch, TSB on the target's last 30% (chronological)."""
    n = min(min(len(s) for s in S_src), min(len(s) for s in S_tgt))
    if len(S_tgt) < 3 or n < p6.L + p6.H + 10: return None, {"skipped": f"{len(S_tgt)} rotable series, {n} weeks"}
    src, met_src = p6.train_demand(S_src, st_src, seed, epochs=150)
    if src is None: return None, met_src
    S = [s[-n:] for s in S_tgt]; cut = int((n - p6.L - p6.H) * 0.7) + p6.L; tr = [s[:cut + p6.H] for s in S]; Xtr, Ttr, STtr = p6.windows(tr, st_tgt); Xte, Tte, STte = [], [], []
    for i, s in enumerate(S):
        for t in range(cut + p6.H, n - p6.H + 1): Xte.append(s[t - p6.L:t]); Tte.append(s[t:t + p6.H].sum()); STte.append(st_tgt[i])
    Xte, Tte, STte = np.array(Xte, np.float32), np.array(Tte, np.float32), np.array(STte, np.float32)
    if len(Tte) < 10 or len(Ttr) < 10: return None, {"skipped": "too few target windows"}
    X, T, ST = map(torch.tensor, (Xtr, Ttr, STtr))
    def fit(m, ep, lr):
        opt = torch.optim.Adam(m.parameters(), lr=lr, weight_decay=1e-4)
        for _ in range(ep): opt.zero_grad(); mu = m(X, ST); (mu - T * torch.log(mu)).mean().backward(); opt.step()
        return m.eval()
    pred = lambda m: m(torch.tensor(Xte), torch.tensor(STte)).detach().numpy()
    zero = pred(src.eval()); ft = p6.NHiTSLite(st_tgt.shape[1]); ft.load_state_dict(src.state_dict()); ft = fit(ft, epochs_ft, 1e-3)
    torch.manual_seed(seed); sc = fit(p6.NHiTSLite(st_tgt.shape[1]), 250, 3e-3); tsb = np.array([p6.tsb(x) * p6.H for x in Xte])
    met = {"n_source": len(S_src), "n_target": len(S_tgt), "n_test_windows": int(len(Tte)), "weeks": n, "pdev_zero_shot": p6.pdev(Tte, zero), "pdev_finetuned": p6.pdev(Tte, pred(ft)), "pdev_scratch": p6.pdev(Tte, pred(sc)), "pdev_tsb": p6.pdev(Tte, tsb)}
    met["best"] = min(("zero_shot", "finetuned", "scratch", "tsb"), key=lambda k: met[f"pdev_{k}"]); met["transfer_helps"] = bool(met["pdev_finetuned"] < min(met["pdev_scratch"], met["pdev_tsb"]))
    return ft, met


# ------------------------------------------------------------------ seasonality, FX
def seasonality(rows):
    """rows: [(month 1-12, late 0/1, mode)]. Monsoon = Oct-Dec. Two-proportion z per mode."""
    out = {}
    for mode in sorted({r[2] for r in rows}):
        m = [r for r in rows if r[2] == mode]; a = np.array([r[1] for r in m if r[0] in (10, 11, 12)], float); b = np.array([r[1] for r in m if r[0] not in (10, 11, 12)], float)
        if len(a) < 15 or len(b) < 15: out[mode] = {"n_monsoon": int(len(a)), "n_other": int(len(b)), "p_value": None, "significant": False}; continue
        p = (a.sum() + b.sum()) / (len(a) + len(b)); se = np.sqrt(max(p * (1 - p) * (1 / len(a) + 1 / len(b)), 1e-12)); z = (a.mean() - b.mean()) / se
        out[mode] = {"n_monsoon": int(len(a)), "n_other": int(len(b)), "late_monsoon": float(a.mean()), "late_other": float(b.mean()), "diff": float(a.mean() - b.mean()), "p_value": float(2 * (1 - norm.cdf(abs(z)))), "significant": bool(2 * (1 - norm.cdf(abs(z))) < 0.01)}
    return out


def fx_var(rates, exposure_usd, horizon=30, level=0.95, n=4000, seed=0):
    """Bootstrap VaR of INR value of a USD exposure over `horizon` days from empirical daily log returns."""
    r = np.diff(np.log(np.asarray(rates, float))); rng = np.random.default_rng(seed)
    if len(r) < 30: return None
    paths = rng.choice(r, (n, horizon)).sum(1); last = float(rates[-1]); chg = exposure_usd * last * (np.exp(paths) - 1)
    return {"rate": last, "vol_daily": float(r.std()), "exposure_inr": float(exposure_usd * last), "var_inr": float(-np.quantile(chg, 1 - level)), "p05": float(np.quantile(chg, 0.05)), "p95": float(np.quantile(chg, 0.95)), "level": level, "horizon_days": horizon}
