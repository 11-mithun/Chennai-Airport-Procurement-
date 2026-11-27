"""Lead-time mixture density network (log-normal mixture) + supplier on-time classifier (LightGBM)."""
import numpy as np
import torch
import torch.nn as nn
import lightgbm as lgb
from .common import auc

K = 3


class MDN(nn.Module):
    def __init__(s, d, h=64):
        super().__init__(); s.body = nn.Sequential(nn.Linear(d, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU()); s.head = nn.Linear(h, 3 * K)

    def forward(s, x):
        z = s.head(s.body(x)); lg, mu, ls = z[:, :K], z[:, K: 2 * K], z[:, 2 * K:].clamp(-4, 1.5)
        return lg, mu, ls

    def nll(s, x, y):
        lg, mu, ls = s(x)
        lp = torch.log_softmax(lg, 1) - 0.5 * np.log(2 * np.pi) - ls - 0.5 * ((y[:, None] - mu) / ls.exp()) ** 2
        return -torch.logsumexp(lp, 1).mean()


def train_mdn(Xtr, ytr, Xva, yva, epochs=60, seed=0):
    torch.manual_seed(seed)
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-6
    m = MDN(Xtr.shape[1]); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-5)
    Xt, yt = torch.tensor((Xtr - mu) / sd), torch.tensor(np.log(ytr), dtype=torch.float32)
    Xv, yv = torch.tensor((Xva - mu) / sd), torch.tensor(np.log(yva), dtype=torch.float32)
    best, bs = 1e9, None
    for _ in range(epochs):
        m.train(); perm = torch.randperm(len(Xt))
        for i in range(0, len(Xt), 128):
            b = perm[i: i + 128]; opt.zero_grad(); m.nll(Xt[b], yt[b]).backward(); opt.step()
        m.eval()
        with torch.no_grad():
            v = float(m.nll(Xv, yv))
        if v < best:
            best, bs = v, {k: x.clone() for k, x in m.state_dict().items()}
    m.load_state_dict(bs)
    return m, {"mu": mu, "sd": sd}, {"val_nll": best}


def quantiles(m, norm, X, qs=(0.1, 0.5, 0.9), n=1500, seed=0):
    g = torch.Generator().manual_seed(seed)
    m.eval()
    with torch.no_grad():
        lg, mu, ls = m(torch.tensor((X - norm["mu"]) / norm["sd"], dtype=torch.float32))
        comp = torch.multinomial(torch.softmax(lg, 1), n, replacement=True, generator=g)
        z = torch.randn(len(X), n, generator=g)
        draws = torch.exp(torch.gather(mu, 1, comp) + torch.gather(ls.exp(), 1, comp) * z)
    return np.quantile(draws.numpy(), qs, axis=1).T  # (N, len(qs)) days


def prob_le(m, norm, X, thresh, n=1500, seed=0):
    """P(lead <= thresh) from the learned mixture (thresh: array of days, one per row)."""
    g = torch.Generator().manual_seed(seed); m.eval()
    with torch.no_grad():
        lg, mu, ls = m(torch.tensor((X - norm["mu"]) / norm["sd"], dtype=torch.float32))
        comp = torch.multinomial(torch.softmax(lg, 1), n, replacement=True, generator=g)
        draws = torch.exp(torch.gather(mu, 1, comp) + torch.gather(ls.exp(), 1, comp) * torch.randn(len(X), n, generator=g))
    return (draws.numpy() <= np.asarray(thresh)[:, None] + 0.5).mean(1)  # +0.5: continuity correction (lead times are whole days)


def eval_mdn(m, norm, X, y, ytr):
    with torch.no_grad():
        nll = float(m.nll(torch.tensor((X - norm["mu"]) / norm["sd"], dtype=torch.float32), torch.tensor(np.log(y), dtype=torch.float32)))
    ly = np.log(ytr); mu0, s0 = ly.mean(), ly.std()
    base = float((0.5 * np.log(2 * np.pi) + np.log(s0) + 0.5 * ((np.log(y) - mu0) / s0) ** 2).mean())
    q = quantiles(m, norm, X)
    return {"test_nll": nll, "baseline_gaussian_nll": base, "coverage_p10_p90": float(((y >= q[:, 0]) & (y <= q[:, 2])).mean()),
            "median_mae_days": float(np.abs(q[:, 1] - y).mean())}


def train_ontime(Xtr, ytr, Xva, yva, Xte, yte):
    params = dict(objective="binary", learning_rate=0.03, num_leaves=7, min_data_in_leaf=25, lambda_l2=10.0, bagging_fraction=0.8, bagging_freq=1,
                  feature_fraction=0.8, seed=0, verbose=-1, num_threads=2, metric="binary_logloss")
    booster = lgb.train(params, lgb.Dataset(Xtr, label=ytr), num_boost_round=400, valid_sets=[lgb.Dataset(Xva, label=yva)],
                        callbacks=[lgb.early_stopping(30, verbose=False)])
    p = booster.predict(Xte, num_iteration=booster.best_iteration)
    return booster, {"test_auc": auc(yte, p), "brier": float(((p - yte) ** 2).mean()), "baseline_brier": float(((ytr.mean() - yte) ** 2).mean()), "best_iter": int(booster.best_iteration)}


def platt_fit(p, y, iters=300, lr=0.5):
    """Platt scaling p' = sigmoid(a*logit(p)+b) fitted by gradient descent on log loss (numpy)."""
    z = np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4))); a, b = 1.0, 0.0
    for _ in range(iters):
        q = 1 / (1 + np.exp(-(a * z + b))); g = q - y
        a -= lr * (g * z).mean(); b -= lr * g.mean()
    return float(a), float(b)


def platt_apply(p, a, b):
    z = np.log(np.clip(p, 1e-4, 1 - 1e-4) / (1 - np.clip(p, 1e-4, 1 - 1e-4)))
    return 1 / (1 + np.exp(-(a * z + b)))


# ---------------------------------------------------------------- per-mode conformal recalibration of the P10-P90 range
def _mode_idx(X):
    from .data import MODES, REGIONS
    return X[:, len(REGIONS):len(REGIONS) + len(MODES)].argmax(1)


def calibrate_quantiles(q, y, mode, level=0.8, min_n=20):
    """Scaled conformal widening per transport mode. Score e = max((q10 - y)/(q50 - q10), (y - q90)/(q90 - q50)); k = the `level`-quantile of e (floored at 0)
    with the finite-sample correction; adjusted q10' = q10 - k (q50 - q10), q90' = q90 + k (q90 - q50). Modes with fewer than min_n calibration points get k = 0."""
    from .data import MODES
    out = {}
    for j, name in enumerate(MODES):
        s = mode == j
        if s.sum() < min_n: out[name] = {"k": 0.0, "n": int(s.sum()), "calibrated": False}; continue
        lo, md, hi = q[s, 0], q[s, 1], q[s, 2]; e = np.maximum((lo - y[s]) / np.maximum(md - lo, 1e-6), (y[s] - hi) / np.maximum(hi - md, 1e-6))
        k = float(max(np.quantile(e, min(level * (1 + 1 / s.sum()), 1.0)), 0.0)); out[name] = {"k": k, "n": int(s.sum()), "calibrated": True}
    return out


def apply_calibration(q, mode, calib):
    from .data import MODES
    q = q.copy(); k = np.array([calib.get(MODES[j], {"k": 0.0})["k"] for j in range(len(MODES))])[mode]
    q[:, 0] = np.maximum(q[:, 0] - k * (q[:, 1] - q[:, 0]), 0.5); q[:, 2] = q[:, 2] + k * (q[:, 2] - q[:, 1]); return q


def coverage_by_mode(q, y, mode):
    from .data import MODES
    return {MODES[j]: {"coverage": float(((y[mode == j] >= q[mode == j, 0]) & (y[mode == j] <= q[mode == j, 2])).mean()), "n": int((mode == j).sum())} for j in range(len(MODES)) if (mode == j).sum() >= 10}


def sample(m, norm, X, n=1500, seed=0):
    """Draws (N, n) of lead time in days from the learned mixture (same sampler as quantiles())."""
    g = torch.Generator().manual_seed(seed); m.eval()
    with torch.no_grad():
        lg, mu, ls = m(torch.tensor((X - norm["mu"]) / norm["sd"], dtype=torch.float32)); comp = torch.multinomial(torch.softmax(lg, 1), n, replacement=True, generator=g); z = torch.randn(len(X), n, generator=g)
        return torch.exp(torch.gather(mu, 1, comp) + torch.gather(ls.exp(), 1, comp) * z).numpy()
