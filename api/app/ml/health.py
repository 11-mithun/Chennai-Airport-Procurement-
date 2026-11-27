"""Phase 5 models, all trained from scratch locally (numpy/PyTorch), no pretrained weights.
  regime clustering  : diagonal GMM on operating settings, k chosen by BIC; sensors normalised per regime
  health-index VAE   : trained on the REFERENCE (first REF cycles of each engine, no failure labels) -> deviation z and health %
  anomaly autoencoder: trained on reference windows; threshold = split-conformal quantile of held-out reference scores
  survival net       : discrete-time hazard network with right-censoring (active engines are censored, removed engines are events)
  conformal trigger  : per-tau offsets that recalibrate the order-trigger quantile net on a calibration slice
  cv RUL selection   : engine-grouped K-fold over LSTM/TCN/Transformer
Hidden truth: engines.fail_cycle is used only by the RUL labels (existing pipeline) and for Spearman evaluation; survival uses the
OBSERVABLE lifecycle (status removed = failure observed, active = censored). Nothing here is exposed raw by the API."""
import numpy as np
import torch
import torch.nn as nn
from scipy.stats import spearmanr
from ..gen.gmm import DiagGMM
from .common import auc

REF = 40          # reference cycles per engine treated as "healthy" (operational definition, no label)
WIN = 30
NB, BW = 30, 5    # survival bins (30 bins x 5 cycles = 150-cycle horizon)


# ---------------------------------------------------------------- regimes
def _gmm_ll(g, X):
    lp = -0.5 * (((X[:, None, :] - g.mu) ** 2) / g.var + np.log(2 * np.pi * g.var)).sum(2) + np.log(g.w)
    m = lp.max(1, keepdims=True)
    return float((m[:, 0] + np.log(np.exp(lp - m).sum(1))).sum())


def fit_regimes(ops_tr, seed=0, kmax=6):
    mu, sd = ops_tr.mean(0), ops_tr.std(0) + 1e-6
    Z = (ops_tr - mu) / sd
    best, bic_tab = None, {}
    for k in range(1, kmax + 1):
        g = DiagGMM(k=k, seed=seed).fit(Z)
        bic = -2 * _gmm_ll(g, Z) + (k * 2 * Z.shape[1] + k - 1) * np.log(len(Z))
        bic_tab[k] = float(bic)
        if best is None or bic < best[0]:
            best = (bic, k, g)
    return {"mu": mu, "sd": sd, "g": best[2], "k": best[1], "bic": bic_tab}


def regime_of(R, ops):
    Z = (ops - R["mu"]) / R["sd"]; g = R["g"]
    lp = -0.5 * (((Z[:, None, :] - g.mu) ** 2) / g.var + np.log(2 * np.pi * g.var)).sum(2) + np.log(g.w)
    return lp.argmax(1)


def regime_stats(R, arrs):
    """Per-regime sensor mean/std from reference cycles of the given engines."""
    S, rg = [], []
    for a in arrs:
        f = a[:REF, 2:]; S.append(f[:, 3:]); rg.append(regime_of(R, f[:, :3]))
    S, rg = np.vstack(S), np.concatenate(rg); k = R["k"]
    gm, gs = S.mean(0), S.std(0) + 1e-6
    mean = np.array([S[rg == j].mean(0) if (rg == j).sum() >= 8 else gm for j in range(k)])
    std = np.array([S[rg == j].std(0) + 1e-6 if (rg == j).sum() >= 8 else gs for j in range(k)])
    return mean, np.maximum(std, 0.05 * gs)


def normalise(R, mean, std, f):
    """f: (T,17) raw features -> (T,14) regime-normalised sensors + regime ids."""
    rg = regime_of(R, f[:, :3])
    return ((f[:, 3:] - mean[rg]) / std[rg]).astype(np.float32), rg


def win_feats(Z):
    """(30,14) -> 42 dims: mean, std, slope per sensor."""
    t = np.arange(len(Z)) - (len(Z) - 1) / 2
    slope = (t[:, None] * (Z - Z.mean(0))).sum(0) / (t ** 2).sum()
    return np.concatenate([Z.mean(0), Z.std(0), slope * WIN]).astype(np.float32)


# ---------------------------------------------------------------- VAE
class VAE(nn.Module):
    def __init__(s, d=14, h=32, z=4):
        super().__init__(); s.enc = nn.Sequential(nn.Linear(d, h), nn.Tanh()); s.mu = nn.Linear(h, z); s.lv = nn.Linear(h, z)
        s.dec = nn.Sequential(nn.Linear(z, h), nn.Tanh(), nn.Linear(h, d))

    def forward(s, x):
        h = s.enc(x); mu, lv = s.mu(h), s.lv(h).clamp(-8, 4)
        zz = mu + torch.randn_like(mu) * torch.exp(0.5 * lv) if s.training else mu
        return s.dec(zz), mu, lv


def train_vae(Z, epochs=300, seed=0, beta=0.1):
    torch.manual_seed(seed); m = VAE(Z.shape[1]); opt = torch.optim.Adam(m.parameters(), lr=3e-3); X = torch.tensor(Z)
    for _ in range(epochs):
        m.train(); opt.zero_grad(); rec, mu, lv = m(X)
        loss = ((rec - X) ** 2).sum(1).mean() + beta * (-0.5 * (1 + lv - mu ** 2 - lv.exp()).sum(1)).mean(); loss.backward(); opt.step()
    return m.eval()


def deviation(vae, Z):
    """Per-row deviation = reconstruction SSE + KL on the posterior mean (deterministic)."""
    with torch.no_grad():
        X = torch.tensor(Z); rec, mu, lv = vae(X)
        return (((rec - X) ** 2).sum(1) + 0.1 * (-0.5 * (1 + lv - mu ** 2 - lv.exp()).sum(1))).numpy()


def smooth(x, k=5):
    c = np.cumsum(np.insert(x, 0, 0.0)); out = np.empty_like(x, dtype=float)
    for i in range(len(x)):
        lo = max(0, i - k + 1); out[i] = (c[i + 1] - c[lo]) / (i + 1 - lo)
    return out


def health_pct(ref_sorted, d):
    """100 x P(healthy-reference deviation >= d): data-driven, 100 = typical reference, ->0 far beyond anything seen healthy."""
    ge = len(ref_sorted) - np.searchsorted(ref_sorted, d, side="left")
    return 100.0 * (ge + 1) / (len(ref_sorted) + 1)


# ---------------------------------------------------------------- anomaly AE
class AE(nn.Module):
    def __init__(s, d=42, h=16, z=6):
        super().__init__(); s.net = nn.Sequential(nn.Linear(d, h), nn.Tanh(), nn.Linear(h, z), nn.Tanh(), nn.Linear(z, h), nn.Tanh(), nn.Linear(h, d))

    def forward(s, x):
        return s.net(x)


def train_ae(F, epochs=400, seed=0):
    torch.manual_seed(seed); m = AE(F.shape[1]); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-4); X = torch.tensor(F)
    for _ in range(epochs):
        opt.zero_grad(); ((m(X) - X) ** 2).mean().backward(); opt.step()
    return m.eval()


def ae_score(ae, F):
    with torch.no_grad():
        X = torch.tensor(F); return ((ae(X) - X) ** 2).mean(1).numpy()


# ---------------------------------------------------------------- survival net
class SurvNet(nn.Module):
    def __init__(s, d, h=64):
        super().__init__(); s.net = nn.Sequential(nn.Linear(d, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, NB))

    def forward(s, x):
        return torch.sigmoid(s.net(x))  # hazard per bin


def surv_samples(Zs, lives, step=2):
    """Rows for every engine/window end t: features, observed time-to-event/censor T (cycles after t), event flag. lives: list of (last_cycle, event)."""
    F, T, E, G = [], [], [], []
    for gi, (Z, (last, ev)) in enumerate(zip(Zs, lives)):
        for t in range(WIN, len(Z) + 1, step):
            F.append(np.concatenate([win_feats(Z[t - WIN: t]), [np.log(t)]])); T.append(last - t); E.append(float(ev)); G.append(gi)
    return np.array(F, np.float32), np.array(T, np.float32), np.array(E, np.float32), np.array(G)


def _masks(T, E):
    b = np.clip(np.ceil(np.maximum(T, 1) / BW).astype(int) - 1, 0, NB)  # bin holding the event/censor time (NB = beyond horizon)
    j = np.arange(NB)[None, :]
    surv = (j < b[:, None]).astype(np.float32)
    ev = ((j == b[:, None]) & (E[:, None] > 0)).astype(np.float32)
    return torch.tensor(surv), torch.tensor(ev)


def surv_loss(net, X, surv, ev):
    h = net(X).clamp(1e-5, 1 - 1e-5)
    return -((surv * torch.log(1 - h)).sum(1) + (ev * torch.log(h)).sum(1)).mean()


def train_surv(Ftr, Ttr, Etr, Fva, Tva, Eva, epochs=300, seed=0):
    torch.manual_seed(seed); mu, sd = Ftr.mean(0), Ftr.std(0) + 1e-6
    net = SurvNet(Ftr.shape[1]); opt = torch.optim.Adam(net.parameters(), lr=3e-3, weight_decay=1e-4)
    X, Xv = torch.tensor((Ftr - mu) / sd), torch.tensor((Fva - mu) / sd); s, e = _masks(Ttr, Etr); sv, ev = _masks(Tva, Eva)
    best, bs = 1e9, None
    for _ in range(epochs):
        net.train(); opt.zero_grad(); surv_loss(net, X, s, e).backward(); opt.step(); net.eval()
        with torch.no_grad():
            v = float(surv_loss(net, Xv, sv, ev))
        if v < best:
            best, bs = v, {k: z.clone() for k, z in net.state_dict().items()}
    net.load_state_dict(bs)
    return net, {"mu": mu, "sd": sd}, {"val_nll": best}


def surv_curve(net, norm, F):
    """(N, NB+1) survival S(0)=1, S(bin edges)."""
    net.eval()
    with torch.no_grad():
        h = net(torch.tensor((F - norm["mu"]) / norm["sd"], dtype=torch.float32)).numpy()
    return np.concatenate([np.ones((len(h), 1)), np.cumprod(1 - h, 1)], 1)


def eval_surv(net, norm, F, T, E, seed=0):
    S = surv_curve(net, norm, F); et = (S[:, :-1] * BW).sum(1)  # restricted mean survival time
    rng = np.random.default_rng(seed); i, j = rng.integers(0, len(F), 6000), rng.integers(0, len(F), 6000)
    ok = (E[i] > 0) & (T[i] < T[j]); conc = float(((et[i] < et[j])[ok]).mean()) if ok.sum() else float("nan")
    out = {"c_index": conc, "n_pairs": int(ok.sum()), "n": int(len(F)), "event_rate": float(E.mean())}
    for h in (15, 30, 60):
        k = h // BW; known = (E > 0) & (T <= h) | (T > h)  # outcome at horizon h is known
        y = ((E > 0) & (T <= h))[known].astype(float); p = 1 - S[known, k]
        base = y.mean() if len(y) else 0.0
        bs, bb = float(((p - y) ** 2).mean()) if len(y) else float("nan"), float(((base - y) ** 2).mean()) if len(y) else float("nan")
        out[f"brier_{h}"], out[f"brier_base_{h}"] = bs, bb
    return out


# ---------------------------------------------------------------- conformal trigger recalibration
def conformal_offsets(Q, y, taus):
    """Split-conformal quantile recalibration: per-tau offset = empirical tau-quantile of residuals y - q_tau(x) on a calibration slice."""
    return np.array([np.quantile(y - Q[:, i], t) for i, t in enumerate(taus)], np.float32)


# ---------------------------------------------------------------- training entry points
def train_suite(eng, tr_ids, va_ids, te_ids, status, seed=0, quick=False):
    """eng: {id: {'fail','arr'}} from data.engine_arrays; status: {id: ('removed'|'active')}. Returns (artifact dict, metrics dict)."""
    arrs = lambda ids: [eng[i]["arr"] for i in ids if len(eng[i]["arr"]) > REF]
    A_tr, A_va, A_te = arrs(tr_ids), arrs(va_ids), arrs(te_ids)
    ops = np.vstack([a[:REF, 2:5] for a in A_tr])
    R = fit_regimes(ops, seed)
    mean, std = regime_stats(R, A_tr)
    Zs = lambda A: [normalise(R, mean, std, a[:, 2:])[0] for a in A]
    Z_tr, Z_va, Z_te = Zs(A_tr), Zs(A_va), Zs(A_te)
    met = {"n_engines_train": len(A_tr), "n_engines_val": len(A_va), "n_engines_test": len(A_te), "regimes_k": R["k"], "regimes_bic": R["bic"]}

    # health VAE
    vae = train_vae(np.vstack([z[:REF] for z in Z_tr]), epochs=120 if quick else 300, seed=seed)
    ref_pool = np.vstack([z[:REF] for z in (Z_va or Z_tr)])
    ref_dev = np.sort(deviation(vae, ref_pool))
    rho, dd = [], []
    for z, a in zip(Z_te, A_te):
        d = smooth(deviation(vae, z)); life = np.arange(len(z))
        dd.append((d, life / max(len(z) - 1, 1)))
    if dd:
        x = np.concatenate([d for d, _ in dd]); u = np.concatenate([l for _, l in dd])
        met["vae_spearman_dev_vs_life_fraction"] = float(spearmanr(x, u)[0])
        met["vae_dev_ratio_late_over_ref"] = float(np.median(x[u > 0.8]) / max(np.median(ref_dev), 1e-9)) if (u > 0.8).any() else float("nan")

    # anomaly AE on reference windows
    def ref_windows(Zl, lo=WIN, hi=REF + 20):
        return [win_feats(z[t - WIN: t]) for z in Zl for t in range(lo, min(hi, len(z)) + 1)]
    Ftr_ref = np.array(ref_windows(Z_tr), np.float32); fmu, fsd = Ftr_ref.mean(0), Ftr_ref.std(0) + 1e-6
    ae = train_ae((Ftr_ref - fmu) / fsd, epochs=150 if quick else 400, seed=seed)
    Fva_ref = np.array(ref_windows(Z_va or Z_tr), np.float32)
    s_ref = np.sort(ae_score(ae, (Fva_ref - fmu) / fsd)); alpha = 0.05
    k = int(np.ceil((len(s_ref) + 1) * (1 - alpha))) - 1; thr = float(s_ref[min(k, len(s_ref) - 1)])
    if A_te:
        healthy, late = [], []
        for z in Z_te:
            for t in range(WIN, len(z) + 1):
                (healthy if t <= REF + 20 else late if len(z) - t <= 30 else []).append(win_feats(z[t - WIN: t]))
        if healthy and late:
            sh, sl = ae_score(ae, (np.array(healthy) - fmu) / fsd), ae_score(ae, (np.array(late) - fmu) / fsd)
            met.update(ae_auroc_late_vs_healthy=auc(np.r_[np.zeros(len(sh)), np.ones(len(sl))], np.r_[sh, sl]), ae_fpr_healthy_test=float((sh > thr).mean()),
                       ae_tpr_last30_test=float((sl > thr).mean()), ae_alpha=alpha, ae_n_ref_cal=int(len(s_ref)))

    # survival net (censoring from observable lifecycle)
    def lives(ids):
        out = []
        for i in ids:
            if len(eng[i]["arr"]) > REF:
                last = int(eng[i]["arr"][-1, 0]); out.append((last, status[i] == "removed"))
        return out
    Ftr, Ttr, Etr, _ = surv_samples(Z_tr, lives(tr_ids)); Fva, Tva, Eva, _ = surv_samples(Z_va or Z_tr, lives(va_ids) if Z_va else lives(tr_ids))
    Fte, Tte, Ete, _ = surv_samples(Z_te, lives(te_ids)) if Z_te else (None,) * 4
    net, snorm, h = train_surv(Ftr, Ttr, Etr, Fva, Tva, Eva, epochs=120 if quick else 300, seed=seed)
    met["surv_val_nll"] = h["val_nll"]
    if Fte is not None and len(Fte):
        met.update({"surv_" + k: v for k, v in eval_surv(net, snorm, Fte, Tte, Ete, seed).items()})
    art = {"vae": vae.state_dict(), "ae": ae.state_dict(), "surv": net.state_dict(), "surv_d": int(Ftr.shape[1]),
           "regime": {"mu": R["mu"].tolist(), "sd": R["sd"].tolist(), "k": R["k"], "w": R["g"].w.tolist(), "gmu": R["g"].mu.tolist(), "gvar": R["g"].var.tolist(),
                      "smean": mean.tolist(), "sstd": std.tolist()},
           "ref_dev": ref_dev.tolist(), "ae_norm": {"mu": fmu.tolist(), "sd": fsd.tolist(), "thr": thr, "ref": s_ref.tolist()},
           "surv_norm": {"mu": snorm["mu"].tolist(), "sd": snorm["sd"].tolist()}}
    return art, met


def rul_cv(eng, ids, archs, rulm, windows_fn, k=3, epochs=8, seed=0):
    """Engine-grouped K-fold RMSE per architecture (selection criterion for the production RUL alias)."""
    ids = sorted(ids); rng = np.random.default_rng(seed); perm = [ids[i] for i in rng.permutation(len(ids))]
    folds = [perm[i::k] for i in range(k)]; res = {a: [] for a in archs}
    for f in range(k):
        va = folds[f]; tr = [i for g in range(k) if g != f for i in folds[g]]
        if not va or not tr:
            continue
        Xtr, ytr, _ = windows_fn(eng, tr); Xva, yva, _ = windows_fn(eng, va)
        mu, sd = Xtr.mean((0, 1)), Xtr.std((0, 1)) + 1e-6
        Xtr, Xva = ((Xtr - mu) / sd).astype(np.float32), ((Xva - mu) / sd).astype(np.float32)
        for a in archs:
            m, _h = rulm.train(a, Xtr, ytr, Xva, yva, epochs=epochs, seed=seed)
            res[a].append(rulm.metrics(yva, rulm.predict(m, Xva))["rmse"])
    return {a: {"cv_rmse": float(np.mean(v)) if v else float("nan"), "folds": [float(x) for x in v]} for a, v in res.items()}


# ---------------------------------------------------------------- runtime scorer
class HealthScorer:
    def __init__(self, ck):
        r = ck["regime"]; g = DiagGMM(k=r["k"]); g.w, g.mu, g.var = np.array(r["w"]), np.array(r["gmu"]), np.array(r["gvar"])
        self.R = {"mu": np.array(r["mu"]), "sd": np.array(r["sd"]), "k": r["k"], "g": g}
        self.mean, self.std = np.array(r["smean"]), np.array(r["sstd"])
        self.vae = VAE(); self.vae.load_state_dict(ck["vae"]); self.vae.eval()
        self.ae = AE(); self.ae.load_state_dict(ck["ae"]); self.ae.eval()
        self.surv = SurvNet(ck["surv_d"]); self.surv.load_state_dict(ck["surv"]); self.surv.eval()
        self.ref_dev = np.array(ck["ref_dev"]); self.an = ck["ae_norm"]; self.sn = {k: np.array(v, np.float32) for k, v in ck["surv_norm"].items()}

    def zlast(self, f, k=10):
        """Mean regime-normalised sensor deviation over the last k cycles (input to fault-mode discovery)."""
        Z, _rg = normalise(self.R, self.mean, self.std, f.astype(np.float64)); return Z[-k:].mean(0)

    def infer(self, f):
        """f: (T>=30, 17) raw features of one engine (chronological). Returns dict for the latest cycle."""
        Z, rg = normalise(self.R, self.mean, self.std, f.astype(np.float64))
        dev = float(smooth(deviation(self.vae, Z))[-1])
        wf = win_feats(Z[-WIN:]); score = float(ae_score(self.ae, ((wf - np.array(self.an["mu"])) / np.array(self.an["sd"]))[None].astype(np.float32))[0])
        sf = np.concatenate([wf, [np.log(len(f))]])[None].astype(np.float32); S = surv_curve(self.surv, self.sn, sf)[0]
        med = next((i * BW for i in range(len(S)) if S[i] <= 0.5), None)
        return {"regime": int(rg[-1]), "deviation": dev, "health_pct": float(health_pct(self.ref_dev, dev)), "anomaly_score": score,
                "anomaly_threshold": self.an["thr"], "anomaly": bool(score > self.an["thr"]),
                "survival": {"bin_cycles": BW, "S": [round(float(x), 4) for x in S]}, "surv_median_cycles": med}
