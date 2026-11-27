"""Phase 8 training hook: decision-focused RUL, federated reliability. (CRC is fitted inside the trigger training in train.py.)"""
import numpy as np
import torch
from . import data as D, phase8 as p8
from .common import split3


def train_p8(conn, w, models_dir, done, _dir, seed, quick, out, today):
    from .rescore import cost_pref
    c_aog, c_hold = cost_pref(conn); c_day = c_aog / 7.0   # an AOG WEEK costs c_aog (ASSUMPTION, same as the joint decision engine)
    eng = D.engine_arrays(conn); tr, va, te = split3(list(eng), seed)
    Xtr, ytr, _m = D.rul_windows(eng, tr); Xva, yva, _m2 = D.rul_windows(eng, va); Xte, yte, _m3 = D.rul_windows(eng, te)
    if len(Xtr) and len(Xva) and len(Xte):
        mean, std = Xtr.mean((0, 1)), Xtr.std((0, 1)) + 1e-6; nz = lambda X: ((X - mean) / std).astype(np.float32)
        m, met = p8.compare_dfl(nz(Xtr), ytr, nz(Xva), yva, nz(Xte), yte, c_day, c_hold, epochs=4 if quick else 8, seed=seed)
        v, d = _dir(models_dir, conn, "rul_dfl"); torch.save({"state": m.state_dict(), "d": int(Xtr.shape[2]), "mean": mean.tolist(), "std": std.tolist()}, d / "model.pt"); done("rul_dfl", v, d, met, "cost_dfl")
    else: out["rul_dfl"] = {"skipped": "no windows"}
    rows = [r for r in D.lead_rows(conn) if r["lead"] is not None]
    if len(rows) >= 300:
        X = D.lead_matrix(rows).astype(np.float64); y = np.array([float(r["lead"] > int(round(0.5 + 1.2 * r["promised"]))) for r in rows]); owner = np.array([(r["eid"] if r["eid"] is not None else r["po"]) % 3 for r in rows])
        cut = int(len(y) * 0.7); mu, sd = X[:cut].mean(0), X[:cut].std(0) + 1e-6; w_, met = p8.run_federated((X - mu) / sd, y, owner, seed, rounds=10)
        if w_ is not None:
            v, d = _dir(models_dir, conn, "federated_reliability"); torch.save({"w": w_.tolist(), "mu": mu.tolist(), "sd": sd.tolist()}, d / "model.pt"); done("federated_reliability", v, d, met, "auc_federated_dp", lower=False)
        else: out["federated_reliability"] = met
    else: out["federated_reliability"] = {"skipped": f"only {len(rows)} delivered shipments"}
