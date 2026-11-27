import numpy as np
import pytest
from app import create_app, limiter
from app.db import connect
from app.ml import data, registry as reg
from app.ml.score import Scorer
from app.ml.train import train_all


@pytest.fixture(scope="module")
def trained(tmp_path_factory):
    d = tmp_path_factory.mktemp("ml")
    app = create_app({"TESTING": True, "DB_PATH": str(d / "m.sqlite"), "SIM_RUN_THREAD": False, "PUBLIC_DIR": str(d / "pub"), "MODELS_DIR": str(d / "models")})
    limiter.enabled = False
    app.extensions["sim"].start(1, run_thread=False)
    metrics = train_all(app, quick=True, models_dir=str(d / "models"))
    yield app, metrics, d
    app.extensions["writer"].close()


def test_every_model_registered_and_promoted(trained):
    app, metrics, d = trained
    conn = connect(app.config["DB_PATH"])
    names = {r[0] for r in conn.execute("SELECT name FROM model_registry WHERE stage='production'").fetchall()}
    assert names >= {"rul", "rul_lstm", "rul_tcn", "rul_transformer", "leadtime_mdn", "supplier_ontime", "trigger_gap", "link_sage", "sdr_classifier"}
    ev = conn.execute("SELECT COUNT(*) FROM events WHERE type='model.registered'").fetchone()[0]
    assert ev >= 9


def test_rul_beats_naive_baseline(trained):
    _, m, _ = trained
    assert m["rul"]["rmse"] < 0.8 * m["rul"]["label_std"]
    assert m["rul"]["conformal_q90"] > 0 and m["rul"]["cmapss_score"] > 0


def test_leadtime_mdn_beats_gaussian_and_is_calibrated(trained):
    _, m, _ = trained
    assert m["leadtime_mdn"]["test_nll"] < m["leadtime_mdn"]["baseline_gaussian_nll"]
    assert 0.6 < m["leadtime_mdn"]["coverage_p10_p90"] < 0.97


def test_supplier_ontime_is_calibrated_but_has_no_proven_skill(trained):
    """KNOWN LIMITATION (documented): per-order on-time probability does NOT beat the base rate on a temporal holdout.
    We assert only what is true: calibration improves the raw estimate and all metrics are finite and recorded."""
    _, m, _ = trained
    s = m["supplier_ontime"]
    assert s["mdn_brier_cal"] < s["mdn_brier_raw"]
    assert all(np.isfinite(s[k]) for k in ("brier", "baseline_brier", "mdn_brier_cal", "mdn_brier_raw"))
    assert s["mdn_brier_cal"] < 0.35  # sanity bound: not wildly broken


def test_trigger_quantiles_calibrated_and_better_than_unconditional(trained):
    _, m, _ = trained
    t = m["trigger_gap"]
    assert 0.25 < t["cal_0.5"] < 0.75 and t["cal_0.1"] < 0.4 and t["cal_0.9"] > 0.6
    assert t["pinball_model"] < t["pinball_unconditional"]


def test_graph_recovers_hidden_links_above_chance(trained):
    _, m, _ = trained
    assert m["link_sage"]["hidden_link_auc"] > 0.6
    assert m["link_sage"]["hidden_precision_at_k"] > m["link_sage"]["hidden_base_rate"]


def test_text_classifier_beats_majority(trained):
    _, m, _ = trained
    assert m["sdr_classifier"]["test_acc"] > m["sdr_classifier"]["majority_baseline"] + 0.2


def test_scorer_roundtrip_and_cost_monotonicity(trained):
    app, _, d = trained
    conn = connect(app.config["DB_PATH"]); sc = Scorer(conn)
    assert all(sc.has(n) for n in ("rul", "leadtime_mdn", "supplier_ontime", "trigger_gap", "link_sage", "sdr_classifier"))
    eng = data.engine_arrays(conn); a = next(v for v in eng.values() if len(v["arr"]) > 40)["arr"]
    r = sc.rul(a[None, 10:40, 2:])
    assert 0 <= r["lo"][0] <= r["mean"][0] <= r["hi"][0] <= 125
    rows = data.lead_rows(conn); X = data.lead_matrix(rows[:20]); q = sc.lead_quantiles(X)
    assert q.shape == (20, 3) and (q[:, 0] <= q[:, 1]).all() and (q[:, 1] <= q[:, 2]).all()
    p = sc.ontime(X); assert ((p >= 0) & (p <= 1)).all()
    labs, probs = sc.classify(["oil leak at fuel pump . seepage from the casing . part removed from service"])
    assert labs[0] == "leak" and abs(probs.sum() - 1) < 1e-4
    F = np.tile(np.array([[60, 8, 20, 30, 45, 4, 8, 2]], np.float32), (1, 1))
    w = [int(sc.recommend(F, c_aog=ca, c_hold=1.0)["wait_days"][0]) for ca in (1.5, 5, 20, 100)]
    assert w == sorted(w, reverse=True)  # costlier AOG => order earlier (never later)
    links = sc.links(); assert len(links) > 10 and links[0][2] >= links[-1][2]


def test_cmapss_short_test_engine_is_padded_not_dropped():
    """Regression: a test engine with fewer than 30 cycles used to be dropped, shifting every later engine against the true-RUL file (FD002/FD004 RMSE was about 55 instead of about 15)."""
    import numpy as np
    from app.ml import phase8 as p8
    rng = np.random.default_rng(0)
    def eng(u, n): return np.column_stack([np.full(n, u), np.arange(1, n + 1), rng.normal(size=(n, 3)), rng.normal(size=(n, 21))])
    train = np.vstack([eng(1, 45), eng(2, 50)]); test = np.vstack([eng(1, 12), eng(2, 40)])
    X, y, units, Xt, ids = p8.prep_cmapss(train, test, 1)
    assert len(Xt) == 2 and list(ids) == [1, 2] and Xt.shape[1] == 30
