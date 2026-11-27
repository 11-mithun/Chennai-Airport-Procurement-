#!/usr/bin/env python3
"""Benchmark the RUL network on the REAL NASA C-MAPSS files (FD001-FD004). Put train_FD00x.txt, test_FD00x.txt and RUL_FD00x.txt in api/data_public/ (or api/data_public/CMAPSS/).
Run from api/:  python ../scripts/benchmark_cmapss.py [--epochs 20] [--subsets FD001 FD003]
Writes api/data_public/benchmark_cmapss.json, which the Model Ops page shows. Scores the LAST window of every test engine: RMSE and the NASA asymmetric score.
Run on the real NASA files (FD001-FD004, 20 epochs): RMSE 15.2 / 14.3 / 14.5 / 15.6 against about 40-44 for always predicting the average. Test engines shorter than the window are padded, never dropped, so predictions stay aligned with RUL_FD00x.txt."""
import argparse, json, pathlib, sys, time
sys.path.insert(0, str(pathlib.Path.cwd()))
import numpy as np
from app.ml import phase8 as p8

ap = argparse.ArgumentParser(); ap.add_argument("--epochs", type=int, default=20); ap.add_argument("--subsets", nargs="*", default=["FD001", "FD002", "FD003", "FD004"]); a = ap.parse_args()
root = pathlib.Path("data_public"); res = {}
for fd in a.subsets:
    f = {k: next(iter(list(root.glob(f"**/{k}_{fd}.txt"))), None) for k in ("train", "test", "RUL")}
    if not all(f.values()): print(f"{fd}: files missing, skipped"); continue
    t = time.time(); tr, te = p8.parse_cmapss(f["train"]), p8.parse_cmapss(f["test"]); rul = np.loadtxt(f["RUL"]).ravel()
    _m, met = p8.benchmark_cmapss(tr, te, rul, k_conditions=6 if fd in ("FD002", "FD004") else 1, epochs=a.epochs); met["seconds"] = round(time.time() - t, 1); res[fd] = met; print(fd, met)
if res: (root / "benchmark_cmapss.json").write_text(json.dumps({"epochs": a.epochs, "subsets": res, "note": "single LSTM, 30-cycle window, RUL capped at 125, last window per test engine"}, indent=1)); print("wrote data_public/benchmark_cmapss.json")
else: print("nothing run: no C-MAPSS files found in api/data_public"); sys.exit(1)
