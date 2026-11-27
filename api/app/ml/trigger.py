"""Order-timing model. A quantile network learns the distribution of GAP = (true remaining life) - (actual lead time)
from predicted RUL + predicted lead-time distribution. The order recommendation then reads a quantile of that LEARNED
distribution at the critical ratio c_hold/(c_hold+c_aog) (newsvendor decision theory over a learned distribution)."""
import numpy as np
import torch
import torch.nn as nn
from . import rul as rulm, leadtime as ltm
from .common import pinball

CAP = rulm.CAP
TAUS = np.round(np.arange(0.02, 0.99, 0.02), 2)


class QNet(nn.Module):
    def __init__(s, d, h=64):
        super().__init__(); s.net = nn.Sequential(nn.Linear(d + 1, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, 1))

    def forward(s, x, tau):
        return s.net(torch.cat([x, tau[:, None]], 1)).squeeze(-1)


def features(rul_mean, rul_std, lq, crit, price, qty):
    return np.column_stack([rul_mean, rul_std, lq[:, 0], lq[:, 1], lq[:, 2], crit, np.log(price), qty]).astype(np.float32)


def build_gap(eng, rows, Xlead, rul_model, rul_norm, lead_model, lead_norm, window=30, cap=125):
    idx, wins, truth = [], [], []
    for i, r in enumerate(rows):
        if r["eid"] is None or r["lead"] is None or r["eid"] not in eng:
            continue
        a = eng[r["eid"]]["arr"]; hit = np.where(a[:, 1] == r["day"])[0]
        if len(hit) == 0 or hit[0] < window - 1:
            continue
        t = hit[0]; wins.append(a[t - window + 1: t + 1, 2:]); idx.append(i)
        truth.append(max(0, min(eng[r["eid"]]["fail"] - a[t, 0], cap)))
    if not idx:
        return None
    W = ((np.array(wins, np.float32) - rul_norm["mean"]) / rul_norm["std"]).astype(np.float32)
    m, s = rulm.predict(rul_model, W, mc=10)
    lq = ltm.quantiles(lead_model, lead_norm, Xlead[idx])
    sel = [rows[i] for i in idx]
    F = features(m, s, lq, [r["crit"] for r in sel], [r["price"] for r in sel], [r["qty"] for r in sel])
    y = np.array(truth, np.float32) - np.array([r["lead"] for r in sel], np.float32)
    return F, y, np.array([r["day"] for r in sel])


def train_qnet(Ftr, ytr, Fva, yva, epochs=250, seed=0):
    torch.manual_seed(seed)
    mu, sd = Ftr.mean(0), Ftr.std(0) + 1e-6
    net = QNet(Ftr.shape[1]); opt = torch.optim.Adam(net.parameters(), lr=3e-3)
    X, y = torch.tensor((Ftr - mu) / sd), torch.tensor(ytr / 50.0)
    Xv, yv = torch.tensor((Fva - mu) / sd), torch.tensor(yva / 50.0)
    best, bs = 1e9, None
    for _ in range(epochs):
        net.train(); opt.zero_grad()
        tau = torch.rand(len(X)); pinball(net(X, tau), y, tau).backward(); opt.step()
        net.eval()
        with torch.no_grad():
            tv = torch.rand(len(Xv), generator=torch.Generator().manual_seed(1)); v = float(pinball(net(Xv, tv), yv, tv))
        if v < best:
            best, bs = v, {k: z.clone() for k, z in net.state_dict().items()}
    net.load_state_dict(bs)
    return net, {"mu": mu, "sd": sd}, {"val_pinball": best}


def predict_q(net, norm, F, taus, delta=None):
    """delta: optional conformal offsets defined on TAUS (gap days); interpolated to the requested taus."""
    net.eval(); X = torch.tensor((F - norm["mu"]) / norm["sd"], dtype=torch.float32)
    out = []
    with torch.no_grad():
        for t in taus:
            out.append(net(X, torch.full((len(X),), float(t))).numpy() * 50.0)
    Q = np.stack(out, 1)
    if delta is not None:
        Q = Q + np.interp(np.asarray(taus, float), TAUS, np.asarray(delta, float))[None, :]
    return Q  # (N, len(taus)) gap days


def eval_qnet(net, norm, F, y, ytr, delta=None):
    q = np.sort(predict_q(net, norm, F, [0.1, 0.5, 0.9], delta), 1)
    cov = {f"cal_{t}": float((y < q[:, i]).mean()) for i, t in enumerate([0.1, 0.5, 0.9])}
    base = {t: np.quantile(ytr, t) for t in (0.1, 0.5, 0.9)}
    pb = lambda p, t: float(np.maximum(t * (y - p), (t - 1) * (y - p)).mean())
    return {**cov, "pinball_model": float(np.mean([pb(q[:, i], t) for i, t in enumerate((.1, .5, .9))])),
            "pinball_unconditional": float(np.mean([pb(base[t], t) for t in (.1, .5, .9)]))}


def recommend(net, norm, F, c_aog: float, c_hold: float, delta=None):
    """Wait-days before ordering and P(AOG if ordered now), for each row of F."""
    tau = c_hold / (c_hold + c_aog)
    Q = np.sort(predict_q(net, norm, F, TAUS, delta), 1)
    q_tau = np.array([np.interp(tau, TAUS, r) for r in Q])
    p_now = np.array([float(np.interp(0.0, r, TAUS, left=0.0, right=1.0)) for r in Q])
    return {"tau": float(tau), "wait_days": np.maximum(0, np.floor(q_tau)).astype(int), "gap_quantile_days": q_tau, "p_aog_if_order_now": p_now}
