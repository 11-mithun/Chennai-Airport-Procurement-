"""Phase 7 endpoints (standard + stretch features). Observable columns only; every route has @require_perm."""
import json
from datetime import timedelta
import numpy as np
import torch
from flask import Blueprint, g, jsonify
from ..ml import data as D, phase6 as p6, phase6b as pb, phase6c as pc, phase7 as p7
from ..ml.p7train import rl_params
from ..ml.rescore import LOCAL, cost_pref, hist_features
from ..rbac import require_perm
from ._util import body, day, int_arg
from .domain_routes import _on_hand, _scorer
from .phase6b_routes import _cached, _prod, _should_cost

bp = Blueprint("phase7", __name__, url_prefix="/api")
REPAIR_FRAC = 0.35   # repair cost as a fraction of unit cost: labelled ASSUMPTION
HEDGE_FEE = 0.015    # price-lock premium: labelled ASSUMPTION
CAL = pc.EPOCH0


def _lead_rows(sid, part, mode, qty=1):
    s = g.db.execute("SELECT region,tier,base_lead_days FROM suppliers WHERE id=?", (sid,)).fetchone(); hist, hdef = hist_features(g.db)
    return {"region": s["region"], "mode": mode, "tier": s["tier"], "promised": max(1, round(s["base_lead_days"])), "crit": part["criticality"], "price": part["unit_cost"], "qty": qty, "f_hist": hist.get(sid, hdef)}


def _p_late(lq_row, need):
    return 1 - float(np.interp(need, [0.0, lq_row[0], lq_row[1], lq_row[2], lq_row[2] * 1.5 + 1.0], [0.0, 0.1, 0.5, 0.9, 0.995]))


# ------------------------------------------------------------------ fault modes
@bp.get("/fleet/fault-modes")
@require_perm("dashboard:read")
def fault_modes():
    sc = _scorer()
    if not sc.has("health_suite"): return jsonify(error="no production health_suite"), 503
    sc.health(np.zeros((40, 17)))  # ensure the scorer is loaded
    hs = sc._cache["health"][0]; eng = D.engine_arrays(g.db); meta = {r["id"]: r for r in g.db.execute("SELECT id,serial,status FROM engines").fetchall()}; ids, X = [], []
    for i, e in eng.items():
        if len(e["arr"]) >= 40 and i in meta: ids.append(i); X.append(hs.zlast(e["arr"][:, 2:]))
    if len(X) < 8: return jsonify(engines=[], modes=[], meta={"note": "too few engines with 40+ cycles"})
    X = np.array(X); res = p7.discover_fault_modes(X); names = D.COLS[3:]; k = res["k"]; lab = res["labels"]; C = np.array(res["centroids"])
    modes = [{"mode": j + 1, "size": int((lab == j).sum()), "near_baseline": bool(np.abs(C[j]).max() < 1.0), "top_channels": [{"channel": names[c], "z": float(C[j][c])} for c in np.argsort(-np.abs(C[j]))[:3]]} for j in range(k)]
    only_age = any(m["near_baseline"] for m in modes) and k >= 2
    dist = np.sqrt(((X - C[lab]) ** 2).sum(1))
    return jsonify(engines=[{"id": i, "serial": meta[i]["serial"], "status": meta[i]["status"], "mode": int(l) + 1, "distance": float(d)} for i, l, d in zip(ids, lab, dist)], modes=modes,
                   meta={"k": k, "silhouette": res["silhouette"], "stability": res["stability"], "separates_degradation_only": only_age, "note": res.get("note") or "Modes are discovered by clustering sensor deviations; the generator has no fault-mode labels, so there is no accuracy score, only cluster quality."})


# ------------------------------------------------------------------ daily briefing
@bp.get("/briefing")
@require_perm("dashboard:read")
def briefing():
    d = day(g.db); lines = []
    n_pend, n_urg = g.db.execute("SELECT COUNT(*), COALESCE(SUM(p_aog_now>0.5),0) FROM order_recs WHERE status='pending' AND day=(SELECT MAX(day) FROM order_recs)").fetchone()
    lines.append({"kind": "orders", "text": f"{n_pend} order recommendations are waiting for a decision; {int(n_urg)} carry more than a 50% chance of a grounded aircraft if you wait."})
    top = g.db.execute("SELECT pt.part_no, e.serial, o.p_aog_now p, o.wait_days w FROM order_recs o JOIN parts pt ON pt.id=o.part_id JOIN engines e ON e.id=o.engine_id WHERE o.status='pending' AND o.day=(SELECT MAX(day) FROM order_recs) ORDER BY o.p_aog_now DESC LIMIT 3").fetchall()
    for r in top: lines.append({"kind": "urgent", "text": f"{r['part_no']} for engine {r['serial']}: chance of grounding {r['p'] * 100:.0f}% if you wait; suggested wait {r['w']} days."})
    an = g.db.execute("SELECT COUNT(*) FROM predictions p WHERE model='health' AND id IN (SELECT MAX(id) FROM predictions WHERE model='health' GROUP BY entity) AND json_extract(payload,'$.anomaly')=1").fetchone()[0]
    lines.append({"kind": "anomaly", "text": f"{an} engines are currently flagged by the anomaly detector (a ranking signal, not a verdict)."})
    pq = g.db.execute("SELECT port, queue_days FROM port_series WHERE day=(SELECT MAX(day) FROM port_series) ORDER BY queue_days DESC LIMIT 1").fetchone()
    if pq: lines.append({"kind": "logistics", "text": f"Longest gateway queue: {pq['port']} at {pq['queue_days']:.1f} days."})
    q = g.db.execute("SELECT COUNT(*) FROM cert_checks WHERE verdict!='ok' AND day>?", (d - 14,)).fetchone()[0]
    lines.append({"kind": "compliance", "text": f"{q} certificate checks in the last 14 days need review."})
    return jsonify(day=d, lines=lines, meta={"note": "Every line is a count or value read from the database; nothing is generated."})


# ------------------------------------------------------------------ lead-time drift, expedite, seasonality
@bp.get("/lead/drift")
@require_perm("dashboard:read")
def lead_drift():
    rows = g.db.execute("SELECT s.code, r.received_day d, r.lead_days*1.0/MAX(sh.promised_day-sh.dispatch_day,1) ratio FROM receipts r JOIN pos p ON p.id=r.po_id JOIN suppliers s ON s.id=p.supplier_id JOIN shipments sh ON sh.po_id=r.po_id ORDER BY r.received_day").fetchall(); by = {}
    for r in rows: by.setdefault(r["code"], []).append(r["ratio"])
    feats = {}
    for c, v in by.items():
        if len(v) >= 24: h = len(v) * 2 // 3; feats[c] = (np.array(v[:h]), np.array(v[h:]))
    rep = pb.drift_report(feats, alpha=0.05) if feats else []
    for r in rep:
        v = by[r["feature"]]; h = len(v) * 2 // 3; r["mean_before"], r["mean_after"] = float(np.mean(v[:h])), float(np.mean(v[h:]))
    rep.sort(key=lambda r: -(r["psi"] or 0)); return jsonify(suppliers=rep[:30], meta={"n_tested": len(rep), "n_flagged": sum(r["drift"] for r in rep), "rule": "A supplier is flagged only when its recent deliveries (the last third) have clearly shifted from its earlier ones (the first two thirds), by a wide margin and a strict statistical test. With few deliveries per supplier the test has little power."})


@bp.get("/lead/expedite/<int:sid>/<int:pid>")
@require_perm("dashboard:read")
def expedite(sid, pid):
    part = g.db.execute("SELECT id,criticality,unit_cost FROM parts WHERE id=?", (pid,)).fetchone()
    if not part or not g.db.execute("SELECT 1 FROM suppliers WHERE id=?", (sid,)).fetchone(): return jsonify(error="not found"), 404
    need = float(__import__("flask").request.args.get("need_in_days", 14)); sc = _scorer()
    usual = (g.db.execute("SELECT sh.mode m, COUNT(*) n FROM shipments sh JOIN pos p ON p.id=sh.po_id WHERE p.supplier_id=? GROUP BY sh.mode ORDER BY n DESC LIMIT 1", (sid,)).fetchone() or {"m": "road"})["m"]
    lq = sc.lead_quantiles(D.lead_matrix([_lead_rows(sid, dict(part), usual), _lead_rows(sid, dict(part), "air")]))
    # calibration of the air-mode distribution on recent AIR receipts (how often the delivery-time range held)
    ar = g.db.execute("SELECT p.supplier_id sid, p.part_id pid, r.lead_days l FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments sh ON sh.po_id=r.po_id WHERE sh.mode='air' ORDER BY r.received_day DESC LIMIT 120").fetchall(); cov = None
    if len(ar) >= 20:
        pm = {r["id"]: r for r in g.db.execute("SELECT id,criticality,unit_cost FROM parts").fetchall()}; Q = sc.lead_quantiles(D.lead_matrix([_lead_rows(r["sid"], dict(pm[r["pid"]]), "air") for r in ar]))
        cov = float(np.mean([(Q[i, 0] <= r["l"] <= Q[i, 2]) for i, r in enumerate(ar)]))
    return jsonify(usual_mode=usual, need_in_days=need, usual={"p10": float(lq[0, 0]), "p50": float(lq[0, 1]), "p90": float(lq[0, 2]), "p_on_time": 1 - _p_late(lq[0], need)},
                   air={"p10": float(lq[1, 0]), "p50": float(lq[1, 1]), "p90": float(lq[1, 2]), "p_on_time": 1 - _p_late(lq[1], need)}, expedite_gain_days=float(lq[0, 1] - lq[1, 1]),
                   success_probability=1 - _p_late(lq[1], need), meta={"air_p10_p90_coverage_recent": cov, "n_air_checked": len(ar), "recalibration_backtest": sc.recent_backtest(), "note": "Expedite = switch to air. Success = the learned air lead-time distribution clears the need date."})


@bp.get("/lead/seasonality")
@require_perm("dashboard:read")
def seasonality():
    rows = g.db.execute("SELECT sh.mode m, r.received_day d, (r.lead_days > CAST(ROUND(0.5 + 1.2*(sh.promised_day-sh.dispatch_day)) AS INTEGER)) late FROM receipts r JOIN shipments sh ON sh.po_id=r.po_id").fetchall()
    res = p7.seasonality([((CAL + timedelta(days=r["d"])).month, int(r["late"]), r["m"]) for r in rows])
    return jsonify(modes=res, meta={"monsoon_months": "October to December (north-east monsoon and cyclone season over Chennai)", "calendar": "synthetic: world day 0 = 1 Jan 2026", "any_significant": any(v["significant"] for v in res.values()),
                                    "note": "A significant difference would justify a seasonal delay adjustment; otherwise none is applied."})


# ------------------------------------------------------------------ FX exposure, buy/hold/hedge
@bp.get("/fx/exposure")
@require_perm("dashboard:read")
def fx_exposure():
    rates = [r["rate"] for r in g.db.execute("SELECT rate FROM fx_series ORDER BY day").fetchall()]
    if len(rates) < 60: return jsonify(error="no FX series"), 503
    rows = g.db.execute("SELECT s.code, s.region, SUM(p.qty*p.unit_price) v FROM pos p JOIN suppliers s ON s.id=p.supplier_id WHERE p.status='open' GROUP BY s.id").fetchall()
    foreign = [r for r in rows if r["region"] not in LOCAL]; inr = float(sum(r["v"] for r in foreign)); usd = inr / rates[-1]; v = p7.fx_var(rates, usd)
    return jsonify(rate=rates[-1], history=[float(x) for x in rates[-120:]], open_foreign_inr=inr, open_foreign_usd=usd, var=v, by_supplier=[{"code": r["code"], "region": r["region"], "inr": float(r["v"])} for r in sorted(foreign, key=lambda r: -r["v"])[:10]],
                   meta={"assumption": "Suppliers outside the local regions invoice in USD; FX series is generated.", "regions_local": sorted(LOCAL)})


@bp.get("/price/decision/<int:pid>")
@require_perm("dashboard:read")
def buy_hold_hedge(pid):
    part = g.db.execute("SELECT id,part_no,criticality,unit_cost FROM parts WHERE id=?", (pid,)).fetchone()
    if not part: return jsonify(error="not found"), 404
    art, met = _cached("commodity_nn", lambda d: torch.load(d / "model.pt", weights_only=True)); rows = g.db.execute("SELECT commodity, price FROM price_series ORDER BY commodity, day").fetchall(); by = {}
    for r in rows: by.setdefault(r["commodity"], []).append(r["price"])
    if not art or not by: return jsonify(error="no commodity model"), 503
    net = pb.SeriesNet(art["n_series"]); net.load_state_dict(art["state"]); net.eval(); ratios, sds = [], []
    for k, name in enumerate(sorted(by)):
        s = np.array(by[name], np.float32)
        if name in art["names"] and len(s) >= pb.LB: f = pb.forecast_series(net, s, k, len(by), 14); ratios.append(f["p50"] / s[-1]); sds.append(f["sd_log"])
    informative = bool(met.get("informative")); mu = float(np.log(np.mean(ratios))) if informative else 0.0; sd = float(np.mean(sds)); c_aog, c_hold = cost_pref(g.db)
    rec = g.db.execute("SELECT p_aog_now p, wait_days w FROM order_recs WHERE part_id=? AND status='pending' ORDER BY day DESC LIMIT 1", (pid,)).fetchone(); p_aog_wait = min(1.0, (rec["p"] if rec else 0.05) + 0.1)
    P0 = part["unit_cost"]; e_hold = P0 * float(np.exp(mu + 0.5 * sd ** 2)) + c_aog * p_aog_wait * (part["criticality"] / 5.0) + c_hold * 14
    opts = {"buy_now": P0, "hold_14d": e_hold, "hedge_price_lock": P0 * (1 + HEDGE_FEE)}; best = min(opts, key=opts.get)
    return jsonify(part_no=part["part_no"], options=[{"option": k, "expected_cost": float(v)} for k, v in sorted(opts.items(), key=lambda kv: kv[1])], recommended=best, forecast_used=informative, basket_sd_log_14d=sd,
                   meta={"note": ("The price forecast beat simply assuming prices stay put, so its expected change is used." if informative else "The price forecast does NOT beat simply assuming prices stay put, so no price move is assumed: waiting has no advantage."), "hedge_fee_assumption": HEDGE_FEE})


# ------------------------------------------------------------------ repair vs buy
@bp.post("/inventory/repair-vs-buy")
@require_perm("dashboard:read")
def repair_vs_buy():
    b = body(); pid, sid = int_arg(b.get("part_id")), int_arg(b.get("supplier_id")); need = float(b.get("need_in_days") or 30)
    part = g.db.execute("SELECT id,part_no,criticality,unit_cost,is_rotable FROM parts WHERE id=?", (pid,)).fetchone() if pid else None
    if not part or not part["is_rotable"]: return jsonify(error="part_id must be a rotable part"), 400
    offer = g.db.execute("SELECT unit_price FROM supplier_parts WHERE supplier_id=? AND part_id=?", (sid, pid)).fetchone() if sid else None
    if not offer: return jsonify(error="supplier does not offer this part"), 404
    today = day(g.db); rows = [((r["returned_day"] - r["removed_day"]) if r["returned_day"] is not None else None, today - r["removed_day"]) for r in g.db.execute("SELECT removed_day,returned_day FROM rotable_repairs WHERE part_id=?", (pid,)).fetchall()]
    if len(rows) < 4: return jsonify(error="too little repair history"), 400
    mu, sd = p6.fit_lognormal_censored([r[0] for r in rows if r[0] is not None], [r[1] for r in rows if r[0] is None]); from scipy.stats import norm
    p_late_rep = 1 - float(norm.cdf((np.log(max(need, 0.5)) - mu) / sd)); sc = _scorer(); c_aog, _h = cost_pref(g.db); lq = sc.lead_quantiles(D.lead_matrix([_lead_rows(sid, dict(part), "road")]))
    scale = part["criticality"] / 5.0; repair = REPAIR_FRAC * part["unit_cost"]; buy = offer["unit_price"]; p_late_buy = _p_late(lq[0], need)
    opts = [{"option": "repair", "price": repair, "p_late": p_late_rep, "median_days": float(np.exp(mu)), "expected_cost": repair + c_aog * scale * p_late_rep}, {"option": "buy", "price": buy, "p_late": p_late_buy, "median_days": float(lq[0, 1]), "expected_cost": buy + c_aog * scale * p_late_buy}]
    opts.sort(key=lambda o: o["expected_cost"]); return jsonify(options=opts, recommended=opts[0]["option"], need_in_days=need, meta={"repair_cost_fraction_assumption": REPAIR_FRAC, "repairs_used": len(rows), "note": "Repair time is estimated from this part's past repairs (a repair still in progress counts as at least as long as it has taken so far); repair cost is an assumption."})


# ------------------------------------------------------------------ rotable transfer, offline RL
@bp.get("/inventory/rotable-transfer")
@require_perm("dashboard:read")
def rotable_transfer():
    p = _prod("rotable_transfer")
    if not p: return jsonify(meta={"error": "no production rotable_transfer"}, parts=[]), 200
    art = torch.load(p[0] / "model.pt", weights_only=True); met = {k: v for k, v in p[1].items() if isinstance(v, (int, float, bool, str))}; today = day(g.db); weeks = today // 7 + 1; out = []
    m = p6.NHiTSLite(2); m.load_state_dict(art["state"]); m.eval(); info = {r["id"]: r for r in g.db.execute("SELECT id,part_no,criticality FROM parts").fetchall()}
    for pid in art["ids"]:
        s = np.zeros(weeks, np.float32)
        for r in g.db.execute("SELECT removed_day d FROM rotable_repairs WHERE part_id=?", (pid,)).fetchall(): s[min(r["d"] // 7, weeks - 1)] += 1
        if len(s) < p6.L: continue
        with torch.no_grad(): f = float(m(torch.tensor(s[-p6.L:][None]), torch.tensor([[info[pid]["criticality"] / 5.0, 1.0]]))[0])
        out.append({"part_id": pid, "part_no": info[pid]["part_no"], "removals_recent_4w": float(s[-4:].sum()), "forecast_removals_4w": f if met.get("transfer_helps") else float(p6.tsb(s) * p6.H), "model": "transferred" if met.get("transfer_helps") else "tsb"})
    return jsonify(parts=sorted(out, key=lambda r: -r["forecast_removals_4w"]), meta=met)


@bp.get("/orders/rl-policy")
@require_perm("dashboard:read")
def rl_policy():
    p = _prod("offline_rl")
    if not p: return jsonify(parts=[], meta={"error": "no production offline_rl"})
    art = torch.load(p[0] / "model.pt", weights_only=True); q = p7.QNet(); q.load_state_dict(art["state"]); q.eval(); c_aog, _h = cost_pref(g.db); ids, par = rl_params(g.db, c_aog); out = []
    pipe = {r["part_id"]: r["q"] for r in g.db.execute("SELECT part_id, SUM(qty) q FROM pos WHERE status='open' GROUP BY part_id").fetchall()}; info = {r["id"]: r["part_no"] for r in g.db.execute("SELECT id,part_no FROM parts").fetchall()}
    for k, pid in enumerate(ids):
        r = p7.rl_recommend(q, _on_hand(pid), pipe.get(pid, 0), par[0][k], par[1][k], par[2][k], par[3][k]); out.append({"part_id": pid, "part_no": info[pid], "on_hand": _on_hand(pid), "on_order": int(pipe.get(pid, 0)), "weekly_demand": float(par[0][k]), **r})
    out.sort(key=lambda r: (-(r["rl_order"] != r["base_stock_order"]), -r["weekly_demand"]))
    return jsonify(parts=out[:40], meta={k: v for k, v in p[1].items() if isinstance(v, (int, float, bool, str))})


# ------------------------------------------------------------------ negotiation brief
@bp.post("/negotiation/brief")
@require_perm("rfq:write")
def negotiation_brief():
    b = body(); sid, pid = int_arg(b.get("supplier_id")), int_arg(b.get("part_id"))
    s = g.db.execute("SELECT id,code,region,tier,base_lead_days FROM suppliers WHERE id=?", (sid,)).fetchone() if sid else None; part = g.db.execute("SELECT id,part_no,family,criticality,unit_cost FROM parts WHERE id=?", (pid,)).fetchone() if pid else None
    if not s or not part: return jsonify(error="supplier_id and part_id required"), 404
    sc_ = _should_cost(dict(part), 1, day(g.db)); offer = g.db.execute("SELECT unit_price FROM supplier_parts WHERE supplier_id=? AND part_id=?", (sid, pid)).fetchone(); price = float(b["offer_price"]) if b.get("offer_price") else (offer["unit_price"] if offer else None)
    st = g.db.execute("SELECT COUNT(*) n, AVG(r.lead_days*1.0/MAX(sh.promised_day-sh.dispatch_day,1)) ratio, AVG(r.delay_cause!='none') delayed FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments sh ON sh.po_id=p.id WHERE p.supplier_id=?", (sid,)).fetchone()
    rep = g.db.execute("SELECT COUNT(*) FROM sdr_reports WHERE supplier_id=?", (sid,)).fetchone()[0]; lines, lever = [], []
    if sc_ and price: lines.append(f"Their price {price:,.0f} is {price / sc_['p50']:.2f}x our should-cost estimate {sc_['p50']:,.0f}. Target {sc_['p50']:,.0f}; walk-away near {sc_['p90']:,.0f} (80% band {sc_['p10']:,.0f} to {sc_['p90']:,.0f}). The estimate has little skill over a typical markup ({sc_['metrics'].get('skill_vs_median', 0) * 100:.1f}%), so use it as an anchor, not proof.")
    if st["n"]:
        lines.append(f"Delivery record: {st['n']} receipts, lead time {st['ratio']:.2f}x the promise on average, {st['delayed'] * 100:.0f}% with a recorded delay.")
        if st["ratio"] and st["ratio"] > 1.15: lever.append("lead times run well over the promise: ask for a delivery-date guarantee or a late-delivery credit")
    if rep: lines.append(f"{rep} quality reports are on file for this supplier."); lever.append(f"{rep} quality reports: ask for inspection terms or a warranty extension")
    lines.append(f"Quoted lead time is about {s['base_lead_days']:.0f} days; the part is criticality {part['criticality']} of 5, so reliability of delivery matters more than a small price gap." if part["criticality"] >= 4 else f"Criticality is {part['criticality']} of 5, so price carries more weight than usual.")
    return jsonify(supplier=s["code"], part_no=part["part_no"], lines=lines, leverage=lever or ["no data-backed leverage points found"], meta={"note": "Assembled from model outputs and database facts; no generated prose. Check every number before quoting it."})


# ------------------------------------------------------------------ similar suppliers (contrastive embeddings)
@bp.get("/suppliers/<int:sid>/similar")
@require_perm("dashboard:read")
def similar_suppliers(sid):
    p = _prod("supplier_embedding")
    if not p: return jsonify(error="no production supplier_embedding"), 503
    art = _cached("supplier_embedding", lambda d: torch.load(d / "model.pt", weights_only=True))[0]; ids = list(art["ids"])
    if sid not in ids: return jsonify(error="supplier has too few receipts for an embedding (needs 3+)"), 404
    Z = np.array(art["Z"], np.float32); i = ids.index(sid); sim = Z @ Z[i]; sup = {r["id"]: r for r in g.db.execute("SELECT id,code,region,tier FROM suppliers").fetchall()}
    out = [{"id": ids[j], "code": sup[ids[j]]["code"], "region": sup[ids[j]]["region"], "tier": sup[ids[j]]["tier"], "similarity": float(sim[j])} for j in np.argsort(-sim) if j != i][:6]
    m = {k: v for k, v in p[1].items() if isinstance(v, (int, float))}
    return jsonify(supplier=sup[sid]["code"], similar=out, meta={"id_top1": m.get("id_top1"), "chance_top1": m.get("chance_top1"), "note": "Similarity of behaviour (lateness, lead ratio, defects, modes, price level), learned contrastively. Region and tier are not inputs."})
