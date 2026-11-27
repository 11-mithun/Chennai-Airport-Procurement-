import numpy as np
import pytest
from app import create_app, limiter
from app.gen import bootstrap
from app.gen.gmm import DiagGMM
from app.gen.sensor_gen import SensorGenerator
from app.gen.ledger_gen import LedgerGenerator
from .conftest import H


def test_gmm_recovers_clusters():
    rng = np.random.default_rng(0)
    X = np.vstack([rng.normal(-5, .5, (300, 2)), rng.normal(5, .5, (300, 2))])
    g = DiagGMM(k=2, seed=1).fit(X)
    assert sorted(np.round(g.mu[:, 0]).tolist()) == [-5.0, 5.0]
    assert abs(g.sample(2000, rng).mean()) < 0.5


def test_sensor_generator_is_learned_and_deterministic():
    units, name = bootstrap.sensor_corpus(np.random.default_rng(1), 80)
    assert name == "bootstrap"
    g = SensorGenerator().fit(units, 0)
    life = np.array([len(u) for u in units])
    draws = [g.new_engine(np.random.default_rng(i)).T for i in range(300)]
    assert abs(np.mean(draws) - life.mean()) < 25  # lifetime distribution was fitted, not hard-coded
    def traj(seed):
        r = np.random.default_rng(seed); st = g.new_engine(r)
        return np.array([g.step(st, c, r)[1] for c in range(1, st.T + 1)])
    a, b = traj(5), traj(5)
    assert np.allclose(a, b)
    # degradation signal: at least some sensors trend with cycle
    corr = [abs(np.corrcoef(np.arange(len(a)), a[:, j])[0, 1]) for j in range(a.shape[1])]
    assert max(corr) > 0.8


def test_ledger_lead_times_have_delay_tail():
    rng = np.random.default_rng(2)
    tbl, _ = bootstrap.supplier_table(rng)
    lg = LedgerGenerator().fit_suppliers(tbl, 0)
    sups = [lg.sample_supplier(rng) for _ in range(50)]
    assert {s["region"] for s in sups} >= {"Chennai metro"} or len({s["region"] for s in sups}) > 2
    over = [s for s in sups if s["region"].startswith("Overseas")]
    dom = [s for s in sups if s["region"] == "Chennai metro" or s["region"].startswith("Sriper")]
    assert np.mean([s["base_lead_days"] for s in over]) > np.mean([s["base_lead_days"] for s in dom])
    leads = [lg.lead_time(over[0], rng)[0] for _ in range(500)]
    assert min(leads) >= 1 and np.percentile(leads, 95) > np.median(leads)


@pytest.fixture()
def sim_app(tmp_path, pw_hash):
    a = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "s.sqlite"), "RATELIMIT_ENABLED": False,
                    "SIM_RUN_THREAD": False, "PUBLIC_DIR": str(tmp_path / "pub")})
    limiter.enabled = False
    a.extensions["writer"].submit(lambda c: c.execute("INSERT INTO users(username,password_hash,role) VALUES ('root',?,'admin')", (pw_hash,)))
    yield a
    a.extensions["writer"].close()


def q(app, sql):
    return app.extensions["writer"].submit(lambda c: c.execute(sql).fetchall())


def test_start_control_seeds_world_and_hides_the_future(sim_app):
    c = sim_app.test_client()
    assert c.post("/api/auth/login", json={"username": "root", "password": "correct-horse-battery"}, headers=H).status_code == 200
    assert c.post("/api/control/start", json={"speed": 10}, headers=H).status_code == 200
    assert q(sim_app, "SELECT COUNT(*) FROM suppliers")[0][0] == sim_app.extensions["sim"].n_suppliers
    assert q(sim_app, "SELECT COUNT(*) FROM sensor_readings")[0][0] > 1000
    assert q(sim_app, "SELECT COUNT(*) FROM receipts")[0][0] > 50
    # no receipt may exist for a shipment still in transit (no future leakage)
    assert q(sim_app, "SELECT COUNT(*) FROM receipts r JOIN shipments s ON s.po_id=r.po_id WHERE s.status='in_transit'")[0][0] == 0
    # every receipt lead equals received - dispatch and is positive
    bad = q(sim_app, "SELECT COUNT(*) FROM receipts r JOIN shipments s ON s.po_id=r.po_id WHERE r.lead_days<=0 OR r.lead_days != r.received_day - s.dispatch_day")
    assert bad[0][0] == 0
    assert c.post("/api/control/start", json={"speed": 1}, headers=H).status_code == 409


def test_ticks_emit_events_and_replace_failed_engines(sim_app):
    sim = sim_app.extensions["sim"]
    sim.start(1, run_thread=False)
    before = q(sim_app, "SELECT COUNT(*) FROM engines")[0][0]
    for _ in range(400):
        sim.tick(emit=False)
    assert q(sim_app, "SELECT COUNT(*) FROM engines")[0][0] > before          # failures replaced
    assert q(sim_app, "SELECT COUNT(*) FROM engines WHERE status='active'")[0][0] == sim.n_engines
    out = sim.tick()
    assert out["sensor_rows"] == sim.n_engines
    ev = q(sim_app, "SELECT source,type FROM events WHERE type='sim.tick'")
    assert ev and ev[-1][0] == "generator"


def test_engine_rul_labels_are_consistent(sim_app):
    sim = sim_app.extensions["sim"]; sim.start(1, run_thread=False)
    for _ in range(300):
        sim.tick(emit=False)
    rows = q(sim_app, "SELECT e.id,e.cycle,e.fail_cycle,e.status FROM engines e WHERE status='removed'")
    assert rows and all(r["cycle"] >= r["fail_cycle"] for r in rows)


def test_determinism_same_seed_same_world(tmp_path, pw_hash):
    def world(p):
        a = create_app({"TESTING": True, "DB_PATH": str(p / "d.sqlite"), "SIM_RUN_THREAD": False, "PUBLIC_DIR": str(p / "x")})
        a.extensions["sim"].start(1, run_thread=False)
        for _ in range(5):
            a.extensions["sim"].tick(emit=False)
        r = q(a, "SELECT code,region,round(base_lead_days,6) FROM suppliers ORDER BY id LIMIT 5")
        s = q(a, "SELECT round(s1,6) FROM sensor_readings ORDER BY engine_id,cycle LIMIT 5")
        a.extensions["writer"].close()
        return [tuple(x) for x in r], [tuple(x) for x in s]
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    assert world(tmp_path / "a") == world(tmp_path / "b")


def test_links_reports_and_hidden_truth(sim_app):
    sim = sim_app.extensions["sim"]; sim.start(1, run_thread=False)
    L = q(sim_app, "SELECT parent_id,child_id,observed FROM supplier_links")
    assert len(L) > 20 and 0.5 < sum(r[2] for r in L) / len(L) < 0.9
    tiers = {r[0]: r[1] for r in q(sim_app, "SELECT id,tier FROM suppliers")}
    assert all(tiers[p] == tiers[c] - 1 for p, c, _ in L)  # links always go one tier up
    R = q(sim_app, "SELECT text,gen_label FROM sdr_reports")
    assert len(R) > 500 and len({r[1] for r in R}) == 6 and all(len(r[0]) > 20 for r in R)
