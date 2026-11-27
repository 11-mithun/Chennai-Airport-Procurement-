"""User actions. Each: @require_perm, validates input, writes via the single writer, audits, emits an event (-> SSE -> rescoring)."""
import json
import sqlite3
import threading
from flask import Blueprint, current_app, g, jsonify
from ..events import append_event
from ..rbac import require_perm
from ._util import act, body, day, ext, int_arg

bp = Blueprint("actions", __name__, url_prefix="/api")
TAGS = ("shop_visit", "borescope", "hold")


def _world_ready():
    return ext("sim").ready


@bp.post("/orders/<int:rid>/decide")
@require_perm("orders:decide")
def decide(rid):
    b = body(); action = b.get("action")
    if action not in ("approve", "defer", "reject", "split"):
        return jsonify(error="action must be approve|defer|reject|split"), 400
    r = g.db.execute("SELECT * FROM order_recs WHERE id=?", (rid,)).fetchone()
    if not r:
        return jsonify(error="not found"), 404
    if r["status"] not in ("pending", "deferred"):
        return jsonify(error=f"already {r['status']}"), 409
    qty = int_arg(b.get("qty", r["qty"]), 1, 50)
    if qty is None:
        return jsonify(error="qty 1..50"), 400
    if action in ("approve", "split") and not _world_ready():
        return jsonify(error="world not started"), 409
    if action == "split" and qty < 2:
        return jsonify(error="split needs qty >= 2"), 400
    actor, today = g.user["username"], day(g.db)
    sim = ext("sim")
    if action in ("approve", "split"):
        alt = None
        if action == "split":  # second PO goes to the next most reliable offer for the same part
            from ..ml import reliability as rel
            post, meta = rel.posterior(g.db); d = rel.default(meta["global_rate"])
            offs = g.db.execute("SELECT supplier_id,unit_price FROM supplier_parts WHERE part_id=? AND supplier_id!=?", (r["part_id"], r["supplier_id"])).fetchall()
            if not offs:
                return jsonify(error="no alternate supplier for this part"), 409
            alt = max(offs, key=lambda o: (post.get(o["supplier_id"], d)["mean"], -o["unit_price"]))
        price = g.db.execute("SELECT unit_price FROM supplier_parts WHERE supplier_id=? AND part_id=?", (r["supplier_id"], r["part_id"])).fetchone()["unit_price"]

        def _w(c):
            if c.execute("UPDATE order_recs SET status=? WHERE id=? AND status IN ('pending','deferred')", ("approved" if action == "approve" else "split", rid)).rowcount != 1:
                raise RuntimeError("race")
            q1 = qty if action == "approve" else qty - qty // 2
            ids = [sim.place_user_po(c, r["part_id"], r["supplier_id"], q1, r["engine_id"], price)]
            if alt:
                ids.append(sim.place_user_po(c, r["part_id"], alt["supplier_id"], qty // 2, r["engine_id"], alt["unit_price"]))
            c.execute("UPDATE order_recs SET decided_by=?,decided_day=?,po_ids=?,qty=? WHERE id=?", (actor, today, json.dumps(ids), qty, rid))
            return ids
        try:
            ids = act("order.decide", f"rec:{rid}:{action}", "order.decided", f"rec:{rid}", {"action": action, "qty": qty}, _w)
        except RuntimeError:
            return jsonify(error="already decided"), 409
        return jsonify(status="approved" if action == "approve" else "split", po_ids=ids)
    new = "deferred" if action == "defer" else "rejected"
    act("order.decide", f"rec:{rid}:{action}", "order.decided", f"rec:{rid}", {"action": action},
        lambda c: c.execute("UPDATE order_recs SET status=?,decided_by=?,decided_day=?,note=? WHERE id=?", (new, actor, today, str(b.get("note", ""))[:200], rid)))
    return jsonify(status=new)


@bp.post("/orders/costpref")
@require_perm("orders:decide")
def set_costpref():
    b = body()
    try:
        a, h = float(b["c_aog"]), float(b["c_hold"])
    except (KeyError, TypeError, ValueError):
        return jsonify(error="c_aog and c_hold numbers required"), 400
    if not (1 <= h <= 1e7 and 1 <= a <= 1e9):
        return jsonify(error="out of range"), 400
    act("costpref.set", f"{a}/{h}", "costpref.set", "world", {"c_aog": a, "c_hold": h, "tau": h / (h + a)},
        lambda c: c.execute("INSERT OR REPLACE INTO runtime_state(key,value) VALUES ('cost_pref',?)", (json.dumps({"c_aog": a, "c_hold": h}),)))
    return jsonify(c_aog=a, c_hold=h, tau=h / (h + a))


@bp.post("/fleet/<int:eid>/tag")
@require_perm("fleet:write")
def tag_engine(eid):
    tag = body().get("tag")
    if tag not in TAGS:
        return jsonify(error=f"tag must be one of {TAGS}"), 400
    if not g.db.execute("SELECT 1 FROM engines WHERE id=?", (eid,)).fetchone():
        return jsonify(error="not found"), 404
    d, actor = day(g.db), g.user["username"]
    act("fleet.tag", f"engine:{eid}:{tag}", "fleet.tagged", f"engine:{eid}", {"tag": tag},
        lambda c: c.execute("INSERT INTO engine_tags(engine_id,day,tag,actor) VALUES (?,?,?,?)", (eid, d, tag, actor)))
    return jsonify(ok=True), 201


@bp.post("/receipts")
@require_perm("shipments:write")
def log_receipt():
    b = body(); po = int_arg(b.get("po_id")); cause = b.get("delay_cause", "none")
    if po is None or cause not in ("none", "supplier", "customs", "transport", "documentation"):
        return jsonify(error="po_id and valid delay_cause required"), 400
    d = day(g.db)

    def _w(c):
        sh = c.execute("SELECT dispatch_day FROM shipments WHERE po_id=? AND status='in_transit'", (po,)).fetchone()
        if not sh:
            raise LookupError
        c.execute("INSERT INTO receipts(po_id,received_day,lead_days,delay_cause,source) VALUES (?,?,?,?,'user')", (po, d, d - sh[0], cause))
        c.execute("UPDATE shipments SET status='delivered' WHERE po_id=?", (po,)); c.execute("UPDATE pos SET status='received' WHERE id=?", (po,))
    try:
        act("receipt.log", f"po:{po}", "receipt.logged", f"po:{po}", {"delay_cause": cause}, _w)
    except LookupError:
        return jsonify(error="no in-transit shipment for that PO"), 404
    return jsonify(ok=True), 201


@bp.post("/inventory/move")
@require_perm("inventory:write")
def inv_move():
    b = body(); pid, qty, kind = int_arg(b.get("part_id")), int_arg(b.get("qty"), 1, 10000), b.get("kind")
    if pid is None or qty is None or kind not in ("issue", "receive"):
        return jsonify(error="part_id, qty, kind(issue|receive) required"), 400
    if not g.db.execute("SELECT 1 FROM parts WHERE id=?", (pid,)).fetchone():
        return jsonify(error="not found"), 404
    from .domain_routes import _on_hand
    if kind == "issue" and _on_hand(pid) < qty:
        return jsonify(error="insufficient stock"), 409
    d, actor = day(g.db), g.user["username"]
    act("inventory.move", f"part:{pid}:{kind}:{qty}", "inventory.moved", f"part:{pid}", {"kind": kind, "qty": qty},
        lambda c: c.execute("INSERT INTO inventory_moves(part_id,kind,qty,actor,day) VALUES (?,?,?,?,?)", (pid, kind, qty, actor, d)))
    return jsonify(on_hand=_on_hand(pid)), 201


@bp.post("/suppliers/<int:sid>/shortlist")
@require_perm("suppliers:write")
def shortlist(sid):
    b = body(); pid = int_arg(b.get("part_id")); on = bool(b.get("on", True))
    if pid is None or not g.db.execute("SELECT 1 FROM supplier_parts WHERE supplier_id=? AND part_id=?", (sid, pid)).fetchone():
        return jsonify(error="supplier does not offer that part"), 404
    actor = g.user["username"]
    sql, args = (("INSERT OR IGNORE INTO shortlist VALUES (?,?,?)", (sid, pid, actor)) if on else ("DELETE FROM shortlist WHERE supplier_id=? AND part_id=?", (sid, pid)))
    act("supplier.shortlist", f"{sid}:{pid}:{on}", "supplier.shortlisted", f"supplier:{sid}", {"part_id": pid, "on": on}, lambda c: c.execute(sql, args))
    return jsonify(ok=True)


@bp.post("/network/links/label")
@require_perm("suppliers:write")
def label_link():
    b = body(); p, c_, lab = int_arg(b.get("parent_id")), int_arg(b.get("child_id")), b.get("label")
    if p is None or c_ is None or lab not in ("confirmed", "rejected") or p == c_:
        return jsonify(error="parent_id, child_id, label(confirmed|rejected) required"), 400
    n = g.db.execute("SELECT COUNT(*) FROM suppliers WHERE id IN (?,?)", (p, c_)).fetchone()[0]
    if n != 2:
        return jsonify(error="unknown supplier"), 404
    d, actor = day(g.db), g.user["username"]
    act("network.label", f"{p}->{c_}:{lab}", "network.labelled", f"link:{p}-{c_}", {"label": lab},
        lambda c: c.execute("INSERT OR REPLACE INTO link_labels VALUES (?,?,?,?,?)", (p, c_, lab, actor, d)))
    return jsonify(ok=True), 201


@bp.post("/quality/classify")
@require_perm("quality:write")
def classify():
    b = body(); text = str(b.get("text", "")).strip()[:600]; sid, pid = int_arg(b.get("supplier_id")), int_arg(b.get("part_id"))
    if len(text) < 10 or sid is None or pid is None:
        return jsonify(error="text (>=10 chars), supplier_id, part_id required"), 400
    if not g.db.execute("SELECT 1 FROM supplier_parts WHERE supplier_id=? AND part_id=?", (sid, pid)).fetchone():
        return jsonify(error="supplier does not offer that part"), 404
    from .domain_routes import _scorer
    sc = _scorer()
    if not sc.has("sdr_classifier"):
        return jsonify(error="no production sdr_classifier model"), 503
    labs, pr = sc.classify([text]); d = day(g.db)
    rid = act("quality.report", f"s{sid}:p{pid}", "quality.reported", f"supplier:{sid}", {"label": labs[0], "confidence": float(pr[0].max())},
              lambda c: c.execute("INSERT INTO sdr_reports(day,supplier_id,part_id,text,gen_label,source) VALUES (?,?,?,?,'unlabeled','user')", (d, sid, pid, text)).lastrowid)
    return jsonify(id=rid, predicted=labs[0], confidence=float(pr[0].max())), 201


@bp.post("/models/<name>/<int:version>/stage")
@require_perm("models:promote")
def set_stage(name, version):
    stage = body().get("stage")
    if stage not in ("production", "archived", "candidate"):
        return jsonify(error="stage invalid"), 400
    if not g.db.execute("SELECT 1 FROM model_registry WHERE name=? AND version=?", (name, version)).fetchone():
        return jsonify(error="not found"), 404
    from ..ml import registry as reg
    act("model.stage", f"{name}:v{version}:{stage}", "model.stage_changed", f"model:{name}", {"version": version, "stage": stage}, lambda c: _stage(c, name, version, stage))
    ext("scorer_box")["s"] = None
    return jsonify(ok=True)


def _stage(c, name, version, stage):
    if stage == "production":
        c.execute("UPDATE model_registry SET stage='archived' WHERE name=? AND stage='production'", (name,))
    c.execute("UPDATE model_registry SET stage=? WHERE name=? AND version=?", (stage, name, version))


_train_lock = threading.Lock()


@bp.post("/models/train")
@require_perm("models:train")
def train():
    quick = bool(body().get("quick", True)); app = current_app._get_current_object()
    if not _train_lock.acquire(blocking=False):
        return jsonify(error="training already running"), 409
    actor = g.user["username"]

    def _run():
        try:
            from ..ml.train import train_all
            append_event(app.extensions["writer"], app.extensions["hub"], "model.train_started", actor, "user", "pipeline", {"quick": quick})
            train_all(app, quick=quick)
            app.extensions["scorer_box"]["s"] = None
            append_event(app.extensions["writer"], app.extensions["hub"], "model.train_finished", "pipeline", "model", "pipeline", {"quick": quick})
        except Exception as exc:  # noqa: BLE001
            append_event(app.extensions["writer"], app.extensions["hub"], "model.train_failed", "pipeline", "model", "pipeline", {"error": str(exc)[:200]})
        finally:
            _train_lock.release()
    act("model.train", f"quick={quick}", "model.train_requested", "pipeline", {"quick": quick})
    threading.Thread(target=_run, name="train", daemon=True).start()
    return jsonify(started=True), 202
