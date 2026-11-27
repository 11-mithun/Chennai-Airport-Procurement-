"""Phase 4: domain API per route + RBAC matrix + hidden-truth non-leak + live rescoring. Shares one trained world per module."""
import json
import pytest
from app import create_app, limiter
from app.auth import hash_password
from app.db import connect
from app.ml import reliability as rel
from app.ml.train import train_all
from .conftest import H, PW

ROLES = {"root": "admin", "mgr": "procurement_manager", "bob": "buyer", "pat": "planner", "quin": "quality_lead", "aud": "auditor"}
FORBIDDEN = ("fail_cycle", "gen_sigma", "gen_delay", "gen_actual", "gen_cause", "gen_label", "gen_defect", "gen_mode", "observed")


@pytest.fixture(scope="module")
def world(tmp_path_factory):
    d = tmp_path_factory.mktemp("dom")
    app = create_app({"TESTING": True, "DB_PATH": str(d / "d.sqlite"), "RATELIMIT_ENABLED": False, "SIM_RUN_THREAD": False, "RESCORE_THREAD": False,
                      "PUBLIC_DIR": str(d / "pub"), "MODELS_DIR": str(d / "models")})
    limiter.enabled = False
    w = app.extensions["writer"]; pw = hash_password(PW)
    for n, r in ROLES.items():
        w.submit(lambda c, n=n, r=r: c.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,?)", (n, pw, r)))
    w.submit(lambda c: c.execute("UPDATE runtime_state SET value='1' WHERE key='generator_started'"))
    app.extensions["sim"].start(1, run_thread=False)
    train_all(app, quick=True, models_dir=str(d / "models"))
    summ = app.extensions["rescorer"].run()
    yield app, summ
    w.close()


@pytest.fixture()
def cl(world):
    app, _ = world
    def _c(name):
        c = app.test_client(); assert c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H).status_code == 200
        return c
    return _c


def test_rescoring_writes_queue_and_event(world, cl):
    app, summ = world
    assert summ["recs"] > 0 and 0 <= summ["risk_index"] <= 100
    q = cl("bob").get("/api/orders").json
    assert len(q) == summ["recs"] and [r["p_aog_now"] for r in q] == sorted([r["p_aog_now"] for r in q], reverse=True)
    conn = connect(app.config["DB_PATH"])
    assert conn.execute("SELECT COUNT(*) FROM events WHERE type='model.rescored' AND source='model'").fetchone()[0] >= 1
    assert cl("aud").get("/api/dashboard").json["risk_index"] is not None


def test_no_hidden_truth_in_any_get(world, cl):
    c = cl("root")
    paths = ["/api/dashboard", "/api/fleet", "/api/fleet/1", "/api/orders", "/api/orders/costpref", "/api/pos", "/api/suppliers", "/api/suppliers/1", "/api/parts",
             "/api/parts/1/passport", "/api/lead", "/api/network", "/api/network/hidden", "/api/quality/reports", "/api/inventory", "/api/models",
             "/api/network/spof", "/api/suppliers/1/similar", "/api/fleet/fault-modes", "/api/briefing", "/api/lead/drift", "/api/lead/seasonality", "/api/fx/exposure", "/api/inventory/rotable-transfer", "/api/orders/rl-policy", "/api/quality/index", "/api/inventory/rotables", "/api/inventory/demand", "/api/inventory/interchange/1",
             "/api/events/history", "/api/replay?upto=50", "/api/audit", "/api/search?q=PN", "/api/search?q=SUP"]
    for p in paths:
        r = c.get(p); assert r.status_code == 200, p
        raw = json.dumps(r.json)
        for f in FORBIDDEN:
            assert f'"{f}' not in raw, f"{p} leaks {f}"


GET_PERMS = [("/api/dashboard", "aud", None), ("/api/audit", "aud", "bob"), ("/api/audit", "mgr", "quin"), ("/api/replay?upto=1", "quin", None)]


@pytest.mark.parametrize("path,ok,bad", GET_PERMS)
def test_get_rbac(cl, path, ok, bad):
    assert cl(ok).get(path).status_code == 200
    if bad:
        assert cl(bad).get(path).status_code == 403


def test_unauthenticated_everything(world):
    c = world[0].test_client()
    for p in ("/api/dashboard", "/api/fleet", "/api/orders", "/api/suppliers", "/api/parts", "/api/models", "/api/audit", "/api/replay?upto=1", "/api/search?q=ab"):
        assert c.get(p).status_code == 401, p
    for p in ("/api/orders/1/decide", "/api/orders/costpref", "/api/receipts", "/api/inventory/move", "/api/models/train", "/api/quality/classify", "/api/network/links/label"):
        assert c.post(p, json={}, headers=H).status_code == 401, p


POST_PERMS = [  # (path, body, allowed users, denied users)
    ("/api/orders/costpref", {"c_aog": 60000, "c_hold": 120}, ["bob", "mgr"], ["pat", "quin", "aud"]),
    ("/api/fleet/1/tag", {"tag": "borescope"}, ["pat"], ["bob", "mgr", "quin", "aud"]),
    ("/api/inventory/move", {"part_id": 1, "qty": 1, "kind": "receive"}, ["mgr", "pat"], ["bob", "quin", "aud"]),
    ("/api/inventory/interchange/label", {"part_a": 1, "part_b": 2, "label": "confirmed"}, ["mgr", "pat"], ["bob", "quin", "aud"]),
    ("/api/network/links/label", {"parent_id": 1, "child_id": 2, "label": "rejected"}, ["bob", "mgr"], ["pat", "quin", "aud"]),
    ("/api/models/rul/1/stage", {"stage": "production"}, ["mgr"], ["bob", "pat", "quin", "aud"]),
]


@pytest.mark.parametrize("path,b,ok,bad", POST_PERMS)
def test_post_rbac(cl, path, b, ok, bad):
    for u in bad:
        assert cl(u).post(path, json=b, headers=H).status_code == 403, (path, u)
    for u in ok:
        assert cl(u).post(path, json=b, headers=H).status_code in (200, 201), (path, u)


def test_csrf_header_required(cl):
    assert cl("bob").post("/api/orders/costpref", json={"c_aog": 1000, "c_hold": 10}).status_code == 400


def test_decide_approve_creates_user_po_and_audits(world, cl):
    app, _ = world; c = cl("bob")
    rec = next(r for r in c.get("/api/orders").json if r["status"] == "pending")
    assert cl("pat").post(f"/api/orders/{rec['id']}/decide", json={"action": "approve"}, headers=H).status_code == 403
    assert c.post(f"/api/orders/{rec['id']}/decide", json={"action": "nope"}, headers=H).status_code == 400
    r = c.post(f"/api/orders/{rec['id']}/decide", json={"action": "approve", "qty": 2}, headers=H); assert r.status_code == 200 and len(r.json["po_ids"]) == 1
    assert c.post(f"/api/orders/{rec['id']}/decide", json={"action": "approve"}, headers=H).status_code == 409
    conn = connect(app.config["DB_PATH"])
    po = conn.execute("SELECT origin,qty,status FROM pos WHERE id=?", (r.json["po_ids"][0],)).fetchone()
    assert (po["origin"], po["qty"], po["status"]) == ("user", 2, "open")
    assert conn.execute("SELECT COUNT(*) FROM shipments WHERE po_id=?", (r.json["po_ids"][0],)).fetchone()[0] == 1
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='order.decide' AND actor='bob'").fetchone()[0] >= 1
    # decided recs are never overwritten by rescoring
    app.extensions["rescorer"].run()
    assert [x for x in c.get("/api/orders").json if x["id"] == rec["id"]][0]["status"] == "approved"


def test_defer_reject_split(world, cl):
    c = cl("mgr"); pend = [r for r in c.get("/api/orders").json if r["status"] == "pending"]
    a, b_, s = pend[0], pend[1], pend[2]
    assert c.post(f"/api/orders/{a['id']}/decide", json={"action": "defer"}, headers=H).json["status"] == "deferred"
    assert c.post(f"/api/orders/{b_['id']}/decide", json={"action": "reject"}, headers=H).json["status"] == "rejected"
    assert c.post(f"/api/orders/{s['id']}/decide", json={"action": "split", "qty": 1}, headers=H).status_code == 400
    r = c.post(f"/api/orders/{s['id']}/decide", json={"action": "split", "qty": 4}, headers=H)
    assert r.status_code == 200 and len(r.json["po_ids"]) == 2
    conn = connect(world[0].config["DB_PATH"])
    qs = sorted(x[0] for x in conn.execute("SELECT qty FROM pos WHERE id IN (?,?)", tuple(r.json["po_ids"])).fetchall())
    assert qs == [2, 2]


def test_cost_preference_moves_the_trigger(world, cl):
    app, _ = world; c = cl("mgr"); rs = app.extensions["rescorer"]
    c.post("/api/orders/costpref", json={"c_aog": 5000, "c_hold": 500}, headers=H); rs.run()
    lo_tau = c.get("/api/orders/costpref").json["tau"]; lo = [r["wait_days"] for r in c.get("/api/orders?status=pending").json]
    c.post("/api/orders/costpref", json={"c_aog": 500000, "c_hold": 50}, headers=H); rs.run()
    hi_tau = c.get("/api/orders/costpref").json["tau"]; hi = [r["wait_days"] for r in c.get("/api/orders?status=pending").json]
    assert hi_tau < lo_tau and sum(hi) / len(hi) <= sum(lo) / len(lo)  # costlier AOG -> order earlier (waits shrink)
    assert c.post("/api/orders/costpref", json={"c_aog": -1, "c_hold": 5}, headers=H).status_code == 400


def test_receipt_logging(world, cl):
    c = cl("bob"); ship = c.get("/api/lead").json["in_transit"]; assert ship
    po = ship[0]["po_id"]
    assert c.post("/api/receipts", json={"po_id": po, "delay_cause": "bogus"}, headers=H).status_code == 400
    assert c.post("/api/receipts", json={"po_id": po, "delay_cause": "customs"}, headers=H).status_code == 201
    assert c.post("/api/receipts", json={"po_id": po, "delay_cause": "none"}, headers=H).status_code == 404
    assert cl("quin").post("/api/receipts", json={"po_id": po}, headers=H).status_code == 403


def test_inventory_rules(cl):
    c = cl("pat"); parts = c.get("/api/parts").json; p = parts[0]
    big = p["on_hand"] + 1000
    assert c.post("/api/inventory/move", json={"part_id": p["id"], "qty": big, "kind": "issue"}, headers=H).status_code == 409
    before = c.get(f"/api/parts/{p['id']}/passport").json["on_hand"]
    assert c.post("/api/inventory/move", json={"part_id": p["id"], "qty": 3, "kind": "receive"}, headers=H).json["on_hand"] == before + 3
    assert c.post("/api/inventory/move", json={"part_id": p["id"], "qty": 2, "kind": "issue"}, headers=H).json["on_hand"] == before + 1
    assert c.post("/api/inventory/move", json={"part_id": 99999, "qty": 1, "kind": "issue"}, headers=H).status_code == 404


def test_shortlist_and_tag_and_404s(cl):
    c = cl("bob"); s = c.get("/api/suppliers/1").json; pid = s["parts"][0]["id"]
    assert c.post("/api/suppliers/1/shortlist", json={"part_id": pid, "on": True}, headers=H).status_code == 200
    assert c.get("/api/suppliers/1").json["parts"][0]["shortlisted"] == 1
    assert c.post("/api/suppliers/1/shortlist", json={"part_id": 99999}, headers=H).status_code == 404
    assert cl("pat").post("/api/fleet/1/tag", json={"tag": "weird"}, headers=H).status_code == 400
    assert cl("pat").post("/api/fleet/9999/tag", json={"tag": "hold"}, headers=H).status_code == 404
    assert c.get("/api/suppliers/9999").status_code == 404 and c.get("/api/parts/9999/passport").status_code == 404


def test_network_labels_feed_back(cl):
    c = cl("bob"); hid = c.get("/api/network/hidden").json; assert hid
    top = hid[0]
    r = c.post("/api/network/links/label", json={"parent_id": top["parent_id"], "child_id": top["child_id"], "label": "confirmed"}, headers=H); assert r.status_code == 201
    assert all((h["parent_id"], h["child_id"]) != (top["parent_id"], top["child_id"]) for h in c.get("/api/network/hidden").json)
    net = c.get("/api/network").json
    assert any(e["kind"] == "confirmed" and e["parent_id"] == top["parent_id"] for e in net["edges"])
    assert c.post("/api/network/links/label", json={"parent_id": 1, "child_id": 1, "label": "confirmed"}, headers=H).status_code == 400


def test_quality_paste_classifies(cl):
    c = cl("quin"); s = c.get("/api/suppliers/1").json; pid = s["parts"][0]["id"]
    r = c.post("/api/quality/classify", json={"text": "Bearing assembly found with spalling on inner race during borescope; metal particles in oil filter.", "supplier_id": 1, "part_id": pid}, headers=H)
    assert r.status_code == 201 and r.json["predicted"] and 0 < r.json["confidence"] <= 1
    assert c.post("/api/quality/classify", json={"text": "short", "supplier_id": 1, "part_id": pid}, headers=H).status_code == 400
    assert cl("bob").post("/api/quality/classify", json={"text": "x" * 30, "supplier_id": 1, "part_id": pid}, headers=H).status_code == 403
    assert any(x["source"] == "user" for x in c.get("/api/quality/reports").json)


def test_model_ops(world, cl, monkeypatch):
    monkeypatch.setattr("app.ml.train.train_all", lambda *a, **k: {})
    app, _ = world; c = cl("mgr"); regs = c.get("/api/models").json; assert {m["name"] for m in regs} >= {"rul", "leadtime_mdn", "trigger_gap"}
    assert c.post("/api/models/rul/99/stage", json={"stage": "production"}, headers=H).status_code == 404
    assert c.post("/api/models/rul/1/stage", json={"stage": "bad"}, headers=H).status_code == 400
    assert cl("pat").post("/api/models/train", json={"quick": True}, headers=H).status_code == 202
    assert cl("bob").post("/api/models/train", json={"quick": True}, headers=H).status_code == 403


def test_replay_and_history(world, cl):
    c = cl("aud"); mx = c.get("/api/replay?upto=0").json["max_event_id"]; assert mx > 0
    full = c.get(f"/api/replay?upto={mx}").json; early = c.get("/api/replay?upto=3").json
    assert full["rescores"] >= 1 and early["rescores"] == 0 and full["event_id"] == mx
    assert c.get("/api/replay").status_code == 400
    h = c.get("/api/events/history?after=0&limit=5").json; assert len(h) == 5 and h[0]["id"] < h[-1]["id"]


def test_search_and_input_hardening(cl):
    c = cl("bob")
    assert c.get("/api/search?q=a").json == []
    assert c.get("/api/search?q=%25%27%3B--").status_code == 200
    assert any(r["kind"] == "part" for r in c.get("/api/search?q=PN-00").json)


def test_reliability_is_validated_not_assumed(world):
    conn = connect(world[0].config["DB_PATH"]); v = rel.validate(conn)
    assert v["n_test"] > 50 and 0 < v["brier_posterior"] < 1 and 0 < v["brier_base_rate"] < 1
    post, meta = rel.posterior(conn)
    assert all(0 < p["lo"] <= p["mean"] <= p["hi"] < 1 for p in post.values())
    print("RELIABILITY_VALIDATION", v)


# ---------------------------------------------------------------- Phase 5 models
def test_phase5_models_registered_with_honest_metrics(world, cl):
    ms = {m["name"]: m for m in cl("aud").get("/api/models").json if m["stage"] == "production" or m["name"] == "rul_cv"}
    assert "health_suite" in ms and "rul_cv" in ms
    h = ms["health_suite"]["metrics"]
    assert h["regimes_k"] >= 1 and 0 <= h["ae_alpha"] < 1 and h["surv_val_nll"] > 0
    cv = ms["rul_cv"]["metrics"]; assert cv["selected"] in cv["by_arch"] and all(v["cv_rmse"] == v["cv_rmse"] for v in cv["by_arch"].values())
    assert ms["rul"]["metrics"]["selected_by"] == "engine-grouped CV RMSE" and ms["rul"]["metrics"]["arch"] == cv["selected"]
    t = ms["trigger_gap"]["metrics"]
    for k in ("cal_0.9", "conf_cal_0.9", "conf_n_cal", "conf_n_test"):
        assert k in t, k
    print("PHASE5_METRICS", json.dumps({"health": {k: v for k, v in h.items() if k != "regimes_bic"}, "cv": cv, "trigger": t}, default=float))


def test_fleet_exposes_health_outputs(world, cl):
    fl = cl("pat").get("/api/fleet").json
    got = [e["health"] for e in fl if e["health"]]
    assert got, "rescoring must write health predictions"
    for hp in got:
        assert 0 < hp["health_pct"] <= 100 and hp["anomaly_score"] >= 0 and isinstance(hp["anomaly"], bool)
        S = hp["survival"]["S"]; assert S[0] == 1.0 and all(a >= b - 1e-9 for a, b in zip(S, S[1:])) and 0 <= S[-1] <= 1
    d = cl("pat").get(f"/api/fleet/{[e for e in fl if e['health']][0]['id']}").json
    assert d["health"] is not None and len(d["health_history"]) >= 1 and "survival" not in d["health_history"][0]


def test_reliability_gate_and_supplier_choice(world, cl):
    v = rel.validate(connect(world[0].config["DB_PATH"]))
    assert isinstance(v["informative"], bool) and v["method"] in rel.METHODS
    assert set(v["test_brier"]) == set(rel.METHODS)
    sup = cl("aud").get("/api/suppliers").json
    assert all("informative" in s["reliability"] for s in sup)
    if not v["informative"]:  # without validated skill every supplier must show the same flag: UI may not claim differences
        assert not any(s["reliability"]["informative"] for s in sup)
    q = cl("bob").get("/api/orders").json
    assert len({r["supplier_id"] for r in q}) >= 1


def test_health_primitives():
    import numpy as np
    from app.ml import health as hm
    rng = np.random.default_rng(0)
    ops = np.vstack([rng.normal(c, 0.05, (120, 3)) for c in (0.0, 1.0, 2.0)])
    assert hm.fit_regimes(ops, 0)["k"] == 3                                   # BIC recovers three operating regimes
    y = rng.normal(0, 1, 4000); Q = np.zeros((4000, 3)) + np.array([-0.2, 0.0, 0.2])  # deliberately miscalibrated quantiles
    d = hm.conformal_offsets(Q, y, [0.1, 0.5, 0.9]); yt = rng.normal(0, 1, 4000)
    assert abs((yt < Q[:, 2] + d[2]).mean() - 0.9) < 0.03 and abs((yt < Q[:, 0] + d[0]).mean() - 0.1) < 0.03
    ref = np.sort(rng.gamma(2, 1, 500)); assert hm.health_pct(ref, 0.0) > hm.health_pct(ref, 50.0) and hm.health_pct(ref, 50.0) < 1
    T = np.array([3.0, 200.0]); E = np.array([1.0, 0.0]); s, e = hm._masks(T, E)
    assert s[0].sum() == 0 and e[0, 0] == 1 and s[1].sum() == hm.NB and e[1].sum() == 0


# ---------------------------------------------------------------- Phase 6, Zone 3
def test_spof_endpoint(world, cl):
    r = cl("aud").get("/api/network/spof").json; sup = r["suppliers"]
    assert sup and 0 <= r["meta"]["transmission"] <= 1
    for x in sup:
        assert 0 <= x["own_risk"] <= x["propagated_risk"] + 1e-9 <= 1 + 1e-9 and x["stranded"] >= 0 and (x["cut_vertex"] or x["stranded"] == 0)


def test_quality_index_and_gate(world, cl):
    r = cl("quin").get("/api/quality/index").json; m = r["meta"]
    assert isinstance(m["informative"], bool) and m["dev_global"] >= 0
    print("QUALITY_INDEX_VALIDATION", {k: v for k, v in m.items()})
    for x in r["suppliers"]: assert x["lo"] <= x["rate"] <= x["hi"] and x["receipts"] >= 0


def test_ad_match_and_interchange(world, cl):
    parts = cl("aud").get("/api/parts").json; p = next(x for x in parts if x["id"] == 3)
    ok = cl("quin").post("/api/quality/ad-match", json={"text": f"Airworthiness notice: inspect {p['family']} assemblies part number {p['part_no']} for corrosion.", "k": 5}, headers=H)
    assert ok.status_code == 200 and len(ok.json["matches"]) == 5 and ok.json["matches"][0]["score"] >= ok.json["matches"][-1]["score"]
    print("AD_MATCH_TOP5_HAS_PART", p["id"] in [m["part_id"] for m in ok.json["matches"]])
    am = next(m for m in cl("aud").get("/api/models").json if m["name"] == "ad_encoder" and m["stage"] == "production"); print("AD_ENCODER_METRICS", am["metrics"])
    assert am["metrics"]["recall_at_5"] > am["metrics"]["random_recall_at_5"]
    assert cl("quin").post("/api/quality/ad-match", json={"text": "x"}, headers=H).status_code == 400
    ic = cl("aud").get("/api/inventory/interchange/3").json; fams = {x["id"]: x["family"] for x in parts}
    assert all(fams[c["part_id"]] == p["family"] for c in ic["candidates"])
    if ic["candidates"]:
        t = ic["candidates"][0]["part_id"]
        assert cl("pat").post("/api/inventory/interchange/label", json={"part_a": 3, "part_b": t, "label": "rejected"}, headers=H).status_code == 201
        assert t not in [c["part_id"] for c in cl("aud").get("/api/inventory/interchange/3").json["candidates"]]


def test_rotables_and_demand(world, cl):
    r = cl("aud").get("/api/inventory/rotables").json
    for x in r["parts"]:
        assert x["recommended_pool"] >= 0 and x["shortfall"] == max(x["recommended_pool"] - x["on_hand"], 0) and all(s["median"] > 0 for s in x["shops"].values())
    d = cl("aud").get("/api/inventory/demand").json
    assert d["parts"] and all(0 <= x["p10"] <= x["p90"] and x["forecast_4w"] >= 0 for x in d["parts"])
    print("DEMAND_META", d["meta"], "ROTABLE_PARTS", len(r["parts"]))


def test_phase6_zone3_primitives():
    import numpy as np
    from app.ml import phase6 as p6
    ids = [1, 2, 3, 4, 5]; A = p6._adj(ids, [(1, 2), (2, 3), (3, 4), (3, 5)])
    bc = p6.betweenness(A); assert max(bc, key=bc.get) in (2, 3) and p6.cut_vertices(A) == {2, 3} and p6.stranded(A, 3) == 2
    r0 = p6.propagate(ids, [(1, 2)], {i: 0.1 for i in ids}, 0.0); r1 = p6.propagate(ids, [(1, 2)], {i: 0.1 for i in ids}, 0.8)
    assert abs(r0[2] - 0.1) < 1e-9 and r1[2] > 0.1 and abs(r1[1] - 0.1) < 1e-9
    rng = np.random.default_rng(0); t = np.exp(rng.normal(3.0, 0.4, 400)); mu, sd = p6.fit_lognormal_censored(t[t < 30], [30] * int((t >= 30).sum()))
    assert abs(mu - 3.0) < 0.15 and abs(sd - 0.4) < 0.1
    assert p6.pool_size(0.1, 20, 0.95) >= p6.pool_size(0.1, 20, 0.6) and abs(np.linalg.norm(p6.hash_vec("P/N 123-AB")) - 1) < 1e-5
    q = p6.quality_index({1: (0, 100), 2: (0, 100), 3: (0, 100), 4: (0, 100), 5: (0, 100), 6: (0, 100)}, {1: (0, 50), 2: (1, 50)}); assert q["global_rate"] == 0


# ---------------------------------------------------------------- Phase 6, pages 10-15
def _po(world):
    c = connect(world[0].config["DB_PATH"]); r = c.execute("SELECT p.id,pt.part_no,pt.id pid,s.code,s.id sid,rc.received_day d FROM pos p JOIN parts pt ON pt.id=p.part_id JOIN suppliers s ON s.id=p.supplier_id JOIN receipts rc ON rc.po_id=p.id LIMIT 1").fetchone(); c.close(); return dict(r)


def test_price_pages(world, cl):
    cm = cl("aud").get("/api/price/commodities").json; assert cm["commodities"]
    for x in cm["commodities"]:
        f = x["forecast_14d"]
        if f: assert 0 < f["p10"] <= f["p50"] <= f["p90"]
    print("COMMODITY_META", {k: v for k, v in cm["meta"].items() if isinstance(v, (int, float, bool))})
    po = _po(world); r = cl("aud").post("/api/price/should-cost", json={"part_id": po["pid"], "qty": 2, "unit_price": 1e9}, headers=H)
    assert r.status_code == 200 and r.json["should_cost"]["p10"] <= r.json["should_cost"]["p50"] <= r.json["should_cost"]["p90"] and r.json["offer"]["overpaying"] is True
    print("SHOULDCOST", r.json["model"])
    assert cl("aud").post("/api/price/should-cost", json={"part_id": 99999}, headers=H).status_code == 404
    ov = cl("aud").get("/api/price/overpay").json; assert ov["meta"]["n_checked"] > 0 and all(o["flag"] for o in ov["pos"])


def test_rfq_pages(world, cl):
    po = _po(world); r = cl("bob").post("/api/rfq/parse", json={"text": f"Please quote 12 units of {po['part_no']} in new condition, delivery 15 Nov 2026, terms CIF."}, headers=H)
    assert r.status_code == 200; types = {e["type"] for e in r.json["entities"]}; print("RFQ_ENTITIES", r.json["entities"], r.json["meta"])
    assert "PN" in types and "QTY" in types
    w = cl("bob").post("/api/rfq/win", json={"part_id": po["pid"], "offer_price": 1000, "n_bidders": 4, "lead_ratio": 1.0}, headers=H).json
    assert 0 <= w["win_probability"] <= 1 and w["award_price"]["p10"] <= w["award_price"]["p90"]
    sups = [s["id"] for s in cl("aud").get("/api/suppliers").json[:3]]
    rk = cl("bob").post("/api/rfq/rank", json={"part_id": po["pid"], "quotes": [{"supplier_id": s, "price": 1000 + 50 * i, "lead_days": 20 + 5 * i} for i, s in enumerate(sups)]}, headers=H)
    assert rk.status_code == 200 and sorted(x["rank"] for x in rk.json["ranking"]) == [1, 2, 3]; print("RANK_META", rk.json["meta"])
    assert cl("bob").post("/api/rfq/rank", json={"part_id": po["pid"], "quotes": [{"supplier_id": 1, "price": 1, "lead_days": 1}]}, headers=H).status_code == 400
    assert cl("aud").post("/api/rfq/parse", json={"text": "quote 5 of PN-0001 please"}, headers=H).status_code == 403


def test_logistics_pages(world, cl):
    p = cl("aud").get("/api/logistics/ports").json; assert len(p["ports"]) == 3 and all(x["now"] > 0 for x in p["ports"]); print("PORT_META", {k: v for k, v in p["meta"].items() if isinstance(v, (int, float, bool))})
    c = cl("aud").get("/api/logistics/customs").json; print("CUSTOMS", c)
    po = _po(world); m = cl("bob").post("/api/logistics/mode", json={"supplier_id": po["sid"], "part_id": po["pid"], "need_in_days": 25}, headers=H)
    if m.status_code == 200: assert m.json["recommended"] in ("air", "sea", "road") and len(m.json["modes"]) == 3
    else: assert m.status_code == 404  # supplier does not offer the part: validated, not a crash


def test_compliance_pages(world, cl):
    import io
    from datetime import date, timedelta
    from app.ml import phase6c as pc
    po = _po(world); lines = pc.cert_lines(po["part_no"].upper(), "123456", po["code"].upper(), pc.EPOCH0 + timedelta(days=po["d"] - 10)); img = pc.render_certificate(lines, None); buf = io.BytesIO(); img.save(buf, "PNG")
    send = lambda who, data, name="c.png": cl(who).post("/api/compliance/check", data={"po_id": str(po["id"]), "file": (io.BytesIO(data), name)}, content_type="multipart/form-data", headers=H)
    r = send("quin", buf.getvalue()); assert r.status_code == 201 and r.json["verdict"] in ("ok", "review", "suspect"); print("CERT_CHECK", r.json["lines"], r.json["fields"], r.json["suspect_score"], r.json["verdict"])
    assert r.json["fields"].get("pn") == po["part_no"].upper() and r.json["verdict"] != "suspect"
    bad = pc.cert_lines(po["part_no"].upper(), "123456", "SUP-9999", pc.EPOCH0 + timedelta(days=po["d"] + 200)); b2 = io.BytesIO(); pc.render_certificate(bad, None).save(b2, "PNG"); r2 = send("quin", b2.getvalue())
    assert r2.status_code == 201 and r2.json["suspect_score"] > r.json["suspect_score"] and r2.json["verdict"] in ("review", "suspect")
    assert send("quin", b"not an image at all").status_code == 415 and send("quin", b"\x89PNG\r\n\x1a\n" + b"0" * 2_100_000).status_code == 413 and send("quin", b"\x89PNG\r\n\x1a\nbroken").status_code == 400
    from PIL import Image
    bomb = io.BytesIO(); Image.new("L", (6000, 6000), 255).save(bomb, "PNG"); assert len(bomb.getvalue()) < 200_000 and send("quin", bomb.getvalue()).status_code in (400, 413)  # tiny file, huge canvas
    gif = io.BytesIO(); Image.new("L", (40, 40), 255).save(gif, "GIF"); assert send("quin", gif.getvalue()).status_code == 415  # decoders other than PNG/JPEG never run
    assert send("aud", buf.getvalue()).status_code == 403 and send("bob", buf.getvalue()).status_code == 403
    assert cl("aud").get("/api/compliance/checks").json and len(cl("aud").get(f"/api/compliance/trace/{po['id']}").json["chain"]) >= 5 and cl("aud").get("/api/compliance/trace/999999").status_code == 404


def test_modelops_and_copilot(world, cl):
    d = cl("mgr").get("/api/models/drift").json; assert isinstance(d["retrain_recommended"], bool) and d["features"]; print("DRIFT", [(f["feature"], f["psi"], f["drift"]) for f in d["features"]])
    ex = cl("mgr").get("/api/models/supplier_ontime/explain").json; assert ex["features"] and abs(sum(f["importance"] for f in ex["features"])) <= 1.0001
    rx = cl("mgr").get("/api/models/rul/explain").json; assert rx["features"] and rx["base_rmse"] >= 0; print("RUL_EXPLAIN", rx["features"][:3])
    assert cl("mgr").get("/api/models/trigger_gap/explain").status_code == 404
    a = cl("bob").post("/api/copilot/ask", json={"question": "what is the gap"}, headers=H).json; assert a["in_scope"] and a["citations"] and "[1]" in a["answer"]
    o = cl("bob").post("/api/copilot/ask", json={"question": "write me a poem about the sea"}, headers=H).json; print("COPILOT_OOD", o["in_scope"], o["top_score"]); assert o["in_scope"] is False and not o["citations"]
    b = cl("bob").get("/api/brief/1").json; assert b["lines"] and b["text"]; assert cl("bob").get("/api/brief/99999").status_code == 404
    lg = cl("mgr").get("/api/ledger").json; assert "caveat" in lg["meta"]; print("LEDGER", lg["meta"])
    print("PHASE6B_METRICS", {m["name"]: {k: v for k, v in m["metrics"].items() if isinstance(v, (int, float, bool)) and not isinstance(v, bool)} for m in cl("aud").get("/api/models").json if m["stage"] == "production" and m["name"] in
          ("commodity_nn", "port_nn", "should_cost", "tender_win", "quote_ranker", "supplier_embedding", "customs_model", "rfq_tagger", "cert_ocr", "suspect_detector", "copilot_retriever")})


def test_phase6b_primitives():
    import numpy as np
    from app.ml import phase6b as pb, phase6c as pc
    rng = np.random.default_rng(0); a = rng.normal(0, 1, 2000); assert pb.psi(a, rng.normal(0, 1, 2000)) < 0.05 and pb.psi(a, rng.normal(1.5, 1, 2000)) > 0.25
    assert pb.ndcg_at(np.array([3, 2, 1, 0]), np.array([4.0, 3, 2, 1])) == 1.0 and pb.ndcg_at(np.array([3, 2, 1, 0]), np.array([1.0, 2, 3, 4])) < 0.8
    assert pc.edit_distance("PN-1234", "PN-1284") == 1 and pc.parse_cert(["P/N PN-0001", "S/N 123456", "MFR SUP-0007", "DATE 2026-03-14", "COND NEW"])["mfr"] == "SUP-0007"
    toks, tags = pc.make_rfq(["PN-0001"], rng); assert len(toks) == len(tags) and any(t == "B-PN" for t in tags) and ("PN", "PN-0001") in pc.spans(toks, tags)
    X, y, clear = pb.make_tenders(500, rng); assert X.shape == (500, 4) and 0.2 < y.mean() < 0.9
    f = {"pn": "PN-1", "mfr": "SUP-1", "sn": "123456", "cond": "NEW", "date": "2026-01-05"}; assert pc.cert_features(f, "PN-1", "SUP-1", 20)[0] == 1.0


# ---------------------------------------------------------------- Phase 7
def test_phase7_endpoints(world, cl):
    fm = cl("aud").get("/api/fleet/fault-modes").json; print("FAULT_MODES", fm["meta"], fm["modes"])
    assert fm["meta"]["k"] >= 1 and all(e["mode"] >= 1 for e in fm["engines"]) and all("near_baseline" in m for m in fm["modes"]) and isinstance(fm["meta"]["separates_degradation_only"], bool)
    b = cl("aud").get("/api/briefing").json; assert len(b["lines"]) >= 4 and all(l["text"] for l in b["lines"])
    ld = cl("aud").get("/api/lead/drift").json; print("LEAD_DRIFT", ld["meta"]); assert "n_tested" in ld["meta"]
    po = _po(world); ex = cl("aud").get(f"/api/lead/expedite/{po['sid']}/{po['pid']}?need_in_days=20").json
    assert 0 <= ex["success_probability"] <= 1 and ex["air"]["p10"] <= ex["air"]["p50"] <= ex["air"]["p90"]; print("EXPEDITE", ex["air"], ex["usual_mode"], ex["meta"])
    assert cl("aud").get("/api/lead/expedite/99999/1").status_code == 404
    se = cl("aud").get("/api/lead/seasonality").json; print("SEASONALITY", se["modes"]); assert set(se["modes"]) <= {"air", "sea", "road"}
    fx = cl("aud").get("/api/fx/exposure").json; assert fx["rate"] > 0 and fx["var"]["var_inr"] >= 0 and fx["open_foreign_usd"] >= 0; print("FX", fx["var"], fx["open_foreign_inr"])
    d = cl("aud").get(f"/api/price/decision/{po['pid']}").json; assert d["recommended"] in ("buy_now", "hold_14d", "hedge_price_lock") and len(d["options"]) == 3; print("DECISION", d["recommended"], d["forecast_used"])
    if not d["forecast_used"]: assert d["recommended"] != "hold_14d"
    assert cl("aud").get("/api/price/decision/99999").status_code == 404
    rt = cl("aud").get("/api/inventory/rotable-transfer").json; print("ROTABLE_TRANSFER_META", rt["meta"])
    rl = cl("aud").get("/api/orders/rl-policy").json; print("RL_META", rl["meta"]); assert all(0 <= r["rl_order"] <= 4 for r in rl["parts"])


def test_phase7_repair_negotiation(world, cl):
    c = connect(world[0].config["DB_PATH"]); r = c.execute("SELECT sp.supplier_id sid, sp.part_id pid FROM supplier_parts sp JOIN parts p ON p.id=sp.part_id WHERE p.is_rotable=1 AND (SELECT COUNT(*) FROM rotable_repairs WHERE part_id=p.id)>=4 LIMIT 1").fetchone(); c.close()
    assert r is not None
    rv = cl("aud").post("/api/inventory/repair-vs-buy", json={"part_id": r["pid"], "supplier_id": r["sid"], "need_in_days": 30}, headers=H).json
    assert rv["recommended"] in ("repair", "buy") and rv["options"][0]["expected_cost"] <= rv["options"][1]["expected_cost"]; print("REPAIR_VS_BUY", rv["options"])
    assert cl("aud").post("/api/inventory/repair-vs-buy", json={"part_id": 99999, "supplier_id": 1}, headers=H).status_code == 400
    nb = cl("bob").post("/api/negotiation/brief", json={"supplier_id": r["sid"], "part_id": r["pid"]}, headers=H); assert nb.status_code == 200 and nb.json["lines"] and nb.json["leverage"]; print("NEGOTIATION", nb.json["lines"])
    assert cl("aud").post("/api/negotiation/brief", json={"supplier_id": 1, "part_id": 1}, headers=H).status_code == 403 and cl("bob").post("/api/negotiation/brief", json={"supplier_id": 99999, "part_id": 1}, headers=H).status_code == 404
    print("PHASE7_METRICS", {m["name"]: {k: v for k, v in m["metrics"].items() if isinstance(v, (int, float, bool))} for m in cl("aud").get("/api/models").json if m["stage"] == "production" and m["name"] in ("offline_rl", "rotable_transfer")})


def test_phase7_primitives():
    import numpy as np
    from app.ml import phase7 as p7
    rng = np.random.default_rng(0); X = np.vstack([rng.normal(0, 0.3, (30, 4)), rng.normal(4, 0.3, (30, 4))]); r = p7.discover_fault_modes(X); assert r["k"] == 2 and r["silhouette"] > 0.6 and r["stability"] > 0.9
    assert p7.discover_fault_modes(rng.normal(0, 1, (60, 4)))["k"] == 1                                                  # structureless data must NOT invent modes
    rows = [(11, int(rng.random() < 0.5), "sea") for _ in range(200)] + [(3, int(rng.random() < 0.1), "sea") for _ in range(200)] + [(11, int(rng.random() < 0.1), "air") for _ in range(100)] + [(3, int(rng.random() < 0.1), "air") for _ in range(100)]
    s = p7.seasonality(rows); assert s["sea"]["significant"] and not s["air"]["significant"]
    rates = 84 * np.exp(np.cumsum(rng.normal(0, 0.003, 300))); v = p7.fx_var(rates, 1000.0); assert v["var_inr"] > 0 and v["p05"] < v["p95"] and p7.fx_var(rates[:10], 1.0) is None
    env = p7.Env(np.array([1.0]), np.array([0.5]), np.array([0.1]), np.array([3.0]), np.array([0.01]), np.array([1.0]), np.array([0.0]), np.random.default_rng(0)); env.on[:] = 0; r0 = env.step([0]); assert r0[0] <= 0 and env.on[0] == 0
    assert p7.rand_index(np.array([0, 0, 1, 1]), np.array([1, 1, 0, 0])) == 1.0


def test_similar_suppliers_and_lead_calibration(world, cl):
    r = cl("aud").get("/api/suppliers/1/similar"); assert r.status_code in (200, 404)
    ids = [s["id"] for s in cl("aud").get("/api/suppliers").json]; ok = None
    for i in ids:
        x = cl("aud").get(f"/api/suppliers/{i}/similar")
        if x.status_code == 200: ok = x.json; break
    assert ok and len(ok["similar"]) >= 1 and all(-1.0001 <= s["similarity"] <= 1.0001 for s in ok["similar"]) and all(s["code"] != ok["supplier"] for s in ok["similar"])
    assert cl("aud").get("/api/suppliers/99999/similar").status_code == 404
    m = next(m for m in cl("aud").get("/api/models").json if m["name"] == "leadtime_mdn" and m["stage"] == "production")["metrics"]
    print("LEAD_CALIBRATION", {k: m[k] for k in ("coverage_p10_p90", "coverage_after", "coverage_by_mode_before", "coverage_by_mode_after", "calib_k", "calib_n")})
    assert m["coverage_after"] >= m["coverage_p10_p90"] - 0.02 and all(v >= 0 for v in m["calib_k"].values())
    po = _po(world); bt = cl("aud").get(f"/api/lead/expedite/{po['sid']}/{po['pid']}").json["meta"]; print("RECENT_BACKTEST", bt["recalibration_backtest"], "recent air cov", bt["air_p10_p90_coverage_recent"])
    rb = bt["recalibration_backtest"]; assert rb is None or (rb["n_test"] == 120 and 0 <= rb["coverage_rolling"] <= 1)


# ---------------------------------------------------------------- Phase 8 (selected upgrades)
def _pending(cl):
    return [o for o in cl("aud").get("/api/orders").json if o["status"] == "pending"]


def test_phase8_decision_engine(world, cl):
    pend = _pending(cl); assert pend; rid = pend[0]["id"]
    j = cl("aud").post("/api/decision/joint", json={"rec_id": rid, "risk_aversion": 0.5}, headers=H); assert j.status_code == 200, j.json
    b = j.json["best"]; assert b["mode"] in ("air", "sea", "road") and b["wait_days"] in (0, 3, 7, 14, 21, 30) and b["cvar95"] >= b["expected_cost"] - 1e-6 and 0 <= b["p_aog"] <= 1 and b["carbon_kg"] >= 0
    assert len(j.json["alternatives"]) >= 1; print("JOINT_BEST", b, "saving_vs_current", j.json["saving_vs_current"])
    j2 = cl("aud").post("/api/decision/joint", json={"rec_id": rid, "risk_aversion": 1.0}, headers=H).json["best"]; assert j2["cvar95"] <= b["cvar95"] + 1e-6           # more risk-averse never has worse CVaR
    g1 = cl("aud").post("/api/decision/joint", json={"rec_id": rid, "risk_aversion": 0.0, "carbon_price": 0}, headers=H).json["best"]; g2 = cl("aud").post("/api/decision/joint", json={"rec_id": rid, "risk_aversion": 0.0, "carbon_price": 1e6}, headers=H).json["best"]
    assert g2["carbon_kg"] <= g1["carbon_kg"] + 1e-9                                                                                                                  # a high carbon price never raises emissions
    assert cl("aud").post("/api/decision/joint", json={"rec_id": 99999999}, headers=H).status_code == 404
    pt = cl("aud").get("/api/decision/pareto?n=6").json; assert pt["points"] and pt["frontier"] and all(0 <= p["hhi"] <= 1 and 0 <= p["mean_p_aog"] <= 1 for p in pt["points"]); print("PARETO", len(pt["points"]), len(pt["frontier"]))
    cf = cl("aud").post("/api/decision/counterfactual", json={"rec_id": rid}, headers=H).json; assert cf["sentences"] and set(cf["flip_at"]) == {"rul_days", "lead_multiplier", "aog_cost_multiplier"}; print("COUNTERFACTUAL", cf["current"], cf["flip_at"])


def test_phase8_risk_control_governance_aci(world, cl):
    rc = cl("aud").get("/api/orders/risk-control?alpha=0.1").json; print("CRC_TABLE", rc["table"]); assert set(rc["table"]) == {"0.05", "0.1", "0.2"}
    for a, v in rc["table"].items():
        if v.get("lambda") is not None: assert 0 <= v["test_aog_rate"] <= 1 and v["test_mean_wait"] >= 0
    lam = [v["lambda"] for a, v in sorted(rc["table"].items()) if v.get("lambda") is not None]; assert lam == sorted(lam)                                          # looser alpha never makes the trigger more cautious
    gv = cl("aud").get("/api/models/governance").json; print("GOVERNANCE", [(m["model"], m["status"]) for m in gv["models"]]); assert gv["summary"]["gated"] + gv["summary"]["pass"] + gv["summary"]["untrained"] == len(gv["models"])
    ap = cl("root").post("/api/models/governance/apply", json={}, headers=H); assert ap.status_code == 200 and cl("aud").post("/api/models/governance/apply", json={}, headers=H).status_code == 403
    c = connect(world[0].config["DB_PATH"]); n = c.execute("SELECT COUNT(*) FROM audit_log WHERE action='governance.apply'").fetchone()[0]; c.close(); assert n >= 1
    cm = cl("aud").get("/api/price/commodities").json
    if any(m["status"] == "gated" for m in gv["models"] if m["model"] == "commodity_nn"): assert cm["meta"]["gated"] and all(x["forecast_14d"] is None for x in cm["commodities"])
    ac = cl("aud").get("/api/lead/aci").json; print("ACI_BACKTEST", ac["backtest"], {k: (v["coverage_all"], v["coverage_last_40"]) for k, v in ac["live"].items()})
    assert all(0 <= v["coverage_all"] <= 1 for v in ac["live"].values()) and (ac["backtest"] is None or 0 <= ac["backtest"]["coverage_aci"] <= 1)


def test_phase8_federated_pooling_benchmark_carbon(world, cl):
    fd = cl("aud").get("/api/federated/reliability").json; print("FEDERATED", {k: v for k, v in fd["metrics"].items() if k != "dp_sweep"}, fd["metrics"].get("dp_sweep"))
    assert fd["metrics"]["n_airlines"] >= 2 and fd["metrics"]["epsilon_at_delta_1e-5"] > 0 and all(0 <= s["federated_late_prob"] <= 1 for s in fd["suppliers"])
    c = connect(world[0].config["DB_PATH"]); pid = c.execute("SELECT p.id FROM parts p WHERE is_rotable=1 AND (SELECT COUNT(*) FROM rotable_repairs WHERE part_id=p.id)>=6 LIMIT 1").fetchone()[0]; c.close()
    pl = cl("aud").get(f"/api/inventory/pooling/{pid}?service=0.9").json; print("POOLING", pl["independent"], pl["pooled"], pl["spares_saved"])
    assert pl["pooled"]["spares"] <= pl["independent"]["spares"] and all(r["pooled"]["expected_backorders"] <= r["independent"]["expected_backorders"] + 1e-9 for r in pl["table"]) and cl("aud").get("/api/inventory/pooling/99999").status_code == 400
    bm = cl("aud").get("/api/models/benchmark").json; assert bm["available"] is False and "how_to" in bm
    po = _po(world); m = cl("bob").post("/api/logistics/mode", json={"supplier_id": po["sid"], "part_id": po["pid"], "need_in_days": 25, "carbon_price": 5}, headers=H)
    if m.status_code == 200:
        mo = m.json["modes"]; assert all(x["carbon_kg"] >= 0 and abs(x["carbon_cost"] - 5 * x["carbon_kg"]) < 1e-6 for x in mo) and m.json["meta"]["greenest"] in ("air", "sea", "road")
    print("PHASE8_METRICS", {m_["name"]: {k: v for k, v in m_["metrics"].items() if isinstance(v, (int, float)) and not isinstance(v, bool)} for m_ in cl("aud").get("/api/models").json if m_["stage"] == "production" and m_["name"] in ("rul_dfl", "federated_reliability", "trigger_gap")})


def test_phase8_primitives(tmp_path):
    import numpy as np
    from scipy.stats import norm
    from app.ml import phase8 as p8
    rng = np.random.default_rng(1); taus = np.round(np.arange(0.02, 0.99, 0.02), 2); n = 3000; mu = rng.normal(10, 8, n); y = mu + rng.normal(0, 6, n); Q = np.array([m + 4 * norm.ppf(taus) for m in mu])
    for a in (0.1, 0.2):                                                                                        # CRC: exchangeable calibration and test => risk <= alpha (up to sampling noise)
        lam = p8.crc_lambda(Q[:1500], y[:1500], taus, a); w = p8.waits_at(Q[1500:], taus, lam); assert lam is not None and (((w > 0) & (y[1500:] < w)).mean()) <= a + 0.03
    q = np.c_[np.full(600, 8.0), np.full(600, 10.0), np.full(600, 12.0)]; yy = np.r_[10 + rng.normal(0, 2, 300), 10 + rng.normal(0, 6, 300)]                  # variance jump halfway: ACI must adapt
    c, _t, _k = p8.aci_run(q, yy, 0.2, 0.02); fixed = ((yy >= 8) & (yy <= 12)).astype(float); assert c[350:].mean() > fixed[350:].mean() + 0.1 and abs(c[300:].mean() - 0.8) < 0.1
    assert p8.simulate_pool([2, 2, 1], [1.2, 0.8, 0.5])[0] <= p8.simulate_independent([2, 2, 1], [1.2, 0.8, 0.5])[0] + 1e-9
    assert p8.carbon_kg("air", "Overseas EU") > p8.carbon_kg("road", "Overseas EU") > p8.carbon_kg("sea", "Overseas EU") and p8.carbon_kg("sea", "Chennai metro") < p8.carbon_kg("sea", "Overseas US")
    X = rng.normal(size=(1200, 4)); lab = (X[:, 0] + rng.normal(0, 1, 1200) > 0).astype(float); w_, met = p8.run_federated(X, lab, rng.integers(0, 3, 1200)); assert met["auc_federated_nodp"] > 0.7 and met["epsilon_at_delta_1e-5"] > 0 and met["dp_sweep"][0]["epsilon"] > met["dp_sweep"][-1]["epsilon"]
    def mk(nu, seed):
        r = np.random.default_rng(seed); rows = []
        for u in range(1, nu + 1):
            L = int(r.integers(110, 200))
            for cyc in range(1, L + 1): s = r.normal(0, 1, 21) + np.arange(21) * 0.1; s[[1, 2, 3, 6, 7]] += (cyc / L) ** 2 * np.array([3, 2, 2, 3, 2]); rows.append([u, cyc, r.normal(0, 0.002), r.normal(0, 3e-4), 100.0, *s])
        return np.array(rows)
    np.savetxt(tmp_path / "t.txt", mk(24, 1)); A = p8.parse_cmapss(tmp_path / "t.txt"); assert A.shape[1] == 26
    te = mk(10, 2); cut, truth = [], []
    for u in range(1, 11): rows = te[te[:, 0] == u]; k = int(rng.integers(60, len(rows) - 5)); cut.append(rows[:k]); truth.append(len(rows) - k)
    _m, bm = p8.benchmark_cmapss(A, np.vstack(cut), truth, epochs=4); assert bm["rmse"] < bm["rmse_mean_baseline"] and bm["nasa_score"] > 0 and bm["n_test_engines"] == 10
    try: p8.parse_cmapss(tmp_path / "bad.txt")
    except Exception: pass
    np.savetxt(tmp_path / "bad.txt", np.ones((5, 7)))
    import pytest
    with pytest.raises(ValueError): p8.parse_cmapss(tmp_path / "bad.txt")


def test_simulator_restart_keeps_serials_unique(world):
    """Regression: after a restart the engine counter was reset, so the first replacement engine collided with an existing serial and killed the simulator thread."""
    app, _ = world; sim = app.extensions["sim"]; c = connect(app.config["DB_PATH"]); before = c.execute("SELECT COUNT(*), MAX(serial) FROM engines").fetchone()
    sim._rebuild_state()                                   # what a restart does
    for _ in range(3): sim._new_engine(0)                  # must not raise sqlite3.IntegrityError
    after = c.execute("SELECT COUNT(*), COUNT(DISTINCT serial), MAX(serial) FROM engines").fetchone(); c.close()
    assert after[0] == before[0] + 3 and after[0] == after[1] and after[2] > before[1]
