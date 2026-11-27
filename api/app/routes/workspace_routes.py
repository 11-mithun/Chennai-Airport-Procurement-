"""Workspace endpoints: airline profile and fleet, task list, parts catalog, purchase requests, dropdown options and the dashboard overview.
User input only; hidden generator truth is never selected here."""
import json
from flask import Blueprint, g, jsonify, request
from .. import workspace as ws
from ..rbac import require_perm
from ._util import act, body, day, ext, int_arg

bp = Blueprint("workspace", __name__, url_prefix="/api")
PRIORITIES = ("low", "normal", "high")


def _txt(v, n):
    return str(v or "").strip()[:n]


def _bad(msg):
    return jsonify(error=msg), 400


# ----------------------------------------------------------------------------- airline profile and fleet
@bp.get("/operator")
@require_perm("dashboard:read")
def operator():
    c = g.db
    return jsonify(operator=ws.get_json(c, "operator", ws.DEFAULT_OPERATOR), fleet_types=ws.get_json(c, "fleet_types", ws.DEFAULT_FLEET),
                   aircraft_types=ws.AIRCRAFT_TYPES, airline_suggestions=ws.AIRLINE_SUGGESTIONS,
                   note="All airline, aircraft and part data in this demo is simulated.")


@bp.put("/operator")
@require_perm("settings:write")
def put_operator():
    b = body(); cur = ws.get_json(g.db, "operator", ws.DEFAULT_OPERATOR)
    new = {"airline": _txt(b.get("airline", cur["airline"]), 60), "iata": _txt(b.get("iata", cur["iata"]), 3).upper(), "icao": _txt(b.get("icao", cur["icao"]), 4).upper(),
           "base": _txt(b.get("base", cur["base"]), 4).upper(), "reg_prefix": _txt(b.get("reg_prefix", cur["reg_prefix"]), 4).upper()}
    if len(new["airline"]) < 2: return _bad("airline name needs 2+ characters")
    if not new["reg_prefix"]: return _bad("registration prefix is required, for example VT-")
    act("operator.update", new["airline"], "operator.updated", "operator", new, lambda c: c.execute("INSERT INTO runtime_state(key,value) VALUES ('operator',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(new),)))
    return jsonify(new)


@bp.put("/airline/fleet-types")
@require_perm("settings:write")
def put_fleet_types():
    """Set how many aircraft of each type the airline flies. Lowering a count only removes aircraft that have no engine fitted."""
    b = body(); fleet = b.get("fleet_types")
    if not isinstance(fleet, dict): return _bad("fleet_types must be an object such as {\"A320neo\": 4}")
    clean = {}
    for code, n in fleet.items():
        n = int_arg(n, 0, 200)
        if code not in ws.TYPE_CODES or n is None: return _bad(f"unknown aircraft type or count: {code}")
        if n: clean[code] = n
    if not clean: return _bad("add at least one aircraft type")

    def _w(c):
        c.execute("INSERT INTO runtime_state(key,value) VALUES ('fleet_types',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps(clean),))
        for code in ws.TYPE_CODES:
            have = [r[0] for r in c.execute("SELECT id FROM aircraft WHERE type_code=? ORDER BY id DESC", (code,)).fetchall()]
            extra = len(have) - clean.get(code, 0)
            for aid in have:
                if extra <= 0: break
                if not c.execute("SELECT 1 FROM engine_aircraft WHERE aircraft_id=?", (aid,)).fetchone(): c.execute("DELETE FROM aircraft WHERE id=?", (aid,)); extra -= 1
    act("fleet.update", json.dumps(clean), "fleet.updated", "fleet", clean, _w)
    ws.ensure_fleet(ext("writer"))
    return jsonify(fleet_types=clean)


@bp.get("/airline/fleet")
@require_perm("dashboard:read")
def fleet():
    ws.ensure_fleet(ext("writer")); c = g.db
    rows = c.execute("""SELECT a.id,a.tail,a.type_code,a.status,e.id engine_id,e.serial,ea.position FROM aircraft a LEFT JOIN engine_aircraft ea ON ea.aircraft_id=a.id
                        LEFT JOIN engines e ON e.id=ea.engine_id ORDER BY a.id, ea.position""").fetchall()
    out = {}
    for r in rows:
        a = out.setdefault(r["id"], {"id": r["id"], "tail": r["tail"], "type_code": r["type_code"], "status": r["status"], "engines": []})
        if r["engine_id"]: a["engines"].append({"engine_id": r["engine_id"], "serial": r["serial"], "position": r["position"]})
    return jsonify(aircraft=list(out.values()), types=ws.get_json(c, "fleet_types", ws.DEFAULT_FLEET))


# ----------------------------------------------------------------------------- tasks
@bp.get("/tasks")
@require_perm("dashboard:read")
def tasks():
    rows = g.db.execute("SELECT id,title,note,priority,due_day,done,done_day,created_by,created_day FROM tasks ORDER BY done, CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, COALESCE(due_day,999999), id DESC LIMIT 200").fetchall()
    return jsonify(day=day(g.db), tasks=[dict(r) for r in rows])


@bp.post("/tasks")
@require_perm("tasks:write")
def add_task():
    b = body(); title = _txt(b.get("title"), 120); prio = b.get("priority", "normal"); due_in = b.get("due_in_days")
    if len(title) < 2: return _bad("write what needs doing (2+ characters)")
    if prio not in PRIORITIES: return _bad("priority must be low, normal or high")
    today = day(g.db); due = None
    if due_in not in (None, ""):
        n = int_arg(due_in, 0, 365)
        if n is None: return _bad("due in days must be 0 to 365")
        due = today + n
    me = g.user["username"]
    tid = act("task.add", title, "task.added", "task", {"title": title}, lambda c: c.execute("INSERT INTO tasks(title,note,priority,due_day,created_by,created_day) VALUES (?,?,?,?,?,?)", (title, _txt(b.get("note"), 300) or None, prio, due, me, today)).lastrowid)
    return jsonify(id=tid), 201


@bp.patch("/tasks/<int:tid>")
@require_perm("tasks:write")
def patch_task(tid):
    b = body(); r = g.db.execute("SELECT id FROM tasks WHERE id=?", (tid,)).fetchone()
    if r is None: return jsonify(error="no such task"), 404
    sets, vals, today = [], [], day(g.db)
    if "done" in b: sets += ["done=?", "done_day=?"]; vals += [1 if b["done"] else 0, today if b["done"] else None]
    if "title" in b:
        t = _txt(b["title"], 120)
        if len(t) < 2: return _bad("write what needs doing (2+ characters)")
        sets.append("title=?"); vals.append(t)
    if "priority" in b:
        if b["priority"] not in PRIORITIES: return _bad("priority must be low, normal or high")
        sets.append("priority=?"); vals.append(b["priority"])
    if not sets: return _bad("nothing to change")
    act("task.update", tid, "task.updated", f"task:{tid}", {k: b[k] for k in ("done", "title", "priority") if k in b}, lambda c: c.execute(f"UPDATE tasks SET {','.join(sets)} WHERE id=?", (*vals, tid)))
    return jsonify(ok=True)


@bp.delete("/tasks/<int:tid>")
@require_perm("tasks:write")
def del_task(tid):
    if g.db.execute("SELECT 1 FROM tasks WHERE id=?", (tid,)).fetchone() is None: return jsonify(error="no such task"), 404
    act("task.delete", tid, "task.deleted", f"task:{tid}", {}, lambda c: c.execute("DELETE FROM tasks WHERE id=?", (tid,)))
    return jsonify(ok=True)


# ----------------------------------------------------------------------------- catalog
def _item_json(r):
    d = dict(r); d["low_stock"] = d["stock_qty"] < d["min_qty"]; return d


@bp.get("/catalog")
@require_perm("dashboard:read")
def catalog():
    q, cat = _txt(request.args.get("q"), 60).lower(), _txt(request.args.get("category"), 40)
    rows = [_item_json(r) for r in g.db.execute("SELECT id,category,name,part_no,aircraft_types,supplier,unit_price,lead_days,stock_qty,min_qty,source FROM catalog_items ORDER BY category,name").fetchall()]
    if cat: rows = [r for r in rows if r["category"] == cat]
    if q: rows = [r for r in rows if q in (r["name"] + " " + r["part_no"] + " " + r["supplier"] + " " + r["aircraft_types"]).lower()]
    counts = {}
    for r in g.db.execute("SELECT category, COUNT(*) n, SUM(CASE WHEN stock_qty < min_qty THEN 1 ELSE 0 END) low FROM catalog_items GROUP BY category").fetchall(): counts[r["category"]] = {"items": r["n"], "low": r["low"]}
    return jsonify(items=rows, categories=[{"name": n, **counts.get(n, {"items": 0, "low": 0})} for n in ws.CATEGORIES], suppliers=sorted({r["supplier"] for r in g.db.execute("SELECT supplier FROM catalog_items").fetchall()}))


def _item_fields(b, partial=False):
    out = {}
    spec = {"category": 40, "name": 80, "part_no": 30, "aircraft_types": 160, "supplier": 80}
    for k, n in spec.items():
        if k in b or not partial:
            out[k] = _txt(b.get(k), n)
            if k in ("name", "part_no", "supplier", "category") and not out[k]: return None, f"{k.replace('_', ' ')} is required"
    if out.get("category") and out["category"] not in ws.CATEGORIES: return None, "pick one of the listed categories"
    for k, hi in (("unit_price", 10**8), ("lead_days", 730), ("stock_qty", 10**6), ("min_qty", 10**6)):
        if k in b or not partial:
            try: v = float(b.get(k, 0)) if k == "unit_price" else int(b.get(k, 0))
            except (TypeError, ValueError): return None, f"{k.replace('_', ' ')} must be a number"
            if v < 0 or v > hi: return None, f"{k.replace('_', ' ')} must be between 0 and {hi}"
            out[k] = v
    return out, None


@bp.post("/catalog")
@require_perm("catalog:write")
def add_item():
    f, err = _item_fields(body())
    if err: return _bad(err)
    if g.db.execute("SELECT 1 FROM catalog_items WHERE part_no=?", (f["part_no"],)).fetchone(): return jsonify(error="that part number already exists"), 409
    me = g.user["username"]
    iid = act("catalog.add", f["part_no"], "catalog.added", f"catalog:{f['part_no']}", {"name": f["name"]},
              lambda c: c.execute("INSERT INTO catalog_items(category,name,part_no,aircraft_types,supplier,unit_price,lead_days,stock_qty,min_qty,source,created_by) VALUES (?,?,?,?,?,?,?,?,?,'user',?)",
                                  (f["category"], f["name"], f["part_no"], f["aircraft_types"], f["supplier"], f["unit_price"], f["lead_days"], f["stock_qty"], f["min_qty"], me)).lastrowid)
    return jsonify(id=iid), 201


@bp.patch("/catalog/<int:iid>")
@require_perm("catalog:write")
def patch_item(iid):
    r = g.db.execute("SELECT part_no FROM catalog_items WHERE id=?", (iid,)).fetchone()
    if r is None: return jsonify(error="no such item"), 404
    f, err = _item_fields(body(), partial=True)
    if err: return _bad(err)
    f.pop("part_no", None)  # the part number is the item's identity
    if not f: return _bad("nothing to change")
    act("catalog.update", r["part_no"], "catalog.updated", f"catalog:{r['part_no']}", f, lambda c: c.execute(f"UPDATE catalog_items SET {','.join(k + '=?' for k in f)} WHERE id=?", (*f.values(), iid)))
    return jsonify(ok=True)


@bp.delete("/catalog/<int:iid>")
@require_perm("catalog:write")
def del_item(iid):
    r = g.db.execute("SELECT part_no,source FROM catalog_items WHERE id=?", (iid,)).fetchone()
    if r is None: return jsonify(error="no such item"), 404
    if r["source"] != "user": return jsonify(error="built-in demo items cannot be deleted, only the ones you added"), 403
    if g.db.execute("SELECT 1 FROM part_requests WHERE item_id=? AND status IN ('open','approved','ordered')", (iid,)).fetchone(): return jsonify(error="this item has an open request; close it first"), 409
    def _w(c):
        c.execute("DELETE FROM part_requests WHERE item_id=?", (iid,)); c.execute("DELETE FROM catalog_items WHERE id=?", (iid,))
    act("catalog.delete", r["part_no"], "catalog.deleted", f"catalog:{r['part_no']}", {}, _w)
    return jsonify(ok=True)


# ----------------------------------------------------------------------------- purchase requests
@bp.get("/requests")
@require_perm("dashboard:read")
def requests_list():
    st = request.args.get("status")
    rows = g.db.execute("""SELECT r.id,r.item_id,i.part_no,i.name,i.category,i.supplier,i.unit_price,i.lead_days,r.qty,r.needed_by_day,r.priority,r.status,r.note,r.requested_by,r.created_day,r.decided_by,r.decided_day
                           FROM part_requests r JOIN catalog_items i ON i.id=r.item_id ORDER BY CASE r.status WHEN 'open' THEN 0 WHEN 'approved' THEN 1 WHEN 'ordered' THEN 2 ELSE 3 END, r.id DESC LIMIT 200""").fetchall()
    return jsonify(day=day(g.db), requests=[dict(r) for r in rows if not st or r["status"] == st])


@bp.post("/requests")
@require_perm("requests:write")
def add_request():
    b = body(); iid, qty = int_arg(b.get("item_id")), int_arg(b.get("qty"), 1, 100000); prio = b.get("priority", "normal")
    if iid is None or g.db.execute("SELECT 1 FROM catalog_items WHERE id=?", (iid,)).fetchone() is None: return _bad("choose a part from the list")
    if qty is None: return _bad("quantity must be 1 or more")
    if prio not in PRIORITIES: return _bad("priority must be low, normal or high")
    today = day(g.db); need = b.get("needed_in_days"); needed = None
    if need not in (None, ""):
        n = int_arg(need, 0, 730)
        if n is None: return _bad("needed in days must be 0 to 730")
        needed = today + n
    me = g.user["username"]
    rid = act("request.add", f"item:{iid}x{qty}", "request.added", f"request:{iid}", {"qty": qty, "priority": prio},
              lambda c: c.execute("INSERT INTO part_requests(item_id,qty,needed_by_day,priority,note,requested_by,created_day) VALUES (?,?,?,?,?,?,?)", (iid, qty, needed, prio, _txt(b.get("note"), 300) or None, me, today)).lastrowid)
    return jsonify(id=rid), 201


@bp.patch("/requests/<int:rid>")
@require_perm("requests:write")
def patch_request(rid):
    """approve / reject / ordered need the order-decision permission; the requester (or an admin) can cancel; 'received' adds the quantity to the catalog stock."""
    action = body().get("action"); r = g.db.execute("SELECT id,item_id,qty,status,requested_by FROM part_requests WHERE id=?", (rid,)).fetchone()
    if r is None: return jsonify(error="no such request"), 404
    from ..rbac import has_perm
    me, role, today = g.user["username"], g.user["role"], day(g.db)
    flow = {"approve": ("open", "approved"), "reject": ("open", "rejected"), "ordered": ("approved", "ordered"), "received": ("ordered", "received"), "cancel": (None, "cancelled")}
    if action not in flow: return _bad("action must be approve, reject, ordered, received or cancel")
    need_from, new = flow[action]
    if action == "cancel":
        if r["status"] not in ("open", "approved"): return jsonify(error=f"a {r['status']} request cannot be cancelled"), 409
        if me != r["requested_by"] and not has_perm(role, "orders:decide"): return jsonify(error="only the requester or a manager can cancel"), 403
    else:
        if not has_perm(role, "orders:decide"): return jsonify(error="forbidden", need="orders:decide"), 403
        if r["status"] != need_from: return jsonify(error=f"only a request that is {need_from} can be marked {new}"), 409
    def _w(c):
        c.execute("UPDATE part_requests SET status=?,decided_by=?,decided_day=? WHERE id=?", (new, me, today, rid))
        if new == "received": c.execute("UPDATE catalog_items SET stock_qty=stock_qty+? WHERE id=?", (r["qty"], r["item_id"]))
    act(f"request.{action}", rid, "request.updated", f"request:{rid}", {"status": new}, _w)
    return jsonify(status=new)


# ----------------------------------------------------------------------------- dropdown options
@bp.get("/options/parts")
@require_perm("dashboard:read")
def part_options():
    rows = g.db.execute("SELECT id,part_no,family,criticality,is_rotable FROM parts ORDER BY part_no").fetchall()
    return jsonify([{**dict(r), "is_rotable": bool(r["is_rotable"])} for r in rows])


@bp.get("/options/suppliers")
@require_perm("dashboard:read")
def supplier_options():
    return jsonify([dict(r) for r in g.db.execute("SELECT id,code,region,tier FROM suppliers ORDER BY code").fetchall()])


# ----------------------------------------------------------------------------- dashboard overview
@bp.get("/dashboard/overview")
@require_perm("dashboard:read")
def overview():
    ws.ensure_fleet(ext("writer")); c = g.db; today = day(c); op = ws.get_json(c, "operator", ws.DEFAULT_OPERATOR)
    tail = {r["engine_id"]: (r["tail"], r["type_code"]) for r in c.execute("SELECT ea.engine_id,a.tail,a.type_code FROM engine_aircraft ea JOIN aircraft a ON a.id=ea.aircraft_id").fetchall()}
    decided = c.execute("""SELECT o.id,o.status,o.decided_by,p.part_no,e.id engine_id,e.serial FROM order_recs o JOIN parts p ON p.id=o.part_id JOIN engines e ON e.id=o.engine_id WHERE o.decided_day=? ORDER BY o.id DESC""", (today,)).fetchall()
    tdone = c.execute("SELECT id,title FROM tasks WHERE done=1 AND done_day=? ORDER BY id DESC", (today,)).fetchall()
    recv = c.execute("SELECT r.po_id,p.part_no FROM receipts r JOIN pos po ON po.id=r.po_id JOIN parts p ON p.id=po.part_id WHERE r.received_day=?", (today,)).fetchall()
    rreq = c.execute("SELECT r.id,i.name,r.status FROM part_requests r JOIN catalog_items i ON i.id=r.item_id WHERE r.decided_day=? AND r.status IN ('approved','ordered','received')", (today,)).fetchall()
    done = ([{"kind": "decision", "text": f"{r['status'].capitalize()} {r['part_no']} for {tail.get(r['engine_id'], (r['serial'],))[0]}"} for r in decided]
            + [{"kind": "task", "text": f"Task done: {r['title']}"} for r in tdone] + [{"kind": "delivery", "text": f"{r['part_no']} delivered"} for r in recv]
            + [{"kind": "request", "text": f"Request {r['status']}: {r['name']}"} for r in rreq])
    pend = c.execute("""SELECT o.id,o.part_id,o.engine_id,o.supplier_id,o.wait_days,o.p_aog_now,o.gap_quantile_days,p.part_no,p.family,e.serial,s.code supplier FROM order_recs o JOIN parts p ON p.id=o.part_id
                        JOIN engines e ON e.id=o.engine_id JOIN suppliers s ON s.id=o.supplier_id WHERE o.status='pending' ORDER BY o.p_aog_now DESC LIMIT 60""").fetchall()
    def why(r):
        if r["wait_days"] == 0: return "Order window is closing now: waiting longer risks a grounded aircraft."
        return f"You can wait about {r['wait_days']} more day(s); the chance of a grounding if you wait is {r['p_aog_now'] * 100:.0f}%."
    focus = [{"id": r["id"], "part_no": r["part_no"], "family": r["family"], "engine": r["serial"], "tail": tail.get(r["engine_id"], (None,))[0], "aircraft_type": tail.get(r["engine_id"], (None, None))[1],
              "supplier": r["supplier"], "wait_days": r["wait_days"], "p_aog_now": r["p_aog_now"], "why": why(r)} for r in pend[:3]]
    soon = [{"kind": "order", "text": f"Order {r['part_no']} for {tail.get(r['engine_id'], (r['serial'],))[0]} within {r['wait_days']} day(s)", "in_days": r["wait_days"]} for r in sorted(pend, key=lambda r: r["wait_days"]) if 0 < r["wait_days"] <= 7][:5]
    arrivals = c.execute("""SELECT sh.promised_day,p.part_no,s.code FROM shipments sh JOIN pos po ON po.id=sh.po_id JOIN parts p ON p.id=po.part_id JOIN suppliers s ON s.id=po.supplier_id
                            WHERE sh.status='in_transit' AND sh.promised_day BETWEEN ? AND ? ORDER BY sh.promised_day LIMIT 5""", (today, today + 7)).fetchall()
    soon += [{"kind": "arrival", "text": f"{r['part_no']} from {r['code']} is due", "in_days": max(0, r["promised_day"] - today)} for r in arrivals]
    soon += [{"kind": "request", "text": f"{r['name']} needed", "in_days": max(0, r["needed_by_day"] - today)} for r in c.execute("SELECT i.name,r.needed_by_day FROM part_requests r JOIN catalog_items i ON i.id=r.item_id WHERE r.status IN ('open','approved','ordered') AND r.needed_by_day IS NOT NULL AND r.needed_by_day<=? ORDER BY r.needed_by_day LIMIT 3", (today + 7,)).fetchall()]
    soon.sort(key=lambda x: x["in_days"])
    open_tasks = [dict(r) for r in c.execute("SELECT id,title,priority,due_day FROM tasks WHERE done=0 ORDER BY CASE priority WHEN 'high' THEN 0 WHEN 'normal' THEN 1 ELSE 2 END, COALESCE(due_day,999999), id LIMIT 8").fetchall()]
    overdue = c.execute("SELECT COUNT(*) FROM tasks WHERE done=0 AND due_day IS NOT NULL AND due_day<?", (today,)).fetchone()[0]
    low = c.execute("SELECT COUNT(*) FROM catalog_items WHERE stock_qty<min_qty").fetchone()[0]
    reqs = c.execute("SELECT COUNT(*) FROM part_requests WHERE status='open'").fetchone()[0]
    sdr = c.execute("SELECT COUNT(*) FROM sdr_reports").fetchone()[0]
    attention = [{"label": "Parts to order today", "count": sum(1 for r in pend if r["wait_days"] == 0), "href": "/app/trigger-engine", "why": "Their order window is closing."},
                 {"label": "Requests waiting for a decision", "count": reqs, "href": "/app/catalog", "why": "Team members asked for parts."},
                 {"label": "Catalog items below their minimum", "count": low, "href": "/app/catalog", "why": "Stock is under the level you set."},
                 {"label": "Overdue tasks", "count": overdue, "href": "/app/command-center", "why": "Their due day has passed."},
                 {"label": "Defect reports on file", "count": sdr, "href": "/app/quality", "why": "Look for patterns by supplier."}]
    health = [json.loads(r["payload"]) for r in c.execute("SELECT payload FROM predictions WHERE model='health' AND id IN (SELECT MAX(id) FROM predictions WHERE model='health' GROUP BY entity)").fetchall()]
    types = ws.get_json(c, "fleet_types", ws.DEFAULT_FLEET)
    return jsonify(day=today, operator=op, fleet={"aircraft": c.execute("SELECT COUNT(*) FROM aircraft WHERE status='active'").fetchone()[0], "types": types, "engines": c.execute("SELECT COUNT(*) FROM engines WHERE status='active'").fetchone()[0],
                                                  "engines_flagged": sum(1 for h in health if h.get("anomaly"))},
                   done_today=done, focus=focus, upcoming=soon[:8], tasks=open_tasks, attention=[a for a in attention if a["count"]], pending_orders=len(pend))
