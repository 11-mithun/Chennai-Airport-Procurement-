"""Read endpoints for every page. Explicit column lists only: hidden generator truth (engines.fail_cycle, suppliers.gen_*, shipments.gen_*,
sdr_reports.gen_label, supplier_links.observed=0) is NEVER selected."""
import json
from flask import Blueprint, g, jsonify, request
from ..ml import reliability as rel
from ..rbac import require_perm
from ._util import day, ext, int_arg

bp = Blueprint("domain", __name__, url_prefix="/api")
SUP_COLS = "id,code,region,tier,base_lead_days"


def _latest_pred(model):
    rows = g.db.execute("SELECT entity,day,payload FROM predictions WHERE model=? AND id IN (SELECT MAX(id) FROM predictions WHERE model=? GROUP BY entity)", (model, model)).fetchall()
    return {r["entity"]: {**json.loads(r["payload"]), "day": r["day"]} for r in rows}


def _scorer():
    from ..ml.score import Scorer
    sc = ext("scorer_box")
    if sc.get("s") is None:  # own long-lived connection: g.db closes at request end
        from ..db import connect
        from flask import current_app
        sc["s"] = Scorer(connect(current_app.config["DB_PATH"]))
    return sc["s"]


@bp.get("/dashboard")
@require_perm("dashboard:read")
def dashboard():
    c = g.db
    recs = c.execute("SELECT status,COUNT(*) n, AVG(p_aog_now) p FROM order_recs GROUP BY status").fetchall()
    pend = c.execute("SELECT p_aog_now,rul_mean,lead_p50,wait_days FROM order_recs WHERE status='pending'").fetchall()
    risk = 100 * sum(r["p_aog_now"] for r in pend) / len(pend) if pend else None
    return jsonify(day=day(c), risk_index=risk, expected_aog_orders=sum(r["p_aog_now"] for r in pend), order_now=sum(1 for r in pend if r["wait_days"] == 0),
                   rec_status={r["status"]: r["n"] for r in recs}, engines=c.execute("SELECT COUNT(*) FROM engines WHERE status='active'").fetchone()[0],
                   open_pos=c.execute("SELECT COUNT(*) FROM pos WHERE status='open'").fetchone()[0], suppliers=c.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0],
                   reliability_validation=rel.validate(c))


@bp.get("/fleet")
@require_perm("dashboard:read")
def fleet():
    pred = _latest_pred("rul"); hp = _latest_pred("health")
    out = []
    for e in g.db.execute("SELECT id,serial,family,cycle,status FROM engines WHERE status='active' ORDER BY id").fetchall():
        d = dict(e); d["rul"] = pred.get(f"engine:{e['id']}"); d["health"] = hp.get(f"engine:{e['id']}")
        d["tags"] = [dict(t) for t in g.db.execute("SELECT tag,day,actor FROM engine_tags WHERE engine_id=? ORDER BY id DESC LIMIT 3", (e["id"],)).fetchall()]
        out.append(d)
    return jsonify(out)


@bp.get("/fleet/<int:eid>")
@require_perm("dashboard:read")
def engine_detail(eid):
    e = g.db.execute("SELECT id,serial,family,cycle,status FROM engines WHERE id=?", (eid,)).fetchone()
    if not e:
        return jsonify(error="not found"), 404
    sens = g.db.execute("SELECT cycle,day,s2,s3,s4,s7,s11,s12 FROM sensor_readings WHERE engine_id=? ORDER BY cycle DESC LIMIT 80", (eid,)).fetchall()
    hist = g.db.execute("SELECT day,payload FROM predictions WHERE model='rul' AND entity=? ORDER BY day", (f"engine:{eid}",)).fetchall()
    hh = g.db.execute("SELECT day,payload FROM predictions WHERE model='health' AND entity=? ORDER BY day", (f"engine:{eid}",)).fetchall()
    return jsonify(engine=dict(e), sensors=[dict(s) for s in sens][::-1], health_history=[{"day": h["day"], **{k: v for k, v in json.loads(h["payload"]).items() if k != "survival"}} for h in hh],
                   health=(lambda p: {**json.loads(p["payload"]), "day": p["day"]} if p else None)(g.db.execute("SELECT day,payload FROM predictions WHERE model='health' AND entity=? ORDER BY id DESC LIMIT 1", (f"engine:{eid}",)).fetchone()), rul_history=[{"day": h["day"], **json.loads(h["payload"])} for h in hist],
                   tags=[dict(t) for t in g.db.execute("SELECT tag,day,actor FROM engine_tags WHERE engine_id=? ORDER BY id DESC", (eid,)).fetchall()])


@bp.get("/orders")
@require_perm("dashboard:read")
def orders():
    st = request.args.get("status")
    q = """SELECT o.id,o.engine_id,e.serial,o.part_id,p.part_no,p.family,p.criticality,o.supplier_id,s.code supplier,o.qty,o.day,o.rul_mean,o.rul_lo,o.rul_hi,
                  o.lead_p10,o.lead_p50,o.lead_p90,o.reliability,o.wait_days,o.gap_quantile_days,o.p_aog_now,o.tau,o.status,o.decided_by,o.po_ids
           FROM order_recs o JOIN engines e ON e.id=o.engine_id JOIN parts p ON p.id=o.part_id JOIN suppliers s ON s.id=o.supplier_id"""
    args = ()
    if st:
        q += " WHERE o.status=?"; args = (st,)
    rows = g.db.execute(q + " ORDER BY o.p_aog_now DESC LIMIT 200", args).fetchall()
    return jsonify([{**dict(r), "po_ids": json.loads(r["po_ids"])} for r in rows])


@bp.get("/orders/costpref")
@require_perm("dashboard:read")
def costpref():
    from ..ml.rescore import cost_pref
    a, h = cost_pref(g.db)
    return jsonify(c_aog=a, c_hold=h, tau=h / (h + a))


@bp.get("/pos")
@require_perm("dashboard:read")
def pos():
    rows = g.db.execute("""SELECT p.id,p.part_id,pa.part_no,p.supplier_id,s.code supplier,p.qty,p.unit_price,p.created_day,p.status,p.origin,sh.mode,sh.dispatch_day,sh.promised_day,sh.status ship_status
                           FROM pos p JOIN parts pa ON pa.id=p.part_id JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN shipments sh ON sh.po_id=p.id ORDER BY p.id DESC LIMIT 100""").fetchall()
    return jsonify([dict(r) for r in rows])


@bp.get("/suppliers")
@require_perm("dashboard:read")
def suppliers():
    post, meta = rel.posterior(g.db); d = rel.default(meta["global_rate"])
    out = []
    for s in g.db.execute(f"SELECT {SUP_COLS} FROM suppliers ORDER BY id").fetchall():
        out.append({**dict(s), "reliability": post.get(s["id"], d)})
    return jsonify(out)


@bp.get("/suppliers/<int:sid>")
@require_perm("dashboard:read")
def supplier(sid):
    s = g.db.execute(f"SELECT {SUP_COLS} FROM suppliers WHERE id=?", (sid,)).fetchone()
    if not s:
        return jsonify(error="not found"), 404
    post, meta = rel.posterior(g.db)
    parts = g.db.execute("SELECT p.id,p.part_no,p.family,sp.unit_price,EXISTS(SELECT 1 FROM shortlist x WHERE x.supplier_id=sp.supplier_id AND x.part_id=p.id) shortlisted FROM supplier_parts sp JOIN parts p ON p.id=sp.part_id WHERE sp.supplier_id=? ORDER BY p.id", (sid,)).fetchall()
    lt = g.db.execute("SELECT r.received_day,r.lead_days,r.delay_cause,sh.promised_day-sh.dispatch_day promised FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments sh ON sh.po_id=p.id WHERE p.supplier_id=? ORDER BY r.id DESC LIMIT 40", (sid,)).fetchall()
    return jsonify(supplier=dict(s), reliability=post.get(sid, rel.default(meta["global_rate"])), parts=[dict(p) for p in parts], receipts=[dict(r) for r in lt],
                   sdr_count=g.db.execute("SELECT COUNT(*) FROM sdr_reports WHERE supplier_id=?", (sid,)).fetchone()[0])


@bp.get("/parts")
@require_perm("dashboard:read")
def parts():
    rows = g.db.execute("SELECT id,part_no,family,criticality,unit_cost,is_rotable FROM parts ORDER BY id").fetchall()
    return jsonify([{**dict(r), "on_hand": _on_hand(r["id"])} for r in rows])


def _on_hand(pid):
    c = g.db
    rec = c.execute("SELECT COALESCE(SUM(qty),0) FROM pos WHERE part_id=? AND status='received'", (pid,)).fetchone()[0]
    mv = c.execute("SELECT COALESCE(SUM(CASE kind WHEN 'receive' THEN qty ELSE -qty END),0) FROM inventory_moves WHERE part_id=?", (pid,)).fetchone()[0]
    return int(rec + mv)


@bp.get("/parts/<int:pid>/passport")
@require_perm("dashboard:read")
def passport(pid):
    p = g.db.execute("SELECT id,part_no,family,criticality,unit_cost,is_rotable,shelf_life_days,source FROM parts WHERE id=?", (pid,)).fetchone()
    if not p:
        return jsonify(error="not found"), 404
    post, meta = rel.posterior(g.db); d = rel.default(meta["global_rate"])
    offers = [{**dict(r), "reliability": post.get(r["supplier_id"], d)} for r in g.db.execute("SELECT sp.supplier_id,s.code,s.region,sp.unit_price FROM supplier_parts sp JOIN suppliers s ON s.id=sp.supplier_id WHERE sp.part_id=? ORDER BY sp.unit_price", (pid,)).fetchall()]
    pos_ = g.db.execute("SELECT id,supplier_id,qty,unit_price,created_day,status,origin FROM pos WHERE part_id=? ORDER BY id DESC LIMIT 15", (pid,)).fetchall()
    recs = g.db.execute("SELECT id,engine_id,status,wait_days,p_aog_now,rul_mean,lead_p50 FROM order_recs WHERE part_id=?", (pid,)).fetchall()
    sdr = g.db.execute("SELECT COUNT(*) FROM sdr_reports WHERE part_id=?", (pid,)).fetchone()[0]
    return jsonify(part=dict(p), on_hand=_on_hand(pid), offers=offers, pos=[dict(r) for r in pos_], recs=[dict(r) for r in recs], sdr_count=sdr)


@bp.get("/lead")
@require_perm("dashboard:read")
def lead():
    rows = g.db.execute("""SELECT s.region,COUNT(*) n,AVG(r.lead_days) mean_days,AVG(r.lead_days*1.0/MAX(sh.promised_day-sh.dispatch_day,1)) ratio,
                                  AVG(r.delay_cause!='none') delay_rate FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments sh ON sh.po_id=p.id JOIN suppliers s ON s.id=p.supplier_id GROUP BY s.region""").fetchall()
    causes = g.db.execute("SELECT delay_cause cause,COUNT(*) n FROM receipts GROUP BY delay_cause").fetchall()
    open_ = g.db.execute("""SELECT p.id po_id,s.code supplier,sh.mode,sh.dispatch_day,sh.promised_day FROM shipments sh JOIN pos p ON p.id=sh.po_id JOIN suppliers s ON s.id=p.supplier_id WHERE sh.status='in_transit' ORDER BY sh.promised_day LIMIT 60""").fetchall()
    return jsonify(by_region=[dict(r) for r in rows], causes=[dict(r) for r in causes], in_transit=[dict(r) for r in open_], day=day(g.db))


@bp.get("/network")
@require_perm("dashboard:read")
def network():
    nodes = [dict(r) for r in g.db.execute(f"SELECT {SUP_COLS} FROM suppliers").fetchall()]
    edges = [dict(r, kind="known") for r in g.db.execute("SELECT parent_id,child_id FROM supplier_links WHERE observed=1").fetchall()]
    lab = {(r["parent_id"], r["child_id"]): r["label"] for r in g.db.execute("SELECT parent_id,child_id,label FROM link_labels").fetchall()}
    for (p, c), l in lab.items():
        if l == "confirmed":
            edges.append({"parent_id": p, "child_id": c, "kind": "confirmed"})
    return jsonify(nodes=nodes, edges=edges)


@bp.get("/network/hidden")
@require_perm("dashboard:read")
def hidden():
    sc = _scorer()
    if not sc.has("link_sage"):
        return jsonify([])
    id_of = {r["id"]: r["code"] for r in g.db.execute("SELECT id,code FROM suppliers").fetchall()}
    lab = {(r["parent_id"], r["child_id"]) for r in g.db.execute("SELECT parent_id,child_id FROM link_labels").fetchall()}
    out = [{"parent_id": p, "child_id": c, "parent": id_of.get(p, str(p)), "child": id_of.get(c, str(c)), "score": s} for p, c, s in sc.links() if (p, c) not in lab][:25]
    return jsonify(out)


@bp.get("/quality/reports")
@require_perm("dashboard:read")
def reports():
    rows = g.db.execute("SELECT r.id,r.day,r.supplier_id,s.code supplier,r.part_id,p.part_no,r.text,r.source FROM sdr_reports r JOIN suppliers s ON s.id=r.supplier_id JOIN parts p ON p.id=r.part_id ORDER BY r.id DESC LIMIT 30").fetchall()
    out = [dict(r) for r in rows]
    sc = _scorer()
    if out and sc.has("sdr_classifier"):
        labs, pr = sc.classify([r["text"] for r in out])
        for r, l, p in zip(out, labs, pr):
            r["predicted"] = l; r["confidence"] = float(p.max())
    return jsonify(out)


@bp.get("/inventory")
@require_perm("dashboard:read")
def inventory():
    return parts()


@bp.get("/models")
@require_perm("dashboard:read")
def models():
    rows = g.db.execute("SELECT id,name,version,metrics,stage,created_at FROM model_registry ORDER BY name,version DESC").fetchall()
    return jsonify([{**dict(r), "metrics": json.loads(r["metrics"])} for r in rows])


@bp.get("/events/history")
@require_perm("events:read")
def history():
    after, lim = int_arg(request.args.get("after", 0), 0) or 0, int_arg(request.args.get("limit", 100), 1, 500) or 100
    rows = g.db.execute("SELECT id,ts,type,actor,entity,source,payload FROM events WHERE id>? ORDER BY id LIMIT ?", (after, lim)).fetchall()
    return jsonify([{**dict(r), "payload": json.loads(r["payload"])} for r in rows])


@bp.get("/replay")
@require_perm("events:read")
def replay():
    """Time Scrubber: derive world state as of event id `upto` from recorded history (no hypothetical scenarios)."""
    upto = int_arg(request.args.get("upto"), 0)
    if upto is None:
        return jsonify(error="upto required"), 400
    rows = g.db.execute("SELECT id,type,payload FROM events WHERE id<=? ORDER BY id", (upto,)).fetchall()
    st = {"event_id": upto, "day": 0, "pos_created": 0, "delivered": 0, "decisions": 0, "rescores": 0, "risk_index": None}
    for r in rows:
        p = json.loads(r["payload"])
        if r["type"] == "sim.tick":
            st["day"] = p.get("day", st["day"]); st["pos_created"] += p.get("pos_created", 0); st["delivered"] += p.get("delivered", 0)
        elif r["type"] == "order.decided":
            st["decisions"] += 1
        elif r["type"] == "model.rescored":
            st["rescores"] += 1; st["risk_index"] = p.get("risk_index")
    st["max_event_id"] = g.db.execute("SELECT COALESCE(MAX(id),0) FROM events").fetchone()[0]
    return jsonify(st)


@bp.get("/audit")
@require_perm("audit:read")
def audit():
    rows = g.db.execute("SELECT id,ts,actor,action,target FROM audit_log ORDER BY id DESC LIMIT 200").fetchall()
    return jsonify([dict(r) for r in rows])


@bp.get("/search")
@require_perm("dashboard:read")
def search():
    q = (request.args.get("q") or "").strip()[:40]
    if len(q) < 2:
        return jsonify([])
    like = f"%{q.replace('%', '').replace('_', '')}%"
    out = [{"kind": "part", "id": r["id"], "label": r["part_no"], "sub": r["family"]} for r in g.db.execute("SELECT id,part_no,family FROM parts WHERE part_no LIKE ? OR family LIKE ? LIMIT 6", (like, like))]
    out += [{"kind": "supplier", "id": r["id"], "label": r["code"], "sub": r["region"]} for r in g.db.execute("SELECT id,code,region FROM suppliers WHERE code LIKE ? OR region LIKE ? LIMIT 6", (like, like))]
    out += [{"kind": "engine", "id": r["id"], "label": r["serial"], "sub": r["family"]} for r in g.db.execute("SELECT id,serial,family FROM engines WHERE serial LIKE ? OR family LIKE ? LIMIT 6", (like, like))]
    return jsonify(out)
