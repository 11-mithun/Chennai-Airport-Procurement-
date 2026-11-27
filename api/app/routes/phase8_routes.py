"""Phase 8 endpoints: joint decision engine, Pareto, counterfactuals, risk-controlled trigger, governance, ACI, federated reliability, pooled spares, C-MAPSS benchmark.
Observable columns only; every route has @require_perm."""
import json
from pathlib import Path
import numpy as np
import torch
from flask import Blueprint, current_app, g, jsonify, request
from ..ml import data as D, federated_view as fv, leadtime as ltm, phase6 as p6, phase8 as p8, reliability as rel, trigger as trg
from ..ml.rescore import cost_pref, hist_features
from ..ml.score import _restore
from ..rbac import require_perm
from ._util import act, body, day, int_arg
from .domain_routes import _on_hand, _scorer
from .phase6b_routes import _cached, _prod

bp = Blueprint("phase8", __name__, url_prefix="/api")
N_DRAWS = 1200


# ------------------------------------------------------------------ governance (item 6)
def _m(name):
    p = _prod(name); return p[1] if p else None


def _vs(m, key, base):
    """Plain reason for a skill score against a simple baseline: signed %, and why a small positive gain is still not trusted."""
    v = m.get(key, 0) * 100; t = f"{v:+.1f}% compared with {base}"
    return t + (" (negative = worse)" if v < 0 else "" if m.get("informative") else " (too small to be sure it is real)")


RULES = [
    ("commodity_nn", lambda m: (bool(m.get("informative")), _vs(m, 'skill_vs_rw', 'assuming prices stay put')), "assume prices stay put (no price view)"),
    ("port_nn", lambda m: (bool(m.get("informative")), _vs(m, 'skill_vs_rw', 'assuming the queue stays as it is')), "latest queue as the forecast"),
    ("customs_model", lambda m: (bool(m.get("informative")), _vs(m, 'skill', 'the overall customs-delay rate')), "global customs-delay rate"),
    ("quote_ranker", lambda m: (bool(m.get("informative")), f"{m.get('lift_vs_price_only', 0):.2f} better than ranking by price alone (top 3 picks)"), "expected-cost ranking only"),
    ("should_cost", lambda m: (m.get("skill_vs_median", 0) >= 0.02, f"{m.get('skill_vs_median', 0) * 100:.1f}% better than assuming a typical markup (needs 2%)"), "overpayment flags withheld"),
    ("offline_rl", lambda m: (bool(m.get("rl_beats_tuned")), f"in simulation it scored {m.get('rl_minus_tuned', 0):+.1f} against the tuned simple stock rule (needs to be above 0)"), "tuned simple stock rule"),
    ("rotable_transfer", lambda m: (bool(m.get("transfer_helps")), f"error score {m.get('pdev_finetuned', 0):.2f} when it starts from everyday parts, {m.get('pdev_scratch', 0):.2f} from scratch (lower is better)"), "baseline removal forecast"),
    ("rul_dfl", lambda m: (bool(m.get("dfl_better")), f"cost difference against the standard forecast with a tuned shift {m.get('dfl_vs_mse_shifted', 0):+.3f} (95% range ±{m.get('dfl_vs_mse_shifted_ci95', 0):.3f}; below 0 is better)"), "standard forecast with a tuned shift"),
    ("federated_reliability", lambda m: (bool(m.get("federated_beats_local_mean")), f"accuracy score shared {m.get('auc_federated_dp', 0):.2f} vs each airline alone {m.get('auc_local_mean', 0):.2f}"), "each airline's local model"),
    ("health_suite", lambda m: (m.get("ae_fpr_healthy_test", 1) <= 2 * m.get("ae_alpha", 0.05), f"false-alarm rate {m.get('ae_fpr_healthy_test', 0) * 100:.0f}% vs target {m.get('ae_alpha', 0) * 100:.0f}%"), "anomaly flag shown as a ranking only"),
    ("leadtime_mdn", lambda m: (m.get("coverage_after", 0) >= 0.7, f"the likely range held {m.get('coverage_after', 0) * 100:.0f}% of the time after re-checking (needs 70%)"), "quoted lead time"),
    ("supplier_embedding", lambda m: (m.get("id_top1", 0) >= 3 * m.get("chance_top1", 1), f"right on the first try {m.get('id_top1', 0):.2f} of the time vs {m.get('chance_top1', 0):.2f} by chance"), "no similarity hints"),
]


def governance():
    out = []
    for name, test, fb in RULES:
        m = _m(name)
        if m is None: out.append({"model": name, "status": "untrained", "reason": "no production model", "fallback": fb}); continue
        ok, why = test(m); out.append({"model": name, "status": "pass" if ok else "gated", "reason": why, "fallback": None if ok else fb})
    v = rel.validate(g.db); out.append({"model": "supplier_reliability", "status": "pass" if v.get("informative") else "gated", "reason": f"{v.get('skill', 0) * 100:+.1f}% compared with the overall on-time rate (negative = worse)", "fallback": None if v.get("informative") else "no supplier differences claimed"})
    return out


def gated(name):
    m = _m(name)
    if m is None: return False
    for n, test, _fb in RULES:
        if n == name: return not test(m)[0]
    return False


@bp.get("/models/governance")
@require_perm("dashboard:read")
def gov_get():
    rows = governance(); prev = g.db.execute("SELECT value FROM runtime_state WHERE key='governance'").fetchone(); prev = json.loads(prev[0]) if prev else {}
    for r in rows: r["changed"] = prev.get(r["model"]) not in (None, r["status"])
    return jsonify(models=rows, summary={"pass": sum(r["status"] == "pass" for r in rows), "gated": sum(r["status"] == "gated" for r in rows), "untrained": sum(r["status"] == "untrained" for r in rows)},
                   meta={"rule": "A model whose held-out skill over its baseline is missing is GATED: pages fall back to the baseline and say so. Gating never deletes a model."})


@bp.post("/models/governance/apply")
@require_perm("models:promote")
def gov_apply():
    rows = governance(); snap = {r["model"]: r["status"] for r in rows}; prev = g.db.execute("SELECT value FROM runtime_state WHERE key='governance'").fetchone(); prev = json.loads(prev[0]) if prev else {}
    changes = {k: [prev.get(k), v] for k, v in snap.items() if prev.get(k) != v}
    act("governance.apply", f"{len(changes)} changes", "governance.applied", "models", {"changes": changes}, lambda c: c.execute("INSERT OR REPLACE INTO runtime_state(key,value) VALUES ('governance',?)", (json.dumps(snap),)))
    return jsonify(ok=True, changes=changes, snapshot=snap)


# ------------------------------------------------------------------ shared: scenario context for recommendations
def _draws(sc, X, n):
    m, ck = sc._torch("leadtime_mdn", lambda c: _restore(ltm.MDN(c["d"]), c)); d = ltm.sample(m, {"mu": np.array(ck["mu"], np.float32), "sd": np.array(ck["sd"], np.float32)}, X, n)
    calib = dict(ck.get("calib") or {}); rc = sc._recent_calib()
    for k, v in (rc or {}).items():
        if v["calibrated"]: calib[k] = v
    if calib:
        from ..ml.data import MODES
        kk = np.array([calib.get(MODES[j], {"k": 0.0})["k"] for j in range(len(MODES))])[ltm._mode_idx(X)][:, None]; med = np.median(d, 1, keepdims=True); d = med + (d - med) * (1 + kk)  # widen around the median by the conformal factor
    return d


def _recs(ids=None, limit=12):
    q = "SELECT o.*, pt.part_no, pt.criticality, pt.unit_cost, e.serial FROM order_recs o JOIN parts pt ON pt.id=o.part_id JOIN engines e ON e.id=o.engine_id WHERE o.status='pending' AND o.day=(SELECT MAX(day) FROM order_recs)"
    if ids: q += f" AND o.id IN ({','.join('?' * len(ids))})"
    q += " ORDER BY o.p_aog_now DESC LIMIT ?"
    return [dict(r) for r in g.db.execute(q, (*(ids or []), limit)).fetchall()]


def _contexts(recs, n=N_DRAWS):
    sc = _scorer(); hist, hdef = hist_features(g.db); sup = {r["id"]: r for r in g.db.execute("SELECT id,code,region,tier,base_lead_days FROM suppliers").fetchall()}; spec = []
    for ri, r in enumerate(recs):
        offers = g.db.execute("SELECT supplier_id,unit_price FROM supplier_parts WHERE part_id=? ORDER BY unit_price LIMIT 4", (r["part_id"],)).fetchall()
        if not any(o["supplier_id"] == r["supplier_id"] for o in offers):
            own = g.db.execute("SELECT supplier_id,unit_price FROM supplier_parts WHERE part_id=? AND supplier_id=?", (r["part_id"], r["supplier_id"])).fetchone(); offers = list(offers) + ([own] if own else [])
        for o in offers:
            s = sup[o["supplier_id"]]
            for mode in p8.feasible_modes(s["region"]): spec.append((ri, o["supplier_id"], s, mode, o["unit_price"]))
    rows = [{"region": s["region"], "mode": mode, "tier": s["tier"], "promised": max(1, round(s["base_lead_days"])), "crit": recs[ri]["criticality"], "price": price, "qty": recs[ri]["qty"], "f_hist": hist.get(sid, hdef)} for ri, sid, s, mode, price in spec]
    D_ = _draws(sc, D.lead_matrix(rows), n) if rows else np.zeros((0, n)); rng = np.random.default_rng(7); ctx = []
    for ri, r in enumerate(recs):
        sd = max((r["rul_hi"] - r["rul_lo"]) / (2 * 1.2816), 1.0) if r["rul_hi"] is not None else 5.0; rul = np.maximum(rng.normal(r["rul_mean"], sd, n), 0.0)
        ctx.append({"rec": r, "rul": rul, "options": [{"supplier_id": sid, "code": s["code"], "region": s["region"], "mode": mode, "price": price, "lead": D_[k]} for k, (rj, sid, s, mode, price) in enumerate(spec) if rj == ri]})
    return ctx


def _plan_json(p):
    return {k: (round(v, 2) if isinstance(v, float) else v) for k, v in p.items()}


@bp.post("/decision/joint")
@require_perm("dashboard:read")
def joint():
    b = body(); rid = int_arg(b.get("rec_id")); rho = min(max(float(b.get("risk_aversion", 0.5)), 0.0), 1.0); cp = max(float(b.get("carbon_price", 0.0) or 0.0), 0.0)
    recs = _recs([rid]) if rid else []
    if not recs: return jsonify(error="rec_id must be a pending recommendation from the latest run"), 404
    c_aog, c_hold = cost_pref(g.db); ctx = _contexts(recs)[0]; r = ctx["rec"]
    if not ctx["options"]: return jsonify(error="no supplier offers this part"), 404
    plans = p8.enumerate_plans(ctx["rul"], ctx["options"], c_aog, c_hold, r["criticality"], r["qty"], cp); j = lambda p: (1 - rho) * p["expected_cost"] + rho * p["cvar95"]; plans.sort(key=j); best = plans[0]
    cur = [p for p in plans if p["supplier_id"] == r["supplier_id"] and p["wait_days"] == min(p8.WAITS, key=lambda w: abs(w - (r["wait_days"] or 0)))]; cur = min(cur, key=j) if cur else None
    seen, top = set(), []
    for p in plans:
        k = (p["supplier_id"], p["mode"])
        if k not in seen: seen.add(k); top.append(p)
        if len(top) == 5: break
    return jsonify(rec_id=rid, part_no=r["part_no"], engine=r["serial"], risk_aversion=rho, carbon_price=cp, best=_plan_json(best), current_rec_plan=_plan_json(cur) if cur else None, saving_vs_current=float(j(cur) - j(best)) if cur else None,
                   alternatives=[_plan_json(p) for p in top], rul_mean=r["rul_mean"], assumptions={"aog_cost": "an AOG week costs c_aog, scaled by criticality/5", "holding": "c_hold per unit per day early", "freight": p8.FREIGHT, "emission_factors_kg_per_tkm": p8.EF,
                   "part_mass_kg": p8.MASS_KG, "distance_km": p8.DIST_KM, "objective": "(1 - rho) x expected cost + rho x CVaR95"}, meta={"n_scenarios": N_DRAWS})


@bp.get("/decision/pareto")
@require_perm("dashboard:read")
def pareto():
    n = min(max(int_arg(request.args.get("n"), 3, 15) or 10, 3), 15); recs = _recs(None, n); cp = max(float(request.args.get("carbon_price", 0) or 0), 0.0)
    if not recs: return jsonify(points=[], meta={"note": "no pending recommendations"})
    c_aog, c_hold = cost_pref(g.db); ctx = _contexts(recs); rp = [p8.enumerate_plans(c["rul"], c["options"], c_aog, c_hold, c["rec"]["criticality"], c["rec"]["qty"], cp) for c in ctx if c["options"]]
    pts = p8.pareto(rp); front = []
    for p in pts:  # non-dominated in (cost, p_aog, hhi)
        if not any(q is not p and q["total_cost"] <= p["total_cost"] and q["mean_p_aog"] <= p["mean_p_aog"] and q["hhi"] <= p["hhi"] and (q["total_cost"] < p["total_cost"] or q["mean_p_aog"] < p["mean_p_aog"] or q["hhi"] < p["hhi"]) for q in pts): front.append(p)
    return jsonify(points=[_plan_json(p) for p in pts], frontier=[_plan_json(p) for p in front], n_recs=len(rp), meta={"note": "Each point = a risk weight (rho) and a supplier-concentration penalty applied to every pending recommendation. Costs are expected costs under the Monte-Carlo scenarios."})


@bp.post("/decision/counterfactual")
@require_perm("dashboard:read")
def counterfactual():
    b = body(); rid = int_arg(b.get("rec_id")); rho = min(max(float(b.get("risk_aversion", 0.5)), 0.0), 1.0); recs = _recs([rid]) if rid else []
    if not recs: return jsonify(error="rec_id must be a pending recommendation from the latest run"), 404
    c_aog, c_hold = cost_pref(g.db); ctx = _contexts(recs)[0]; r = ctx["rec"]
    if not ctx["options"]: return jsonify(error="no supplier offers this part"), 404
    cf = p8.counterfactuals(ctx["rul"], ctx["options"], c_aog, c_hold, r["criticality"], r["qty"], rho); fl = cf["flip_at"]; now = cf["decision"] == "order now"
    txt = []
    if fl["rul_days"] is not None: txt.append(f"if the engine had {abs(fl['rul_days']):.0f} days {'less' if now is False and fl['rul_days'] < 0 else 'more'} life left")
    if fl["lead_multiplier"] is not None: txt.append(f"if lead times were {fl['lead_multiplier']:.2f}x as long")
    if fl["aog_cost_multiplier"] is not None: txt.append(f"if an AOG cost {fl['aog_cost_multiplier']:.2f}x as much")
    return jsonify(rec_id=rid, part_no=r["part_no"], current=cf["decision"], flip_at=fl, sentences=[("The decision would flip " + t + ".") for t in txt] or ["No single change within the searched range flips this decision."], explanation=cf["explanation"])


# ------------------------------------------------------------------ risk-controlled trigger (item 2)
@bp.get("/orders/risk-control")
@require_perm("dashboard:read")
def risk_control():
    p = _prod("trigger_gap")
    if not p: return jsonify(error="no trigger model"), 503
    table = p[1].get("crc") or {}; alpha = request.args.get("alpha", "0.1"); sc = _scorer(); recs = _recs(None, 30); out = []
    if recs and alpha in table and table[alpha].get("lambda") is not None:
        pr = {(r["supplier_id"], r["part_id"]): r["unit_price"] for r in g.db.execute("SELECT supplier_id,part_id,unit_price FROM supplier_parts").fetchall()}
        F = trg.features(np.array([r["rul_mean"] for r in recs]), np.array([max((r["rul_hi"] - r["rul_lo"]) / (2 * 1.2816), 1.0) for r in recs]), np.array([[r["lead_p10"], r["lead_p50"], r["lead_p90"]] for r in recs]),
                         [r["criticality"] for r in recs], [pr.get((r["supplier_id"], r["part_id"]), r["unit_cost"]) for r in recs], [r["qty"] for r in recs]); res = sc.crc_wait(F, float(alpha))
        if res: out = [{"rec_id": r["id"], "part_no": r["part_no"], "engine": r["serial"], "current_wait": r["wait_days"], "controlled_wait": int(w)} for r, w in zip(recs, res["wait_days"])]
    return jsonify(alpha=alpha, table=table, recs=out, meta={"guarantee": "Under exchangeability, the expected rate of AOG CAUSED BY WAITING (waiting longer than the Gap allowed) is at most alpha. AOG that happens even when ordering immediately is not controllable and is excluded.",
                                                             "caveat": "Calibrated on a small validation slice; the test-slice rate carries sampling noise (see test_ci95). Recommendation inputs use an approximate spread of the flights-left estimate."})


# ------------------------------------------------------------------ ACI live coverage (item 8)
@bp.get("/lead/aci")
@require_perm("dashboard:read")
def lead_aci():
    sc = _scorer(); return jsonify(live=sc.aci_live() or {}, backtest=sc.recent_backtest(), meta={"method": "Self-adjusting range: after every delivery the range is widened or narrowed a little, so over time it holds as often as promised even when delivery patterns drift", "target": 0.8, "alpha": 0.2, "gamma": 0.02})


# ------------------------------------------------------------------ federated reliability (item 17)
@bp.get("/federated/reliability")
@require_perm("dashboard:read")
def federated():
    p = _prod("federated_reliability")
    if not p: return jsonify(metrics={}, suppliers=[], meta={"error": "no production federated_reliability"})
    art = _cached("federated_reliability", lambda d: torch.load(d / "model.pt", weights_only=True)); art = art[0]
    return jsonify(metrics={k: v for k, v in p[1].items() if isinstance(v, (int, float, bool, str, list))}, suppliers=fv.supplier_scores(g.db, art), meta={"note": "Airlines are simulated by splitting engines three ways; the shared model never sees another airline's rows, only clipped, noised updates."})


# ------------------------------------------------------------------ pooled spares (item 18)
@bp.get("/inventory/pooling/<int:pid>")
@require_perm("dashboard:read")
def pooling(pid):
    part = g.db.execute("SELECT id,part_no,is_rotable FROM parts WHERE id=?", (pid,)).fetchone()
    if not part or not part["is_rotable"]: return jsonify(error="part_id must be a rotable part"), 400
    today = day(g.db); rows = [((r["returned_day"] - r["removed_day"]) if r["returned_day"] is not None else None, today - r["removed_day"]) for r in g.db.execute("SELECT removed_day,returned_day FROM rotable_repairs WHERE part_id=?", (pid,)).fetchall()]
    if len(rows) < 6: return jsonify(error="too little repair history"), 400
    mu, sd = p6.fit_lognormal_censored([r[0] for r in rows if r[0] is not None], [r[1] for r in rows if r[0] is None]); T = float(np.exp(mu + 0.5 * sd ** 2)); rate = len(rows) / max(today, 1)
    cnt = [g.db.execute("SELECT COUNT(*) FROM engines WHERE id % 3 = ?", (k,)).fetchone()[0] or 1 for k in range(3)]; share = np.array(cnt, float) / sum(cnt); means = rate * T * share
    phi = float(request.args.get("transfer_cost", 0.25)); target = min(max(float(request.args.get("service", 0.95)), 0.5), 0.999); names = ["MAA (home)", "Station B", "Station C"]
    tbl = [{"spares": N, "independent": p8.best_allocation(N, means, False, phi, 2500), "pooled": p8.best_allocation(N, means, True, phi, 2500)} for N in range(0, 9)]
    ind, pool = p8.spares_for_service(means, target, False, phi, 10, 2500), p8.spares_for_service(means, target, True, phi, 10, 2500)
    return jsonify(part_no=part["part_no"], stations=names, demand_during_turnaround=[float(x) for x in means], turnaround_days=T, table=tbl, target=target,
                   independent=ind, pooled=pool, spares_saved=(ind["spares"] - pool["spares"]) if ind["spares"] is not None and pool["spares"] is not None else None,
                   meta={"assumptions": "Stations and their demand shares are SIMULATED (engines split by id mod 3); a lateral transfer costs 25% of a backorder by default (transfer_cost parameter); demand over one turnaround is Poisson."})


# ------------------------------------------------------------------ C-MAPSS benchmark result (item 11)
@bp.get("/models/benchmark")
@require_perm("dashboard:read")
def benchmark():
    f = Path(current_app.config.get("PUBLIC_DIR") or "data_public") / "benchmark_cmapss.json"
    if f.exists(): return jsonify(available=True, results=json.loads(f.read_text()))
    return jsonify(available=False, how_to="Download NASA C-MAPSS (train_FD00x.txt, test_FD00x.txt, RUL_FD00x.txt) into api/data_public/CMAPSS and run: python ../scripts/benchmark_cmapss.py", note="No benchmark results found yet.")
