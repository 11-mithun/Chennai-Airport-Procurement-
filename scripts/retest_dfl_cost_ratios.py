#!/usr/bin/env python3
"""Re-tests the cost-aware life forecast (DFL) against a standard forecast with a tuned shift at several holding costs.
The original DFL check used c_hold = 100 per day against c_day = c_aog / 7, where ordering early is nearly free. Here c_hold is varied
(100, 530, 1000, 5000 per day; 530 is the break-even found in the Gap-policy backtest) on the SAME data and split, so the only thing changing is the cost ratio.
Usage (from api/):  python ../scripts/retest_dfl_cost_ratios.py --db <sqlite of a trained world> [--epochs 8] [--out data_public/dfl_cost_ratio_test.json]"""
import argparse, json, os, sys, pathlib
import numpy as np, torch
ROOT = pathlib.Path(__file__).resolve().parent.parent / "api"; sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); ap.add_argument("--epochs", type=int, default=8); ap.add_argument("--out", default="data_public/dfl_cost_ratio_test.json"); A = ap.parse_args()
from app.db import connect
from app.ml import data as D, phase8 as p8
from app.ml.common import split3
from app.ml.rescore import cost_pref
conn = connect(A.db); c_aog, _ = cost_pref(conn); c_day = c_aog / 7.0
eng = D.engine_arrays(conn); tr, va, te = split3(list(eng), 0)
Xtr, ytr, _ = D.rul_windows(eng, tr); Xva, yva, _ = D.rul_windows(eng, va); Xte, yte, _ = D.rul_windows(eng, te)
mean, std = Xtr.mean((0, 1)), Xtr.std((0, 1)) + 1e-6; nz = lambda X: ((X - mean) / std).astype(np.float32)
rows = []
for c_hold in (100.0, 530.0, 1000.0, 5000.0):
    torch.manual_seed(0); np.random.seed(0)
    _, m = p8.compare_dfl(nz(Xtr), ytr, nz(Xva), yva, nz(Xte), yte, c_day, c_hold, epochs=A.epochs, seed=0)
    rows.append({"c_hold_per_day": c_hold, "c_day": c_day, "n_test_windows": m["n_test"], "cost_standard": m["cost_mse"], "cost_standard_shifted": m["cost_mse_shifted"], "cost_dfl": m["cost_dfl"],
                 "dfl_minus_shifted": m["dfl_vs_mse_shifted"], "ci95": m["dfl_vs_mse_shifted_ci95"], "dfl_better": m["dfl_better"], "late_rate_standard": m["late_rate_mse"], "late_rate_dfl": m["late_rate_dfl"], "shift_tuned": m["shift_tuned"]})
    print(json.dumps(rows[-1]), flush=True)
json.dump({"rows": rows, "limits": "One world, one seed, test windows from the same engines overlap (not independent), the simulated cost model is an assumption."}, open(A.out, "w"), indent=1)
