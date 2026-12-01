"""Phase 6 part B (pages 10, 11, 12, 14): all trained locally.
  series forecaster   : pooled MLP, Gaussian head on the H-step log return (commodities H=14d, ports H=7d) vs random-walk and AR baselines
  should-cost         : LightGBM on log(price/unit_cost) with commodity-index, qty, criticality, family; residual quantiles from a calibration slice
  overpayment         : conformal-style threshold on should-cost residuals
  award / win         : LightGBM win model on generated tenders (BOOTSTRAP PRIOR, labelled)
  quote ranker        : LightGBM LambdaRank trained on PAST supplier-part features, labelled by FUTURE realised cost (a real predictive test)
  supplier embeddings : contrastive InfoNCE; positives = same supplier in two disjoint time windows
  customs             : per-mode customs delay probability (Beta-Binomial EB) and extra-days lognormal, checked chronologically
  drift / explain     : PSI + KS tests; permutation importance
Everything is on GENERATED data; metrics are in docs/MODEL_REPORT.md."""
import numpy as np
import torch
import torch.nn as nn
import lightgbm as lgb
from scipy.stats import ks_2samp, norm

# ------------------------------------------------------------------ series forecaster
LB = 30


class SeriesNet(nn.Module):
    def __init__(s, d_static, h=48):
        super().__init__(); s.net = nn.Sequential(nn.Linear(LB + d_static, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, 2))

    def forward(s, x, st):
        o = s.net(torch.cat([x, st], 1)); return o[:, 0], o[:, 1].clamp(-6, 3)


def _windows(series, H, lo=None, hi=None):
    X, Y, K = [], [], []
    for k, s in enumerate(series):
        ls = np.log(np.maximum(s, 1e-6)); a = LB if lo is None else max(lo, LB); b = len(ls) - H if hi is None else min(hi, len(ls) - H)
        for t in range(a, b + 1):
            X.append(ls[t - LB:t] - ls[t - 1]); Y.append(ls[t + H - 1] - ls[t - 1]); K.append(k)
    return np.array(X, np.float32), np.array(Y, np.float32), np.array(K)


def train_series(series, H, seed=0, epochs=200):
    """series: list of 1-D positive arrays. Chronological split per series: first 70% train, next 15% val (early stop), last 15% test."""
    torch.manual_seed(seed); n = min(len(s) for s in series); k = len(series)
    if n < LB + H + 40: return None, {"skipped": f"only {n} points", "n": n}
    a, b = int(n * 0.70), int(n * 0.85); eye = np.eye(k, dtype=np.float32)
    Xtr, Ytr, Ktr = _windows(series, H, hi=a - H); Xva, Yva, Kva = _windows(series, H, lo=a, hi=b - H); Xte, Yte, Kte = _windows(series, H, lo=b)
    m = SeriesNet(k); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-4); T = lambda z: torch.tensor(z)
    nll = lambda mu, lv, y: (0.5 * (lv + (y - mu) ** 2 / lv.exp())).mean()
    best, bs = 1e9, None
    for _ in range(epochs):
        m.train(); opt.zero_grad(); mu, lv = m(T(Xtr), T(eye[Ktr])); nll(mu, lv, T(Ytr)).backward(); opt.step(); m.eval()
        with torch.no_grad(): v = float(nll(*m(T(Xva), T(eye[Kva])), T(Yva)))
        if v < best: best, bs = v, {q: z.clone() for q, z in m.state_dict().items()}
    m.load_state_dict(bs); m.eval()
    with torch.no_grad(): mu, lv = m(T(Xte), T(eye[Kte]))
    mu, sd = mu.numpy(), np.exp(0.5 * lv.numpy()); y = Yte
    def crps(mu_, sd_):
        z = (y - mu_) / sd_; return float(np.mean(sd_ * (z * (2 * norm.cdf(z) - 1) + 2 * norm.pdf(z) - 1 / np.sqrt(np.pi))))
    rw_sd = np.full_like(y, Ytr.std() + 1e-6)             # random walk: zero drift, historical return spread
    drift = np.full_like(y, Ytr.mean())                   # constant-drift baseline
    met = {"n": n, "H": H, "n_series": k, "n_test": int(len(y)), "crps_nn": crps(mu, sd), "crps_rw": crps(np.zeros_like(y), rw_sd), "crps_drift": crps(drift, rw_sd),
           "mae_nn": float(np.abs(y - mu).mean()), "mae_rw": float(np.abs(y).mean()), "cover80_nn": float((np.abs(y - mu) <= 1.2816 * sd).mean())}
    met["skill_vs_rw"] = 1 - met["crps_nn"] / met["crps_rw"]; met["informative"] = bool(met["skill_vs_rw"] >= 0.02)
    return m, met


def forecast_series(m, s, k, n_series, H):
    ls = np.log(np.maximum(np.asarray(s, float), 1e-6)); x = (ls[-LB:] - ls[-1]).astype(np.float32)[None]
    with torch.no_grad(): mu, lv = m(torch.tensor(x), torch.tensor(np.eye(n_series, dtype=np.float32)[[k]]))
    mu, sd = float(mu[0]), float(np.exp(0.5 * lv[0].numpy())); last = float(s[-1])
    return {"p10": last * np.exp(mu - 1.2816 * sd), "p50": last * np.exp(mu), "p90": last * np.exp(mu + 1.2816 * sd), "sd_log": sd}


# ------------------------------------------------------------------ should-cost + overpayment
def sc_features(rows):
    """rows: dicts with unit_cost, crit, qty, family_idx, commodity (price index level), commodity_ret (30d)."""
    return np.array([[np.log(r["unit_cost"]), r["crit"], np.log(max(r["qty"], 1)), r["family_idx"], np.log(r["commodity"]), r["commodity_ret"]] for r in rows], np.float32)


def train_shouldcost(rows, y, seed=0):
    """rows in chronological order. y = log(price/unit_cost). 60% fit, 20% early-stop/val, 20% calibration+test split halves."""
    n = len(y)
    if n < 80: return None, {"skipped": f"only {n} purchase orders", "n": n}
    X = sc_features(rows); a, b, c = int(n * 0.6), int(n * 0.8), int(n * 0.9)
    p = dict(objective="regression", learning_rate=0.05, num_leaves=8, min_data_in_leaf=10, feature_fraction=0.9, verbose=-1, seed=seed)
    ds = lgb.Dataset(X[:a], y[:a], categorical_feature=[3]); dv = lgb.Dataset(X[a:b], y[a:b], categorical_feature=[3])
    m = lgb.train(p, ds, 400, valid_sets=[dv], callbacks=[lgb.early_stopping(30, verbose=False)])
    pred = m.predict(X, num_iteration=m.best_iteration); res = y - pred; cal = res[b:c]; te = res[c:]
    q10, q90, thr = np.quantile(cal, 0.1), np.quantile(cal, 0.9), float(np.quantile(cal, 0.95))
    base = np.full(len(te), np.median(y[:a])); mae = lambda r: float(np.abs(r).mean())
    met = {"n": n, "n_test": int(len(te)), "mae_log": mae(te), "mae_log_median_baseline": mae(y[c:] - base), "cover80": float(((te >= q10) & (te <= q90)).mean()),
           "flag_rate_test": float((te > thr).mean()), "flag_target": 0.05, "resid_sd": float(res[:a].std())}
    met["skill_vs_median"] = 1 - met["mae_log"] / max(met["mae_log_median_baseline"], 1e-9)
    return (m, {"q10": float(q10), "q90": float(q90), "thr": thr}), met


# ------------------------------------------------------------------ tenders: win probability + award price (BOOTSTRAP PRIOR)
def make_tenders(n, rng):
    """Generated history: bidders' price ratio to should-cost; the clearing ratio is the lowest rival bid; our win = our ratio below it."""
    nb = rng.integers(2, 8, n); tier = rng.integers(1, 4, n); lead = rng.uniform(0.6, 1.6, n); ratio = np.exp(rng.normal(0.02, 0.12, n))
    rival_min = np.exp(rng.normal(0.04 - 0.045 * (nb - 2), 0.09, n)); win_score = np.log(rival_min / ratio) - 0.25 * np.log(lead) - 0.02 * (tier - 2)
    win = (win_score + rng.logistic(0, 0.05, n) > 0).astype(int)
    return np.c_[ratio, nb, tier, lead].astype(np.float32), win, rival_min.astype(np.float32)


def train_win(rng, n=3000, seed=0):
    X, y, clear = make_tenders(n, rng); a, b = int(n * 0.7), int(n * 0.85)
    p = dict(objective="binary", learning_rate=0.05, num_leaves=8, min_data_in_leaf=20, verbose=-1, seed=seed)
    m = lgb.train(p, lgb.Dataset(X[:a], y[:a]), 300, valid_sets=[lgb.Dataset(X[a:b], y[a:b])], callbacks=[lgb.early_stopping(30, verbose=False)])
    pr = m.predict(X[b:], num_iteration=m.best_iteration)
    from .common import auc
    q = {t: lgb.train(dict(objective="quantile", alpha=t, learning_rate=0.05, num_leaves=6, verbose=-1, seed=seed), lgb.Dataset(X[:a, 1:2], np.log(clear[:a])), 150) for t in (0.1, 0.5, 0.9)}
    qp = {t: q[t].predict(X[b:, 1:2]) for t in q}; yt = np.log(clear[b:])
    met = {"n_test": int(n - b), "auc": float(auc(y[b:], pr)), "brier": float(np.mean((pr - y[b:]) ** 2)), "brier_base": float(np.mean((y[:a].mean() - y[b:]) ** 2)),
           "award_cover80": float(((yt >= qp[0.1]) & (yt <= qp[0.9])).mean()), "note": "generated tenders (BOOTSTRAP PRIOR): the model learns the generator"}
    return (m, q), met


# ------------------------------------------------------------------ quote ranker (LambdaRank on past features -> future cost)
def ndcg_at(rel, score, k=3):
    o = np.argsort(-score)[:k]; ideal = np.sort(rel)[::-1][:k]; disc = 1 / np.log2(np.arange(2, k + 2))
    return float((((2.0 ** rel[o] - 1) * disc[:len(o)]).sum()) / max(((2.0 ** ideal - 1) * disc[:len(ideal)]).sum(), 1e-9))


def train_ranker(groups, seed=0):
    """groups: list of (X (n,f), rel (n,) int 0..3, price_col idx 0). Split BY GROUP (part). Returns (model, metrics vs price-only and random)."""
    groups = [g for g in groups if len(g[1]) >= 3]; n = len(groups)
    if n < 12: return None, {"skipped": f"only {n} usable part groups", "n_groups": n}
    rng = np.random.default_rng(seed); idx = rng.permutation(n); cut = int(n * 0.7); tr, te = [groups[i] for i in idx[:cut]], [groups[i] for i in idx[cut:]]
    X = np.vstack([g[0] for g in tr]); y = np.concatenate([g[1] for g in tr]); sizes = [len(g[1]) for g in tr]
    m = lgb.train(dict(objective="lambdarank", learning_rate=0.05, num_leaves=6, min_data_in_leaf=5, verbose=-1, seed=seed, lambdarank_truncation_level=3, eval_at=[3]), lgb.Dataset(X, y, group=sizes), 120)
    f = lambda fn: float(np.mean([ndcg_at(g[1], fn(g)) for g in te]))
    r = np.random.default_rng(1)
    met = {"n_groups": n, "n_test_groups": len(te), "ndcg3_lambdarank": f(lambda g: m.predict(g[0])), "ndcg3_price_only": f(lambda g: -g[0][:, 0]), "ndcg3_random": f(lambda g: r.random(len(g[1])))}
    met["lift_vs_price_only"] = met["ndcg3_lambdarank"] - met["ndcg3_price_only"]; met["informative"] = bool(met["lift_vs_price_only"] > 0.02)
    return m, met


# ------------------------------------------------------------------ contrastive supplier embeddings
class SupEnc(nn.Module):
    def __init__(s, d, z=16, h=48):
        super().__init__(); s.net = nn.Sequential(nn.Linear(d, h), nn.ReLU(), nn.Linear(h, z))

    def forward(s, x):
        return nn.functional.normalize(s.net(x), dim=1)


def train_supemb(XA, XB, seed=0, epochs=300):
    """XA/XB: (n_sup, d) behaviour vectors of the SAME suppliers in two disjoint windows. Suppliers split 75/25 for the identification test."""
    torch.manual_seed(seed); n = len(XA)
    if n < 12: return None, {"skipped": f"only {n} suppliers", "n": n}
    mu, sd = np.vstack([XA, XB]).mean(0), np.vstack([XA, XB]).std(0) + 1e-6; A, B = [torch.tensor(((x - mu) / sd).astype(np.float32)) for x in (XA, XB)]
    rng = np.random.default_rng(seed); idx = rng.permutation(n); tr, te = idx[: int(n * 0.75)], idx[int(n * 0.75):]
    m = SupEnc(A.shape[1]); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-4)
    for _ in range(epochs):
        opt.zero_grad(); za, zb = m(A[tr] + 0.05 * torch.randn(len(tr), A.shape[1])), m(B[tr]); lg = za @ zb.T / 0.2; t = torch.arange(len(tr))
        (nn.functional.cross_entropy(lg, t) + nn.functional.cross_entropy(lg.T, t)).backward(); opt.step()
    m.eval()
    with torch.no_grad(): S = m(A[te]).numpy() @ m(B[te]).numpy().T
    top1 = float((S.argmax(1) == np.arange(len(te))).mean()); k = len(te)
    return (m, {"mu": mu, "sd": sd}), {"n": n, "n_test": int(k), "id_top1": top1, "chance_top1": 1 / k, "id_top3": float(np.mean([(np.argsort(-S[i])[:3] == i).any() for i in range(k)]))}


def embed_suppliers(m, norm_, X):
    with torch.no_grad(): return m(torch.tensor(((X - norm_["mu"]) / norm_["sd"]).astype(np.float32))).numpy()


# ------------------------------------------------------------------ customs
def customs_check(rows):
    """rows: [(mode, region, day, extra_days, customs_flag)] chronological. Fit P(customs) per mode with Beta shrinkage on first 70%, report Brier vs global on last 30%."""
    n = len(rows); cut = int(n * 0.7); tr, te = rows[:cut], rows[cut:]
    if len(te) < 20: return {}, {"skipped": "too few receipts"}
    g = np.mean([r[4] for r in tr]); out = {}
    for mode in {r[0] for r in tr}:
        s = [r for r in tr if r[0] == mode]; k = 10.0; out[mode] = {"p": (sum(r[4] for r in s) + k * g) / (len(s) + k), "n": len(s)}
    brier = lambda fn: float(np.mean([(fn(r) - r[4]) ** 2 for r in te]))
    b_m, b_g = brier(lambda r: out.get(r[0], {"p": g})["p"]), brier(lambda r: g)
    ex = {mode: [r[3] for r in tr if r[0] == mode and r[4] and r[3] > 0] for mode in out}
    for mode, v in ex.items():
        a = np.log(np.maximum(v, 0.5)) if v else np.array([1.0]); out[mode].update(mu=float(a.mean()), sigma=float(a.std() + 0.1), n_events=len(v))
    return out, {"n_test": len(te), "brier_mode": b_m, "brier_global": b_g, "skill": 1 - b_m / max(b_g, 1e-9), "informative": bool(1 - b_m / max(b_g, 1e-9) >= 0.01)}


# ------------------------------------------------------------------ drift + explainability
def psi(ref, cur, bins=10):
    ref, cur = np.asarray(ref, float), np.asarray(cur, float)
    if len(ref) < 20 or len(cur) < 20: return float("nan")
    e = np.unique(np.quantile(ref, np.linspace(0, 1, bins + 1)))
    if len(e) < 3: return 0.0
    e[0], e[-1] = -np.inf, np.inf; a = np.histogram(ref, e)[0] / len(ref) + 1e-4; b = np.histogram(cur, e)[0] / len(cur) + 1e-4
    return float(((b - a) * np.log(b / a)).sum())


def drift_report(feats: dict, alpha=0.01):
    """feats: {name: (reference array, current array)}. Flags need BOTH PSI > 0.25 (conventional 'major shift') and KS p < alpha / n_tests (Bonferroni)."""
    out = []
    for k, (r, c) in feats.items():
        p = psi(r, c)
        if np.isnan(p): out.append({"feature": k, "psi": None, "ks_p": None, "drift": False, "n_ref": len(r), "n_cur": len(c)}); continue
        ks = ks_2samp(r, c).pvalue; out.append({"feature": k, "psi": p, "ks_p": float(ks), "drift": bool(p > 0.25 and ks < alpha / max(len(feats), 1)), "n_ref": len(r), "n_cur": len(c)})
    return out


def permutation_importance(predict, X, y, names, metric, n_rep=3, seed=0):
    """Increase of `metric` (lower is better) when a column is shuffled. predict(X)->pred."""
    rng = np.random.default_rng(seed); base = metric(y, predict(X)); out = []
    for j, nm in enumerate(names):
        d = []
        for _ in range(n_rep):
            Xp = X.copy(); Xp[:, j] = rng.permutation(Xp[:, j]); d.append(metric(y, predict(Xp)) - base)
        out.append({"feature": nm, "importance": float(np.mean(d)), "sd": float(np.std(d))})
    return sorted(out, key=lambda r: -r["importance"]), float(base)
