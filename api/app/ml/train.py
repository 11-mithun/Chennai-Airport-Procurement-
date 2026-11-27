"""Training pipeline: raw DB -> features -> train -> evaluate (holdout) -> register -> promote.
CLI:  python -m app.ml.train [--quick]   (run after the generator has produced history)"""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
import torch
from .. import create_app
from ..db import connect
from ..events import append_event
from ..gen.text_gen import LABELS
from . import data, health as hm, phase6 as p6, graph as gm, leadtime as ltm, registry as reg, rul as rulm, text as tm, trigger as trg
from .common import seed_all, split3

P = {"full": dict(rul=16, mdn=80, q=300, g=400, t=15), "quick": dict(rul=4, mdn=30, q=150, g=250, t=8)}


def _dir(models_dir, conn, name):
    v = reg.next_version(conn, name); d = Path(models_dir) / name / f"v{v}"; d.mkdir(parents=True, exist_ok=True); return v, d


def train_all(app, quick: bool = False, models_dir: str | None = None, seed: int = 0) -> dict:
    seed_all(seed)
    cfg = P["quick" if quick else "full"]
    models_dir = models_dir or app.config.get("MODELS_DIR", "models_store")
    w, hub = app.extensions["writer"], app.extensions["hub"]
    conn = connect(app.config["DB_PATH"]); out = {}

    def done(name, v, d, metrics, key, lower=True):
        reg.register(w, name, v, d, metrics); promoted = reg.maybe_promote(w, conn, name, v, key, lower)
        append_event(w, hub, "model.registered", "pipeline", "model", name, {"version": v, "promoted": promoted, "metrics": {k: round(float(x), 4) for k, x in metrics.items() if isinstance(x, (int, float))}})
        out[name] = metrics

    # ---------------- RUL (model arena) ----------------
    eng = data.engine_arrays(conn)
    tr_ids, va_ids, te_ids = split3(list(eng), seed)
    Xtr, ytr, _ = data.rul_windows(eng, tr_ids); Xva, yva, _ = data.rul_windows(eng, va_ids); Xte, yte, _ = data.rul_windows(eng, te_ids)
    mean, std = Xtr.mean((0, 1)), Xtr.std((0, 1)) + 1e-6
    nz = lambda X: ((X - mean) / std).astype(np.float32)
    Xtr, Xva, Xte = nz(Xtr), nz(Xva), nz(Xte)
    models, best = {}, (None, 1e9)
    cv = hm.rul_cv(eng, tr_ids + va_ids, list(rulm.ARCHS), rulm, data.rul_windows, k=3, epochs=cfg["rul"] // 2, seed=seed)
    v, d = _dir(models_dir, conn, "rul_cv"); reg.register(w, "rul_cv", v, d, {"by_arch": cv, "selected": min(cv, key=lambda a: cv[a]["cv_rmse"])}); out["rul_cv"] = cv
    for arch in rulm.ARCHS:
        m, h = rulm.train(arch, Xtr, ytr, Xva, yva, epochs=cfg["rul"], seed=seed)
        met = {**rulm.metrics(yte, rulm.predict(m, Xte)), "val_rmse": h["val_rmse"], "label_std": float(yte.std()), "conformal_q90": rulm.conformal_q(m, Xva, yva), "n_test": int(len(yte))}
        v, d = _dir(models_dir, conn, f"rul_{arch}")
        torch.save({"state": m.state_dict(), "arch": arch, "d": Xtr.shape[2], "mean": mean.tolist(), "std": std.tolist(), "conformal": met["conformal_q90"]}, d / "model.pt")
        done(f"rul_{arch}", v, d, met, "val_rmse"); models[arch] = (m, met)
        met["cv_rmse"] = cv[arch]["cv_rmse"]
        if cv[arch]["cv_rmse"] < best[1]:
            best = (arch, cv[arch]["cv_rmse"])
    arch = best[0]; m, met = models[arch]
    v, d = _dir(models_dir, conn, "rul")
    torch.save({"state": m.state_dict(), "arch": arch, "d": Xtr.shape[2], "mean": mean.tolist(), "std": std.tolist(), "conformal": met["conformal_q90"]}, d / "model.pt")
    done("rul", v, d, {**met, "arch": arch, "selected_by": "engine-grouped CV RMSE"}, "val_rmse")
    rul_model, rul_norm = m, {"mean": mean, "std": std}

    # ---------------- lead time + on-time ----------------
    rows = data.lead_rows(conn); X = data.lead_matrix(rows)
    # Right-censoring guard: shipments dispatched in the last 75 days only appear as delivered if they were FAST,
    # which biases both training and evaluation. Treat them as not-yet-matured (excluded from labels).
    cutoff = max(r["day"] for r in rows) - 75
    rows = [dict(r, lead=None) if r["day"] > cutoff else r for r in rows]
    deliv = [i for i, r in enumerate(rows) if r["lead"] is not None]
    n = len(deliv); a, b = int(.7 * n), int(.85 * n)
    itr, iva, ite = deliv[:a], deliv[a:b], deliv[b:]
    y = np.array([rows[i]["lead"] for i in range(len(rows)) if rows[i]["lead"] is not None], np.float32)
    ytr_, yva_, yte_ = y[:a], y[a:b], y[b:]
    mdn, mnorm, h = ltm.train_mdn(X[itr], ytr_, X[iva], yva_, epochs=cfg["mdn"], seed=seed)
    met = ltm.eval_mdn(mdn, mnorm, X[ite], yte_, ytr_) | h
    # per-mode conformal recalibration: fitted on the validation slice, scored on the untouched test slice (before vs after)
    q_va, q_te = ltm.quantiles(mdn, mnorm, X[iva]), ltm.quantiles(mdn, mnorm, X[ite]); m_va, m_te = ltm._mode_idx(X[iva]), ltm._mode_idx(X[ite])
    calib = ltm.calibrate_quantiles(q_va, yva_, m_va); q_cal = ltm.apply_calibration(q_te, m_te, calib)
    met.update(coverage_by_mode_before=ltm.coverage_by_mode(q_te, yte_, m_te), coverage_by_mode_after=ltm.coverage_by_mode(q_cal, yte_, m_te), coverage_after=float(((yte_ >= q_cal[:, 0]) & (yte_ <= q_cal[:, 2])).mean()),
               calib_k={k: v_["k"] for k, v_ in calib.items()}, calib_n=int(len(yva_)))
    v, d = _dir(models_dir, conn, "leadtime_mdn")
    torch.save({"state": mdn.state_dict(), "d": X.shape[1], "mu": mnorm["mu"].tolist(), "sd": mnorm["sd"].tolist(), "calib": calib}, d / "model.pt")
    done("leadtime_mdn", v, d, met, "test_nll")
    prom = np.array([rows[i]["promised"] for i in deliv]); ot = (y <= np.ceil(1.2 * prom)).astype(int)  # on time = within a 20% tolerance of the promised lead
    clf, met = ltm.train_ontime(X[itr], ot[:a], X[iva], ot[a:b], X[ite], ot[b:])
    v, d = _dir(models_dir, conn, "supplier_ontime"); clf.save_model(str(d / "model.txt"))
    tol = np.ceil(1.2 * prom)
    pv, pt = ltm.prob_le(mdn, mnorm, X[iva], tol[a:b]), ltm.prob_le(mdn, mnorm, X[ite], tol[b:])
    pa, pb = ltm.platt_fit(pv, ot[a:b])                      # calibrate on validation only
    pc = ltm.platt_apply(pt, pa, pb)
    met.update(mdn_brier_raw=float(((pt - ot[b:]) ** 2).mean()), mdn_brier_cal=float(((pc - ot[b:]) ** 2).mean()), mdn_auc=ltm.auc(ot[b:], pt), platt=[pa, pb])
    (d / "platt.json").write_text(json.dumps({"a": pa, "b": pb}))
    done("supplier_ontime", v, d, met, "mdn_brier_cal")

    # ---------------- trigger (gap quantile net) ----------------
    g = trg.build_gap(eng, rows, X, rul_model, rul_norm, mdn, mnorm)
    if g is not None and len(g[1]) >= 60:
        F, gy, gday = g; o = np.argsort(gday, kind="stable"); F, gy = F[o], gy[o]
        a, b = int(.7 * len(gy)), int(.85 * len(gy))
        net, tn, h = trg.train_qnet(F[:a], gy[:a], F[a:b], gy[a:b], epochs=cfg["q"], seed=seed)
        met = trg.eval_qnet(net, tn, F[b:], gy[b:], gy[:a]) | h | {"n": int(len(gy))}
        # split-conformal recalibration: offsets fitted on the validation slice, scored on the untouched test slice
        Qv = np.sort(trg.predict_q(net, tn, F[a:b], trg.TAUS), 1); delta = hm.conformal_offsets(Qv, gy[a:b], trg.TAUS)
        cal = trg.eval_qnet(net, tn, F[b:], gy[b:], gy[:a], delta)
        from . import phase8 as p8  # conformal risk control: lambda per alpha fitted on the validation slice, risk scored on the untouched test slice
        Qte = np.sort(trg.predict_q(net, tn, F[b:], trg.TAUS, delta), 1); Qva = np.sort(trg.predict_q(net, tn, F[a:b], trg.TAUS, delta), 1); crc = p8.crc_table(Qva, gy[a:b], Qte, gy[b:], trg.TAUS)
        met["crc"] = crc
        met.update({"conf_" + k: v for k, v in cal.items()}, conf_n_cal=int(b - a), conf_n_test=int(len(gy) - b))
        v, d = _dir(models_dir, conn, "trigger_gap")
        torch.save({"state": net.state_dict(), "d": F.shape[1], "mu": tn["mu"].tolist(), "sd": tn["sd"].tolist(), "delta": delta.tolist(), "crc": crc}, d / "model.pt")
        done("trigger_gap", v, d, met, "pinball_model")
    else:
        out["trigger_gap"] = {"skipped": "not enough PO-with-engine history yet"}

    # ---------------- supplier graph ----------------
    S, idx, NX, tier = gm.node_data(conn); obs, hid = gm.links(conn, idx)
    if len(obs) >= 8:
        reg_ = gm.regions(S)
        sage, h = gm.train_sage(NX, tier, obs, reg_, epochs=cfg["g"], seed=seed)
        cand, s = gm.score_all(sage, NX, tier, obs, reg_)
        met = h | gm.hidden_recovery(cand, s, obs, hid, tier)
        v, d = _dir(models_dir, conn, "link_sage")
        torch.save({"state": sage.state_dict(), "d": NX.shape[1]}, d / "model.pt")
        done("link_sage", v, d, met, "heldout_observed_auc", lower=False)

    # ---------------- defect-report classifier ----------------
    R = conn.execute("SELECT text,gen_label FROM sdr_reports ORDER BY id").fetchall()
    if len(R) >= 300:
        v, d = _dir(models_dir, conn, "sdr_classifier")
        tm_, met = tm.train_text([r[0] for r in R], [r[1] for r in R], d / "spm", epochs=cfg["t"], seed=seed)
        torch.save({"state": tm_.state_dict(), "V": tm_.emb.num_embeddings}, d / "model.pt")
        done("sdr_classifier", v, d, met, "test_acc", lower=False)
    # ---------------- Phase-5 health suite ----------------
    stat = {r["id"]: r["status"] for r in conn.execute("SELECT id,status FROM engines").fetchall()}
    art, met = hm.train_suite(eng, tr_ids, va_ids, te_ids, stat, seed=seed, quick=quick)
    v, d = _dir(models_dir, conn, "health_suite"); torch.save(art, d / "model.pt")
    done("health_suite", v, d, met, "surv_val_nll")
    # ---------------- Phase-6 Zone-3 models ----------------
    from ..gen.phase6_gen import ensure_repairs
    from ..routes._util import day as _day
    ensure_repairs(w, conn, _day(conn), seed)
    parts = [(r["id"], r["part_no"], r["family"], r["criticality"], r["is_rotable"]) for r in conn.execute("SELECT id,part_no,family,criticality,is_rotable FROM parts ORDER BY id").fetchall()]
    if len(parts) >= 5:
        m, met = p6.train_dual(parts, seed, quick=quick)
        v, d = _dir(models_dir, conn, "ad_encoder")
        torch.save({"state": m.state_dict(), "part_vecs": [p6.hash_vec(p6.part_text(*q[1:])).tolist() for q in parts], "part_ids": [q[0] for q in parts], "part_nos": [q[1] for q in parts], "families": [q[2] for q in parts]}, d / "model.pt")
        done("ad_encoder", v, d, met, "mrr", lower=False)
        today = _day(conn); weeks = today // 7 + 1; byp = {q[0]: np.zeros(weeks, np.float32) for q in parts}
        for r in conn.execute("SELECT part_id,created_day,qty FROM pos").fetchall(): byp[r["part_id"]][min(r["created_day"] // 7, weeks - 1)] += r["qty"]
        st = np.array([[q[3] / 5.0, float(q[4])] for q in parts], np.float32)
        dm, dmet = p6.train_demand([byp[q[0]] for q in parts], st, seed, epochs=120 if quick else 250)
        if dm is not None:
            v, d = _dir(models_dir, conn, "demand_nn"); torch.save({"state": dm.state_dict()}, d / "model.pt"); done("demand_nn", v, d, dmet, "pdev_nn")
        else:
            out["demand_nn"] = dmet
    from . import p6train, p7train, p8train
    p6train.train_rest(conn, w, models_dir, done, _dir, seed, quick, out, _day(conn))
    p7train.train_p7(conn, w, models_dir, done, _dir, seed, quick, out, _day(conn))
    p8train.train_p8(conn, w, models_dir, done, _dir, seed, quick, out, _day(conn))
    conn.close()
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true"); a = ap.parse_args()
    app = create_app()
    print(json.dumps(train_all(app, quick=a.quick), indent=2, default=float)); return 0


if __name__ == "__main__":
    sys.exit(main())
