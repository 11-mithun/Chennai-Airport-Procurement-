"""GraphSAGE (dense, from scratch) for hidden sub-tier supplier link prediction. PU setting: observed links are
positives; unobserved tier-adjacent pairs are unlabeled. Hidden truth is used ONLY to report recovery metrics."""
import numpy as np
import torch
import torch.nn as nn
from ..gen.bootstrap import REGIONS
from .common import auc


def node_data(conn):
    S = [dict(r) for r in conn.execute("SELECT id,region,tier,base_lead_days FROM suppliers ORDER BY id").fetchall()]
    ontime = {r[0]: (r[1], r[2]) for r in conn.execute(
        "SELECT p.supplier_id,SUM(r.lead_days<=s.promised_day-s.dispatch_day),COUNT(*) FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments s ON s.po_id=p.id GROUP BY 1").fetchall()}
    idx = {s["id"]: i for i, s in enumerate(S)}
    X = []
    for s in S:
        reg = np.zeros(len(REGIONS)); reg[REGIONS.index(s["region"])] = 1
        t = np.zeros(3); t[s["tier"] - 1] = 1
        ok, n = ontime.get(s["id"], (0, 0))
        X.append(np.concatenate([reg, t, [np.log(s["base_lead_days"]), (ok + 1) / (n + 2), np.log1p(n)]]))
    X = np.array(X, np.float32); X = (X - X.mean(0)) / (X.std(0) + 1e-6)
    tier = np.array([s["tier"] for s in S])
    return S, idx, X, tier


def links(conn, idx):
    obs, hid = [], []
    for p, c, o in conn.execute("SELECT parent_id,child_id,observed FROM supplier_links").fetchall():
        (obs if o else hid).append((idx[p], idx[c]))
    return np.array(obs).reshape(-1, 2), np.array(hid).reshape(-1, 2)


class SAGE(nn.Module):
    def __init__(s, d, h=32):
        super().__init__()
        s.a1, s.b1, s.a2, s.b2 = nn.Linear(d, h), nn.Linear(d, h), nn.Linear(h, h), nn.Linear(h, h)
        s.dec = nn.Sequential(nn.Linear(2 * h + 2, h), nn.ReLU(), nn.Linear(h, 1))

    def encode(s, X, A):
        deg = A.sum(1, keepdim=True) + 1e-9
        h = torch.relu(s.a1(X) + s.b1(A @ X / deg))
        return torch.relu(s.a2(h) + s.b2(A @ h / deg))

    def score(s, h, pairs, extra):
        hu, hv = h[pairs[:, 0]], h[pairs[:, 1]]
        return s.dec(torch.cat([hu * hv, (hu - hv).abs(), extra], 1)).squeeze(-1)


def adj(n, edges):
    A = torch.zeros(n, n)
    for p, c in edges:
        A[p, c] = A[c, p] = 1.0
    return A


def regions(S):
    return np.array([REGIONS.index(x["region"]) for x in S])


def pair_extra(reg, A, pairs):
    """Explicit pair features: same-region flag and (log) message-graph degree of the candidate parent."""
    pairs = np.asarray(pairs)
    deg = torch.log1p(A.sum(1))
    return torch.stack([torch.tensor((reg[pairs[:, 0]] == reg[pairs[:, 1]]).astype(np.float32)), deg[torch.tensor(pairs[:, 0])]], 1)


def candidates(tier):
    return np.array([(p, c) for p in range(len(tier)) for c in range(len(tier)) if tier[c] == tier[p] + 1])


def train_sage(X, tier, obs, reg, epochs=300, seed=0):
    rng = np.random.default_rng(seed); torch.manual_seed(seed)
    n = len(X); cand = candidates(tier); obs_set = {tuple(e) for e in obs}
    perm = rng.permutation(len(obs)); nv = max(2, int(0.15 * len(obs)))
    val, tr = obs[perm[:nv]], obs[perm[nv:]]
    unl = np.array([c for c in cand if tuple(c) not in obs_set])
    A = adj(n, tr); Xt = torch.tensor(X)
    m = SAGE(X.shape[1]); opt = torch.optim.Adam(m.parameters(), lr=5e-3, weight_decay=1e-4)
    for _ in range(epochs):
        m.train(); opt.zero_grad()
        neg = unl[rng.choice(len(unl), size=min(3 * len(tr), len(unl)), replace=False)]
        pa = np.vstack([tr, neg]); pr = torch.tensor(pa); y = torch.cat([torch.ones(len(tr)), torch.zeros(len(neg))])
        nn.functional.binary_cross_entropy_with_logits(m.score(m.encode(Xt, A), pr, pair_extra(reg, A, pa)), y).backward(); opt.step()
    m.eval()
    with torch.no_grad():
        s = m.score(m.encode(Xt, A), torch.tensor(cand), pair_extra(reg, A, cand)).numpy()
    lab = np.array([1 if tuple(c) in {tuple(v) for v in val} else 0 for c in cand])
    mask = np.array([tuple(c) not in {tuple(t) for t in tr} for c in cand])
    return m, {"heldout_observed_auc": auc(lab[mask], s[mask])}


def score_all(m, X, tier, obs_edges, reg):
    cand = candidates(tier); A = adj(len(X), obs_edges)
    m.eval()
    with torch.no_grad():
        s = torch.sigmoid(m.score(m.encode(torch.tensor(X), A), torch.tensor(cand), pair_extra(reg, A, cand))).numpy()
    return cand, s


def hidden_recovery(cand, s, obs, hid, tier):
    """Validation against generator truth: AUC of hidden true links vs candidate pairs that are not linked at all."""
    known = {tuple(e) for e in obs}; truth = {tuple(e) for e in hid}
    keep = [i for i, c in enumerate(cand) if tuple(c) not in known]
    y = np.array([1 if tuple(cand[i]) in truth else 0 for i in keep]); sc = s[keep]
    k = max(1, int(y.sum())); top = np.argsort(-sc)[:k]
    return {"hidden_link_auc": auc(y, sc), "hidden_precision_at_k": float(y[top].mean()), "hidden_base_rate": float(y.mean())}
