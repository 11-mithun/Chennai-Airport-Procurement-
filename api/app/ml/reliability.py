"""Supplier-level on-time reliability (on time = lead <= ceil(1.2 x promised)).
Candidates, all empirical-Bayes Beta-Binomial (numpy/scipy only):
  global      every supplier = global rate (no-skill baseline)
  supplier    per-supplier posterior, prior strength fixed at 4 (v1)
  hier_region prior mean = shrunk regional rate, prior strength fitted by marginal likelihood
  hier_cov    prior mean = shrunk (region, tier-band) rate, strength fitted by marginal likelihood
Method is chosen on a chronological VALIDATION slice and scored once on a later TEST slice.
`informative` is True only if the chosen method beats the global rate on TEST; the UI must not claim supplier
differences otherwise (docs/MODEL_REPORT.md)."""
import numpy as np
from scipy.special import betaln
from scipy.stats import beta as _beta
from scipy.optimize import minimize_scalar

Q = """SELECT p.supplier_id sid, su.region reg, su.tier tier, r.received_day rday,
              (r.lead_days <= CAST(ROUND(0.5 + 1.2*(s.promised_day-s.dispatch_day)) AS INTEGER)) ok
       FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments s ON s.po_id=p.id JOIN suppliers su ON su.id=p.supplier_id
       ORDER BY r.received_day, r.id"""
METHODS = ("global", "supplier", "hier_region", "hier_cov")
MIN_SKILL = 0.01
_cache = {}


def _rows(conn):
    return [(r["sid"], r["reg"], int(r["tier"]), int(r["ok"])) for r in conn.execute(Q).fetchall()]


def _group_prior(rows, keyf, g, shrink=8.0):
    """Group on-time rate shrunk toward the global rate (strength `shrink` pseudo-receipts)."""
    agg = {}
    for r in rows:
        x = agg.setdefault(keyf(r), [0, 0]); x[0] += r[3]; x[1] += 1
    return {k: (ok + shrink * g) / (n + shrink) for k, (ok, n) in agg.items()}


def _fit_strength(rows, prior_mean):
    """Beta-Binomial marginal likelihood over suppliers -> common prior strength kappa (clipped to [2, 200])."""
    agg = {}
    for r in rows:
        x = agg.setdefault(r[0], [0, 0, prior_mean(r)]); x[0] += r[3]; x[1] += 1 - r[3]
    if len(agg) < 4:
        return 4.0

    def nll(lk):
        k = np.exp(lk); t = 0.0
        for ok, late, m in agg.values():
            a, b = k * m, k * (1 - m); t -= betaln(a + ok, b + late) - betaln(a, b)
        return t
    res = minimize_scalar(nll, bounds=(np.log(2), np.log(200)), method="bounded")
    return float(np.exp(res.x))


def _fit(rows, method):
    """Return fn(sid, region, tier) -> (a, b) posterior params, plus info."""
    g = float(np.mean([r[3] for r in rows])) if rows else 0.8
    g = min(max(g, 0.02), 0.98)
    agg = {}
    for sid, _rg, _t, ok in rows:
        x = agg.setdefault(sid, [0, 0]); x[0] += ok; x[1] += 1 - ok
    if method == "global":
        pm, kappa = (lambda r: g), 1e6
    elif method == "supplier":
        pm, kappa = (lambda r: g), 4.0
    else:
        key = (lambda r: r[1]) if method == "hier_region" else (lambda r: (r[1], r[2] <= 1))
        gp = _group_prior(rows, key, g)
        pm = lambda r: gp.get(key(r), g)
        kappa = _fit_strength(rows, pm)

    def post(sid, region, tier):
        m = pm((sid, region, tier, 0))
        a0, b0 = kappa * m, kappa * (1 - m)
        ok, late = agg.get(sid, [0, 0])
        return a0 + ok, b0 + late, ok + late
    return post, {"global_rate": g, "kappa": kappa, "method": method}


def _brier(rows_tr, rows_te, method):
    post, _ = _fit(rows_tr, method)
    p = np.array([(lambda a, b, _n: a / (a + b))(*post(s, rg, t)) for s, rg, t, _o in rows_te])
    y = np.array([r[3] for r in rows_te], float)
    return float(np.mean((p - y) ** 2))


def validate(conn):
    """Chronological 3-way split: fit on first 50%, choose method on next 20%, report skill on final 30% (refit on first 70%)."""
    rows = _rows(conn)
    n = len(rows)
    if n < 60:
        return {"n_test": 0, "note": "too few receipts", "informative": False, "method": "global"}
    a, b = int(n * 0.5), int(n * 0.7)
    val = {m: _brier(rows[:a], rows[a:b], m) for m in METHODS}
    chosen = min(val, key=val.get)
    tr, te = rows[:b], rows[b:]
    base = _brier(tr, te, "global"); chosen_b = _brier(tr, te, chosen)
    all_test = {m: _brier(tr, te, m) for m in METHODS}
    skill = 1 - chosen_b / base if base > 0 else 0.0
    return {"n_test": len(te), "method": chosen, "val_brier": val, "test_brier": all_test, "brier_posterior": chosen_b,
            "brier_base_rate": base, "skill": skill, "informative": bool(skill >= MIN_SKILL and chosen != "global")}


def posterior(conn):
    """Final posterior on ALL receipts with the validated method. Returns (per-supplier dict, meta)."""
    rows = _rows(conn)
    key = (len(rows), rows[-1] if rows else None)
    if _cache.get("key") == key:
        return _cache["val"]
    v = validate(conn); method = v.get("method", "global")
    post, info = _fit(rows, method)
    sup = {r["id"]: (r["region"], int(r["tier"])) for r in conn.execute("SELECT id,region,tier FROM suppliers").fetchall()}
    out = {}
    for sid, (rg, t) in sup.items():
        a, b, n = post(sid, rg, t)
        out[sid] = {"n": n, "mean": a / (a + b), "lo": float(_beta.ppf(0.1, a, b)), "hi": float(_beta.ppf(0.9, a, b)), "informative": v["informative"]}
    meta = {**info, "informative": v["informative"], "validation": v}
    _cache["key"], _cache["val"] = key, (out, meta)
    return out, meta


def default(g):
    a, b = 4.0 * g, 4.0 * (1 - g)
    return {"n": 0, "mean": a / (a + b), "lo": float(_beta.ppf(0.1, a, b)), "hi": float(_beta.ppf(0.9, a, b)), "informative": False}
