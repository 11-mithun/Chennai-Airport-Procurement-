"""Phase 6 read/action endpoints (Zone 3: Network, Quality, Inventory). Explicit columns only; no hidden-truth columns are selected."""
import numpy as np
from flask import Blueprint, g, jsonify
from ..ml import phase6 as p6, reliability as rel
from ..rbac import require_perm
from ._util import act, body, day, int_arg
from .domain_routes import _on_hand, _scorer

bp = Blueprint("phase6", __name__, url_prefix="/api")
LATE = "(r.lead_days > CAST(ROUND(0.5 + 1.2*(s.promised_day-s.dispatch_day)) AS INTEGER))"


@bp.get("/network/spof")
@require_perm("dashboard:read")
def spof():
    ids = [r["id"] for r in g.db.execute("SELECT id FROM suppliers ORDER BY id").fetchall()]
    code = {r["id"]: r["code"] for r in g.db.execute("SELECT id,code FROM suppliers").fetchall()}
    edges = [(r["parent_id"], r["child_id"]) for r in g.db.execute("SELECT parent_id,child_id FROM supplier_links WHERE observed=1").fetchall()]
    edges += [(r["parent_id"], r["child_id"]) for r in g.db.execute("SELECT parent_id,child_id FROM link_labels WHERE label='confirmed'").fetchall()]
    edges = sorted(set(edges))
    post, meta = rel.posterior(g.db)
    p_own = {i: 1.0 - post[i]["mean"] if i in post else 0.2 for i in ids}
    rows = g.db.execute(f"SELECT p.supplier_id sid, r.received_day/14 b, AVG({LATE}) late FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments s ON s.po_id=p.id GROUP BY sid, b").fetchall()
    by = {}
    for r in rows: by.setdefault(r["sid"], {})[r["b"]] = r["late"]
    allb = sorted({b for d in by.values() for b in d}); arr = {s: np.array([d.get(b, np.nan) for b in allb]) for s, d in by.items()}
    arr = {s: np.where(np.isnan(a), np.nanmean(a) if (~np.isnan(a)).any() else 0, a) for s, a in arr.items()}
    w, n_used = p6.learn_transmission(arr, edges)
    A = p6._adj(ids, edges); bc = p6.betweenness(A); cuts = p6.cut_vertices(A); risk = p6.propagate(ids, edges, p_own, w)
    out = [{"id": i, "code": code[i], "own_risk": p_own[i], "propagated_risk": risk[i], "betweenness": bc[i], "cut_vertex": i in cuts,
            "stranded": p6.stranded(A, i) if i in cuts else 0, "degree": len(A[i])} for i in ids]
    out.sort(key=lambda r: (-r["propagated_risk"] * (1 + r["stranded"]), r["id"]))
    return jsonify(suppliers=out, meta={"transmission": w, "edges_used": n_used, "n_edges": len(edges), "reliability_informative": meta["informative"],
                                        "note": "Own risk is the shrunk late rate; it is not validated skill when reliability_informative is false."})


@bp.get("/quality/index")
@require_perm("dashboard:read")
def quality_index():
    rec = g.db.execute("SELECT p.supplier_id sid, r.received_day d FROM receipts r JOIN pos p ON p.id=r.po_id").fetchall()
    rep = g.db.execute("SELECT supplier_id sid, day d, text FROM sdr_reports").fetchall()
    if not rec: return jsonify(suppliers=[], meta={"informative": False})
    cut = int(max(r["d"] for r in rec) * 0.7); tr, te = {}, {}
    for r in rec: (tr if r["d"] <= cut else te).setdefault(r["sid"], [0, 0])[1] += 1
    for r in rep: (tr if r["d"] <= cut else te).setdefault(r["sid"], [0, 0])[0] += 1
    val = p6.quality_index({k: tuple(v) for k, v in tr.items()}, {k: tuple(v) for k, v in te.items()})
    d = {s: [0, 0] for s in {r["sid"] for r in rec}}
    for r in rec: d[r["sid"]][1] += 1
    for r in rep: d.setdefault(r["sid"], [0, 0])[0] += 1
    a, b = val["prior_a"], val["prior_b"]; sc = _scorer(); mix = {}
    if rep and sc.has("sdr_classifier"):
        labs, _ = sc.classify([r["text"] for r in rep])
        for r, l in zip(rep, labs): mix.setdefault(r["sid"], {}).setdefault(l, 0); mix[r["sid"]][l] += 1
    from scipy.stats import gamma
    code = {r["id"]: r["code"] for r in g.db.execute("SELECT id,code FROM suppliers").fetchall()}
    out = []
    for s, (dd, nn) in d.items():
        sh, rt = a + dd, b + nn
        out.append({"id": s, "code": code.get(s, str(s)), "reports": dd, "receipts": nn, "rate": sh / rt, "lo": float(gamma.ppf(0.1, sh, scale=1 / rt)), "hi": float(gamma.ppf(0.9, sh, scale=1 / rt)),
                    "top_class": max(mix[s], key=mix[s].get) if mix.get(s) else None})
    out.sort(key=lambda r: -r["rate"])
    return jsonify(suppliers=out, meta=val)


@bp.post("/quality/ad-match")
@require_perm("dashboard:read")
def ad_match():
    b = body(); text = str(b.get("text", "")).strip()[:1200]; k = int_arg(b.get("k"), 1, 20) or 5
    if len(text) < 10: return jsonify(error="text (>=10 chars) required"), 400
    sc = _scorer()
    if not sc.has("ad_encoder"): return jsonify(error="no production ad_encoder model"), 503
    return jsonify(matches=[{**m, "on_hand": _on_hand(m["part_id"])} for m in sc.ad_match(text, k)])


@bp.get("/inventory/rotables")
@require_perm("dashboard:read")
def rotables():
    from ..ml.rescore import cost_pref
    a, h = cost_pref(g.db); tau = a / (a + h); today = day(g.db); out = []
    for p in g.db.execute("SELECT id,part_no,family,criticality FROM parts WHERE is_rotable=1 ORDER BY id").fetchall():
        rows = [(r["shop"], (r["returned_day"] - r["removed_day"]) if r["returned_day"] is not None else None, today - r["removed_day"])
                for r in g.db.execute("SELECT shop,removed_day,returned_day FROM rotable_repairs WHERE part_id=?", (p["id"],)).fetchall()]
        if len(rows) < 3: continue
        shops, pooled = p6.turnaround_by_shop(rows); rate = len(rows) / max(today, 1)
        t = float(np.exp(pooled["pooled_mu"] + 0.5 * pooled["pooled_sigma"] ** 2)); need = p6.pool_size(rate, t, tau)
        oh = _on_hand(p["id"]); out.append({"part_id": p["id"], "part_no": p["part_no"], "family": p["family"], "criticality": p["criticality"], "removals": len(rows),
                                            "open": sum(1 for r in rows if r[1] is None), "removal_rate_per_100d": rate * 100, "mean_turnaround_days": t,
                                            "recommended_pool": need, "on_hand": oh, "shortfall": max(need - oh, 0), "shops": shops})
    out.sort(key=lambda r: (-r["shortfall"], r["part_id"]))
    return jsonify(parts=out, meta={"service_level": tau, "note": "Repair time is estimated per shop from past repairs (a repair still in progress counts as at least as long as it has taken so far) and blended with the average of all shops."})


@bp.get("/inventory/demand")
@require_perm("dashboard:read")
def demand():
    sc = _scorer(); S, ids, info = sc_demand_series(); out = []
    for i, pid in enumerate(ids):
        s = S[i]; mu_tsb = p6.tsb(s) * p6.H; mu = sc.demand_rate(s, info[pid]) if sc.has("demand_nn") and len(s) >= p6.L else None
        m = float(mu if mu is not None else mu_tsb); from scipy.stats import poisson
        out.append({"part_id": pid, "part_no": info[pid]["part_no"], "recent_4w": float(s[-4:].sum()), "forecast_4w": m, "p10": int(poisson.ppf(0.1, m)), "p90": int(poisson.ppf(0.9, m)),
                    "model": "nn" if mu is not None else "tsb", "weekly": [float(x) for x in s[-16:]]})
    met = next((m for m in g.db.execute("SELECT metrics FROM model_registry WHERE name='demand_nn' AND stage='production' ORDER BY version DESC LIMIT 1").fetchall()), None)
    import json
    return jsonify(parts=sorted(out, key=lambda r: -r["forecast_4w"]), meta=json.loads(met["metrics"]) if met else {})


def sc_demand_series():
    today = day(g.db); weeks = today // 7 + 1; parts = {r["id"]: dict(r) for r in g.db.execute("SELECT id,part_no,criticality,is_rotable FROM parts").fetchall()}
    S = {pid: np.zeros(weeks, np.float32) for pid in parts}
    for r in g.db.execute("SELECT part_id,created_day,qty FROM pos").fetchall(): S[r["part_id"]][min(r["created_day"] // 7, weeks - 1)] += r["qty"]
    ids = sorted(parts); return [S[i] for i in ids], ids, parts


@bp.get("/inventory/interchange/<int:pid>")
@require_perm("dashboard:read")
def interchange(pid):
    sc = _scorer()
    if not sc.has("ad_encoder"): return jsonify(error="no production ad_encoder model"), 503
    lab = {(r["part_a"], r["part_b"]): r["label"] for r in g.db.execute("SELECT part_a,part_b,label FROM interchange_labels WHERE part_a=? OR part_b=?", (pid, pid)).fetchall()}
    out = []
    for m in sc.similar_parts(pid, 8):
        l = lab.get((pid, m["part_id"])) or lab.get((m["part_id"], pid))
        if l != "rejected": out.append({**m, "on_hand": _on_hand(m["part_id"]), "label": l})
    cover = _on_hand(pid) + sum(o["on_hand"] for o in out if o["label"] == "confirmed")
    return jsonify(part_id=pid, own_on_hand=_on_hand(pid), cover_with_confirmed=cover, candidates=out)


@bp.post("/inventory/interchange/label")
@require_perm("inventory:write")
def interchange_label():
    b = body(); a, c, lab = int_arg(b.get("part_a")), int_arg(b.get("part_b")), b.get("label")
    if a is None or c is None or a == c or lab not in ("confirmed", "rejected"): return jsonify(error="part_a, part_b (different) and label required"), 400
    if g.db.execute("SELECT COUNT(*) FROM parts WHERE id IN (?,?)", (a, c)).fetchone()[0] != 2: return jsonify(error="not found"), 404
    d, actor = day(g.db), g.user["username"]
    act("inventory.interchange", f"{a}:{c}:{lab}", "inventory.interchange_labelled", f"part:{a}", {"other": c, "label": lab},
        lambda cn: cn.execute("INSERT OR REPLACE INTO interchange_labels VALUES (?,?,?,?,?)", (a, c, lab, actor, d)))
    return jsonify(ok=True), 201
