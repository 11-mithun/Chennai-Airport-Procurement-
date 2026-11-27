"""Phase 6, Zone 3 models (all trained locally; numpy/scipy/PyTorch only).
  spof / risk propagation : betweenness + cut vertices + noisy-OR propagation with a transmission weight LEARNED from receipts
  quality index           : Poisson-Gamma empirical-Bayes defect rate per supplier, validated chronologically vs the global rate
  AD dual encoder         : two hashed-n-gram towers trained with in-batch InfoNCE; matches a pasted notice to part descriptions
  demand forecaster       : N-HiTS-style pooled MLP (Poisson head) vs TSB and mean baselines on sparse weekly demand
  rotable turnaround      : right-censored lognormal per shop with empirical-Bayes shrinkage + newsvendor pool size
Every metric is on GENERATED data and is reported honestly in docs/MODEL_REPORT.md."""
import zlib
from collections import deque
import numpy as np
import torch
import torch.nn as nn
from scipy.optimize import minimize
from scipy.special import gammaln, ndtr
from scipy.stats import poisson

# ------------------------------------------------------------------ graph: SPOF + risk propagation
def _adj(ids, edges):
    A = {i: set() for i in ids}
    for p, c in edges:
        if p in A and c in A and p != c:
            A[p].add(c); A[c].add(p)
    return A


def betweenness(A):
    """Brandes (undirected, unweighted), normalised to [0,1]."""
    bc = dict.fromkeys(A, 0.0)
    for s in A:
        S, P, sig, dist, Q = [], {v: [] for v in A}, dict.fromkeys(A, 0.0), dict.fromkeys(A, -1), deque([s]); sig[s], dist[s] = 1.0, 0
        while Q:
            v = Q.popleft(); S.append(v)
            for w in A[v]:
                if dist[w] < 0: dist[w] = dist[v] + 1; Q.append(w)
                if dist[w] == dist[v] + 1: sig[w] += sig[v]; P[w].append(v)
        dl = dict.fromkeys(A, 0.0)
        while S:
            w = S.pop()
            for v in P[w]: dl[v] += sig[v] / sig[w] * (1 + dl[w])
            if w != s: bc[w] += dl[w]
    n = len(A); norm = (n - 1) * (n - 2) if n > 2 else 1.0
    return {v: b / norm for v, b in bc.items()}


def cut_vertices(A):
    """Articulation points (iterative DFS). Also returns, per cut vertex, the size of the largest component its removal strands."""
    disc, low, cuts, t = {}, {}, set(), [0]
    for r in A:
        if r in disc: continue
        disc[r] = low[r] = t[0]; t[0] += 1; stack = [(r, None, iter(A[r]))]; rc = 0
        while stack:
            v, par, it = stack[-1]
            for w in it:
                if w == par: continue
                if w in disc: low[v] = min(low[v], disc[w])
                else:
                    disc[w] = low[w] = t[0]; t[0] += 1; stack.append((w, v, iter(A[w])))
                    if v == r: rc += 1
                    break
            else:
                stack.pop()
                if stack:
                    u = stack[-1][0]; low[u] = min(low[u], low[v])
                    if u != r and low[v] >= disc[u]: cuts.add(u)
        if rc > 1: cuts.add(r)
    return cuts


def stranded(A, v):
    """Nodes cut off from the largest remaining component if v is removed (0 for non-cut vertices)."""
    rest = {x for x in A if x != v}; seen, comps = set(), []
    for s in rest:
        if s in seen: continue
        comp, q = {s}, deque([s]); seen.add(s)
        while q:
            a = q.popleft()
            for b in A[a]:
                if b != v and b not in seen: seen.add(b); comp.add(b); q.append(b)
        comps.append(len(comp))
    return int(sum(comps) - max(comps)) if comps else 0


def learn_transmission(late_by_bucket, edges):
    """Edge transmission w = mean over edges of the (clipped) correlation between parent and child lateness across time buckets.
    late_by_bucket: {supplier_id: np.array(rate per bucket)}. Returns (w, n_edges_used)."""
    cs = []
    for p, c in edges:
        a, b = late_by_bucket.get(p), late_by_bucket.get(c)
        if a is None or b is None or len(a) < 4 or a.std() < 1e-9 or b.std() < 1e-9: continue
        cs.append(float(np.corrcoef(a, b)[0, 1]))
    return (float(np.clip(np.mean(cs), 0.0, 1.0)) if cs else 0.0), len(cs)


def propagate(ids, edges, p_own, w):
    """Noisy-OR propagation down the (parent -> child) DAG: risk_i = 1 - (1-p_i) * prod_parents (1 - w * risk_parent). Iterated to a fixed point."""
    parents = {i: [] for i in ids}
    for p, c in edges:
        if p in parents and c in parents and p != c: parents[c].append(p)
    r = dict(p_own)
    for _ in range(len(ids) + 1):
        new = {i: 1 - (1 - p_own[i]) * float(np.prod([1 - w * r[p] for p in parents[i]] or [1.0])) for i in ids}
        if max(abs(new[i] - r[i]) for i in ids) < 1e-9: r = new; break
        r = new
    return r


# ------------------------------------------------------------------ quality index (Poisson-Gamma EB)
def _eb_gamma(counts, expo):
    """Fit Gamma(a, b) prior on supplier defect rates by marginal likelihood of NegBin counts; returns (a, b)."""
    counts, expo = np.asarray(counts, float), np.asarray(expo, float)
    def nll(th):
        a, b = np.exp(th)
        return -float((gammaln(counts + a) - gammaln(a) - gammaln(counts + 1) + a * np.log(b / (b + expo)) + counts * np.log(expo / (b + expo))).sum())
    r = minimize(nll, np.log([2.0, max(expo.mean(), 1.0) / max(counts.mean(), 1e-3) / 2 + 1e-3]), method="Nelder-Mead", options={"maxiter": 400})
    return tuple(float(x) for x in np.exp(r.x))


def quality_index(per_sup_tr, per_sup_te):
    """per_sup_*: {sid: (defects, receipts)}. Fit on tr, report skill on te: Poisson deviance of EB-shrunk rate vs the global rate."""
    ids = [s for s in per_sup_tr if per_sup_tr[s][1] > 0]
    d, n = np.array([per_sup_tr[s][0] for s in ids], float), np.array([per_sup_tr[s][1] for s in ids], float)
    g = d.sum() / max(n.sum(), 1.0); a, b = _eb_gamma(d, n) if len(ids) >= 5 else (1e6 * g, 1e6)
    def dev(rate_fn):
        tot = 0.0
        for s in ids:
            y, e = per_sup_te.get(s, (0, 0))
            if e <= 0: continue
            mu = max(rate_fn(s) * e, 1e-9); tot += 2 * ((y * np.log(max(y, 1e-9) / mu) if y > 0 else 0) - (y - mu))
        return tot
    eb = {s: (a + per_sup_tr[s][0]) / (b + per_sup_tr[s][1]) for s in ids}
    raw = {s: per_sup_tr[s][0] / max(per_sup_tr[s][1], 1) for s in ids}
    d_eb, d_g, d_raw = dev(lambda s: eb[s]), dev(lambda s: g), dev(lambda s: max(raw[s], 1e-6))
    return {"prior_a": a, "prior_b": b, "global_rate": g, "dev_eb": d_eb, "dev_global": d_g, "dev_raw": d_raw,
            "skill_vs_global": 1 - d_eb / d_g if d_g > 0 else 0.0, "informative": bool(d_g > 0 and 1 - d_eb / d_g >= 0.01), "n_suppliers": len(ids)}


# ------------------------------------------------------------------ AD / part dual encoder
NB = 4096


def hash_vec(text: str) -> np.ndarray:
    t = " " + "".join(ch if ch.isalnum() else " " for ch in text.lower()).strip() + " "
    v = np.zeros(NB, np.float32)
    for w in t.split():
        v[zlib.crc32(("w:" + w).encode()) % NB] += 1.0
    for n in (3, 4):
        for i in range(len(t) - n + 1):
            v[zlib.crc32(("c:" + t[i:i + n]).encode()) % NB] += 0.5
    return v / (np.linalg.norm(v) + 1e-9)


class Tower(nn.Module):
    def __init__(s, h=96, d=32):
        super().__init__(); s.net = nn.Sequential(nn.Linear(NB, h), nn.Tanh(), nn.Linear(h, d))

    def forward(s, x):
        return nn.functional.normalize(s.net(x), dim=1)


class DualEncoder(nn.Module):
    def __init__(s):
        super().__init__(); s.ad, s.part = Tower(), Tower()


def part_text(pn, family, crit, rotable):
    return f"{pn} {family} assembly criticality {crit} {'rotable repairable' if rotable else 'expendable consumable'}"


def make_notice(pn, family, rng):
    """Synthetic airworthiness-notice text (BOOTSTRAP PRIOR). 35% name only the family (ambiguous), 10% mangle the part number."""
    sym = rng.choice(["fatigue cracking", "seal leakage", "excessive wear", "corrosion", "chafing", "overheat damage"])
    pre = rng.choice(["Airworthiness notice:", "AD:", "Service bulletin:", "Mandatory inspection:"])
    ref = ""
    if rng.random() > 0.35:
        p = pn
        if rng.random() < 0.10 and len(p) > 2:
            i = int(rng.integers(1, len(p) - 1)); p = p[:i] + p[i + 1] + p[i] + p[i + 2:]
        ref = f" part number {p.replace('-', ' ') if rng.random() < 0.3 else p}"
    return f"{pre} inspect {family} assemblies{ref} for {sym}. Repeat every {int(rng.integers(5, 40)) * 100} flight cycles."


def train_dual(parts, seed=0, epochs=60, n_notices=6, quick=False):
    """parts: [(pid, pn, family, crit, rotable)]. Parts are split 80/20 BY PART: held-out part numbers test generalisation to unseen P/Ns."""
    rng = np.random.default_rng(seed); torch.manual_seed(seed)
    idx = rng.permutation(len(parts)); cut = max(int(len(parts) * 0.8), 1); tr_i, te_i = idx[:cut], idx[cut:]
    P = np.stack([hash_vec(part_text(*p[1:])) for p in parts]).astype(np.float32)
    def notices(ix, k):
        rows, tgt = [], []
        for i in ix:
            for _ in range(k): rows.append(hash_vec(make_notice(parts[i][1], parts[i][2], rng))); tgt.append(i)
        return np.stack(rows).astype(np.float32), np.array(tgt)
    Atr, ytr = notices(tr_i, n_notices); Ate, yte = notices(te_i, 3) if len(te_i) else (Atr[:0], ytr[:0])
    m = DualEncoder(); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-5); Pt = torch.tensor(P)
    for ep in range(epochs if not quick else max(epochs // 3, 10)):
        perm = rng.permutation(len(Atr))
        for b in range(0, len(perm), 128):
            sel = perm[b:b + 128]; ia = torch.tensor(Atr[sel]); y = torch.tensor(ytr[sel])
            za = m.ad(ia); zp = m.part(Pt[tr_i]); logits = za @ zp.T / 0.1
            tgt = torch.tensor([int(np.where(tr_i == t)[0][0]) for t in y.numpy()])
            loss = nn.functional.cross_entropy(logits, tgt); opt.zero_grad(); loss.backward(); opt.step()
    m.eval(); met = {"n_parts": len(parts), "n_train_parts": int(len(tr_i)), "n_test_parts": int(len(te_i))}
    with torch.no_grad():
        Z = m.part(Pt).numpy()
        if len(Ate):
            S = m.ad(torch.tensor(Ate)).numpy() @ Z.T; rank = (S > S[np.arange(len(yte)), yte][:, None]).sum(1) + 1
            fam = np.array([p[2] for p in parts]); same = np.array([(fam == fam[t]).sum() for t in yte])
            met.update(recall_at_5=float((rank <= 5).mean()), recall_at_1=float((rank == 1).mean()), mrr=float((1 / rank).mean()),
                       random_recall_at_5=float(np.mean(np.minimum(5, len(parts)) / len(parts))), mean_family_size=float(same.mean()),
                       n_test_notices=int(len(yte)), search_space=int(len(parts)))
    return m, met


# ------------------------------------------------------------------ demand forecasting
L, H = 8, 4


class NHiTSLite(nn.Module):
    """Pooled MLP over [lookback counts at 3 pooling scales + static features] -> Poisson rate for the next H weeks."""
    def __init__(s, d_static=2, h=48):
        super().__init__(); s.net = nn.Sequential(nn.Linear(L + L // 2 + L // 4 + d_static, h), nn.ReLU(), nn.Linear(h, h), nn.ReLU(), nn.Linear(h, 1))

    def forward(s, x, st):
        p2 = x.reshape(len(x), L // 2, 2).mean(2); p4 = x.reshape(len(x), L // 4, 4).mean(2)
        return nn.functional.softplus(s.net(torch.cat([x, p2, p4, st], 1))).squeeze(1) * H + 1e-4


def tsb(series, a=0.1, b=0.1):
    """Teunter-Syntetos-Babai: smoothed demand probability x smoothed size when demand occurs. Returns weekly rate."""
    p, z = float((series > 0).mean()), float(series[series > 0].mean()) if (series > 0).any() else 0.0
    for y in series:
        p = p + b * ((y > 0) - p)
        if y > 0: z = z + a * (y - z)
    return p * z


def windows(S, static):
    X, T, ST = [], [], []
    for i, s in enumerate(S):
        for t in range(L, len(s) - H + 1):
            X.append(s[t - L:t]); T.append(s[t:t + H].sum()); ST.append(static[i])
    return np.array(X, np.float32), np.array(T, np.float32), np.array(ST, np.float32)


def pdev(y, mu):
    mu = np.maximum(mu, 1e-6); return float(np.mean(2 * (np.where(y > 0, y * np.log(np.maximum(y, 1e-9) / mu), 0) - (y - mu))))


def train_demand(S, static, seed=0, epochs=250):
    """S: list of weekly count arrays (same length). Chronological split: last 30% of window ends = test. Returns (model, metrics)."""
    torch.manual_seed(seed); n = min(len(s) for s in S)
    if n < L + H + 10: return None, {"skipped": f"only {n} weeks of history", "weeks": n}
    S = [s[-n:] for s in S]; cut = int((n - L - H) * 0.7) + L
    tr = [s[:cut + H] for s in S]; Xtr, Ttr, STtr = windows(tr, static)
    Xte, Tte, STte = [], [], []
    for i, s in enumerate(S):
        for t in range(cut + H, n - H + 1): Xte.append(s[t - L:t]); Tte.append(s[t:t + H].sum()); STte.append(static[i])
    Xte, Tte, STte = np.array(Xte, np.float32), np.array(Tte, np.float32), np.array(STte, np.float32)
    m = NHiTSLite(static.shape[1]); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-4)
    X, T, ST = map(torch.tensor, (Xtr, Ttr, STtr))
    for _ in range(epochs):
        opt.zero_grad(); mu = m(X, ST); loss = (mu - T * torch.log(mu)).mean(); loss.backward(); opt.step()
    m.eval()
    with torch.no_grad(): mu_nn = m(torch.tensor(Xte), torch.tensor(STte)).numpy()
    mu_mean = Xte.mean(1) * H
    mu_tsb = np.array([tsb(x) * H for x in Xte])
    met = {"weeks": n, "n_test_windows": int(len(Tte)), "pdev_nn": pdev(Tte, mu_nn), "pdev_tsb": pdev(Tte, mu_tsb), "pdev_mean": pdev(Tte, mu_mean),
           "mae_nn": float(np.abs(Tte - mu_nn).mean()), "mae_tsb": float(np.abs(Tte - mu_tsb).mean()), "mae_mean": float(np.abs(Tte - mu_mean).mean()),
           "zero_rate": float((Tte == 0).mean())}
    met["best"] = min(("nn", "tsb", "mean"), key=lambda k: met[f"pdev_{k}"])
    return m, met


# ------------------------------------------------------------------ rotable turnaround
def fit_lognormal_censored(t_obs, t_cens):
    """MLE of lognormal (mu, sigma) with right-censoring. Returns (mu, sigma)."""
    a, c = np.log(np.maximum(np.asarray(t_obs, float), 0.5)), np.log(np.maximum(np.asarray(t_cens, float), 0.5))
    if len(a) < 2: return (float(a.mean()) if len(a) else 3.0), 0.5
    def nll(th):
        mu, s = th[0], np.exp(th[1]); z = (a - mu) / s; ll = (-0.5 * z ** 2 - np.log(s)).sum()
        if len(c): ll += np.log(np.maximum(1 - ndtr((c - mu) / s), 1e-12)).sum()
        return -ll
    r = minimize(nll, [a.mean(), np.log(a.std() + 0.1)], method="Nelder-Mead"); return float(r.x[0]), float(np.exp(r.x[1]))


def turnaround_by_shop(rows):
    """rows: [(shop, turnaround_or_None, open_age)] -> {shop: dict(mu,sigma,median,p90,n,n_open,shrunk_mu)}; shrinks mu toward the pooled mu with strength n/(n+k)."""
    shops = sorted({r[0] for r in rows}); allo = [r[1] for r in rows if r[1] is not None]; allc = [r[2] for r in rows if r[1] is None]
    pmu, psd = fit_lognormal_censored(allo, allc); out = {}
    for s in shops:
        o = [r[1] for r in rows if r[0] == s and r[1] is not None]; c = [r[2] for r in rows if r[0] == s and r[1] is None]
        mu, sd = fit_lognormal_censored(o, c); n = len(o); k = 5.0; sh = (n * mu + k * pmu) / (n + k); sds = (n * sd + k * psd) / (n + k)
        out[s] = {"n": n, "n_open": len(c), "mu": mu, "sigma": sd, "shrunk_mu": sh, "median": float(np.exp(sh)), "p90": float(np.exp(sh + 1.2816 * sds))}
    return out, {"pooled_mu": pmu, "pooled_sigma": psd}


def pool_size(rate_per_day, turnaround_days, service):
    """Newsvendor spares: smallest s with Poisson(rate x turnaround) CDF >= service level."""
    lam = max(rate_per_day * turnaround_days, 1e-9); return int(poisson.ppf(min(max(service, 0.5), 0.999), lam))
