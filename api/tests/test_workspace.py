"""Workspace features: airline profile and fleet, tasks, parts catalog, purchase requests, demo account, user management, dashboard overview."""
import json
from .conftest import H


def _engines(app, n):
    w = app.extensions["writer"]
    for i in range(n):
        w.submit(lambda c, i=i: c.execute("INSERT INTO engines(serial,family,start_day,cycle,fail_cycle) VALUES (?,?,?,?,?)", (f"ESN-T{i:03d}", "igniter", 0, 10, 200)))


def test_operator_profile_roles_and_validation(login):
    root, bob = login("root"), login("bob")
    r = root.get("/api/operator"); assert r.status_code == 200
    d = r.get_json(); assert d["operator"]["airline"] and len(d["aircraft_types"]) >= 8 and "simulated" in d["note"]
    assert bob.put("/api/operator", json={"airline": "Zed Air"}, headers=H).status_code == 403  # buyers cannot change the airline
    assert root.put("/api/operator", json={"airline": "A"}, headers=H).status_code == 400
    ok = root.put("/api/operator", json={"airline": "Test Air", "iata": "ta", "base": "maa"}, headers=H).get_json()
    assert ok["airline"] == "Test Air" and ok["iata"] == "TA" and ok["base"] == "MAA"
    assert root.get("/api/operator").get_json()["operator"]["airline"] == "Test Air"


def test_fleet_assigns_every_engine_to_one_of_two_seats(app, login):
    _engines(app, 5); root = login("root")
    f = root.get("/api/airline/fleet").get_json()
    seats = [(e["engine_id"], a["id"], e["position"]) for a in f["aircraft"] for e in a["engines"]]
    assert len({s[0] for s in seats}) == 5  # all five engines fitted, none twice
    assert all(len(a["engines"]) <= 2 for a in f["aircraft"]) and len({a["tail"] for a in f["aircraft"]}) == len(f["aircraft"])
    assert root.get("/api/airline/fleet").get_json()["aircraft"] == f["aircraft"]  # idempotent
    assert root.put("/api/airline/fleet-types", json={"fleet_types": {"Not-A-Plane": 3}}, headers=H).status_code == 400
    assert root.put("/api/airline/fleet-types", json={"fleet_types": {}}, headers=H).status_code == 400
    ok = root.put("/api/airline/fleet-types", json={"fleet_types": {"B737-800": 2}}, headers=H); assert ok.status_code == 200
    kinds = {a["type_code"] for a in root.get("/api/airline/fleet").get_json()["aircraft"] if a["engines"]}
    assert kinds  # engines stay fitted to aircraft that exist


def test_removed_engines_free_their_aircraft_seats(app, login):
    _engines(app, 4); root = login("root"); first = root.get("/api/airline/fleet").get_json()
    assert sum(len(a["engines"]) for a in first["aircraft"]) == 4
    app.extensions["writer"].submit(lambda c: c.execute("UPDATE engines SET status='removed' WHERE serial IN ('ESN-T000','ESN-T001')"))
    again = root.get("/api/airline/fleet").get_json(); serials = {e["serial"] for a in again["aircraft"] for e in a["engines"]}
    assert serials == {"ESN-T002", "ESN-T003"}  # only active engines hold seats
    assert len(again["aircraft"]) == len(first["aircraft"])  # no extra aircraft are invented


def test_tasks_lifecycle_and_roles(login):
    bob, aud = login("bob"), login("aud")
    assert aud.post("/api/tasks", json={"title": "Check stock"}, headers=H).status_code == 403
    assert bob.post("/api/tasks", json={"title": "x"}, headers=H).status_code == 400
    assert bob.post("/api/tasks", json={"title": "Check stock", "priority": "urgent"}, headers=H).status_code == 400
    tid = bob.post("/api/tasks", json={"title": "Call supplier", "priority": "high", "due_in_days": 2}, headers=H).get_json()["id"]
    t = [x for x in aud.get("/api/tasks").get_json()["tasks"] if x["id"] == tid][0]; assert t["due_day"] == 2 and not t["done"]
    assert bob.patch(f"/api/tasks/{tid}", json={"done": True}, headers=H).status_code == 200
    ov = aud.get("/api/dashboard/overview").get_json(); assert any("Call supplier" in d["text"] for d in ov["done_today"]) and ov["tasks"] == []
    assert bob.delete(f"/api/tasks/{tid}", headers=H).status_code == 200 and bob.patch(f"/api/tasks/{tid}", json={"done": False}, headers=H).status_code == 404


def test_catalog_seed_categories_and_user_items(login):
    root, bob, aud = login("root"), login("bob"), login("aud")
    d = root.get("/api/catalog").get_json(); assert len(d["items"]) >= 35 and len(d["categories"]) == 12 and all(c["items"] > 0 for c in d["categories"])
    tyres = root.get("/api/catalog?category=Tyres%20%26%20wheels").get_json()["items"]; assert tyres and all(i["category"] == "Tyres & wheels" for i in tyres)
    assert any("tyre" in i["name"].lower() for i in root.get("/api/catalog?q=tyre").get_json()["items"])
    item = {"category": "Cabin & safety", "name": "Test vest", "part_no": "ZZ-1", "supplier": "Local Co", "unit_price": 12.5, "lead_days": 3, "stock_qty": 1, "min_qty": 5}
    assert aud.post("/api/catalog", json=item, headers=H).status_code == 403
    iid = bob.post("/api/catalog", json=item, headers=H).get_json()["id"]
    assert bob.post("/api/catalog", json=item, headers=H).status_code == 409  # part number already used
    assert bob.post("/api/catalog", json={**item, "part_no": "ZZ-2", "category": "Nope"}, headers=H).status_code == 400
    assert bob.post("/api/catalog", json={**item, "part_no": "ZZ-3", "unit_price": "abc"}, headers=H).status_code == 400
    assert [i for i in root.get("/api/catalog?q=ZZ-1").get_json()["items"]][0]["low_stock"] is True
    assert bob.patch(f"/api/catalog/{iid}", json={"stock_qty": 9}, headers=H).status_code == 200
    demo = root.get("/api/catalog").get_json()["items"][0]["id"]
    assert bob.delete(f"/api/catalog/{demo}", headers=H).status_code == 403  # built-in items stay
    assert bob.delete(f"/api/catalog/{iid}", headers=H).status_code == 200


def test_purchase_request_flow(login):
    bob, quin, aud, root = login("bob"), login("quin"), login("aud"), login("root")
    item = root.get("/api/catalog").get_json()["items"][0]; before = item["stock_qty"]
    assert aud.post("/api/requests", json={"item_id": item["id"], "qty": 2}, headers=H).status_code == 403
    assert quin.post("/api/requests", json={"item_id": item["id"], "qty": 0}, headers=H).status_code == 400
    assert quin.post("/api/requests", json={"item_id": 99999, "qty": 1}, headers=H).status_code == 400
    rid = quin.post("/api/requests", json={"item_id": item["id"], "qty": 3, "priority": "high", "needed_in_days": 5}, headers=H).get_json()["id"]
    assert quin.patch(f"/api/requests/{rid}", json={"action": "approve"}, headers=H).status_code == 403  # quality lead cannot decide
    assert bob.patch(f"/api/requests/{rid}", json={"action": "received"}, headers=H).status_code == 409  # must be ordered first
    for a in ("approve", "ordered", "received"): assert bob.patch(f"/api/requests/{rid}", json={"action": a}, headers=H).status_code == 200
    assert [i for i in root.get("/api/catalog").get_json()["items"] if i["id"] == item["id"]][0]["stock_qty"] == before + 3
    r2 = quin.post("/api/requests", json={"item_id": item["id"], "qty": 1}, headers=H).get_json()["id"]
    assert bob.patch(f"/api/requests/{r2}", json={"action": "cancel"}, headers=H).status_code == 200  # a manager may cancel
    assert quin.patch(f"/api/requests/{r2}", json={"action": "cancel"}, headers=H).status_code == 409  # already cancelled
    assert {x["id"] for x in aud.get("/api/requests").get_json()["requests"]} >= {rid, r2}


def test_demo_account_hint_rules(app, login):
    c = app.test_client(); assert c.get("/api/auth/demo-info").get_json() == {"enabled": False}
    app.extensions["writer"].submit(lambda x: x.execute("INSERT INTO runtime_state(key,value) VALUES ('demo_hint',?)", (json.dumps({"username": "bob", "password": "correct-horse-battery"}),)))
    d = c.get("/api/auth/demo-info").get_json(); assert d["enabled"] and d["username"] == "bob"
    root = login("root"); uid = [u for u in root.get("/api/users").get_json() if u["username"] == "bob"][0]["id"]
    assert root.patch(f"/api/users/{uid}", json={"password": "a-new-long-password"}, headers=H).status_code == 200
    assert c.get("/api/auth/demo-info").get_json() == {"enabled": False}  # a changed password is never shown
    app.config["ENV"] = "production"
    app.extensions["writer"].submit(lambda x: x.execute("INSERT INTO runtime_state(key,value) VALUES ('demo_hint',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps({"username": "bob", "password": "x"}),)))
    assert c.get("/api/auth/demo-info").get_json() == {"enabled": False}  # production never shows it


def test_user_management_in_app(login):
    root, bob = login("root"), login("bob")
    users = {u["username"]: u["id"] for u in root.get("/api/users").get_json()}
    assert bob.patch(f"/api/users/{users['aud']}", json={"active": False}, headers=H).status_code == 403
    assert root.patch(f"/api/users/{users['root']}", json={"active": False}, headers=H).status_code == 400  # no self lock-out
    assert root.patch(f"/api/users/{users['root']}", json={"role": "buyer"}, headers=H).status_code == 400
    assert root.patch(f"/api/users/{users['aud']}", json={"role": "wizard"}, headers=H).status_code == 400
    assert root.patch(f"/api/users/{users['aud']}", json={"password": "short"}, headers=H).status_code == 400
    assert root.patch(f"/api/users/{users['aud']}", json={"active": False}, headers=H).status_code == 200
    assert root.patch("/api/users/9999", json={"active": False}, headers=H).status_code == 404
    c = root.application.test_client(); assert c.post("/api/auth/login", json={"username": "aud", "password": "correct-horse-battery"}, headers=H).status_code == 401


def test_dashboard_overview_and_dropdown_options(login):
    root = login("root"); ov = root.get("/api/dashboard/overview").get_json()
    assert set(ov) >= {"operator", "fleet", "done_today", "focus", "upcoming", "tasks", "attention"} and ov["operator"]["airline"]
    assert root.get("/api/options/parts").status_code == 200 and root.get("/api/options/suppliers").status_code == 200
