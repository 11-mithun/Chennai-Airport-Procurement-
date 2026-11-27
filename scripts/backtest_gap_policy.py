#!/usr/bin/env python3
"""Cost-aware, day-by-day backtest of the Gap (order-timing) policy on engines that were really removed in the simulated history.

For every removed engine that has a purchase order we replay its life: every STEP flights from flight 30 on we score the life forecast using ONLY the
readings available that day (1 flight = 1 day in this world), and each policy decides whether to order now. The part then arrives after the lead time that
REALLY happened for that order. Cost per order = c_aog * days the aircraft waited for the part + c_hold * days the part sat waiting for the engine
(the same per-day costs the trigger uses: tau = c_hold / (c_hold + c_aog)). Part prices are the same under every policy, so they cancel out.
Policies compared on the same forecasts: the learned Gap trigger; the risk-controlled trigger (the app's "order timing with a safety limit" at 5, 10 and 20% allowed groundings caused by waiting, where feasible); simple rule A (order when forecast life <= median lead time); simple rule B (<= 90th
percentile lead time); a tuned rule (best multiple of the 90th-percentile lead, chosen with hindsight, so it favours the baseline); what actually happened;
and ordering only after failure.
Usage (from api/):  python ../scripts/backtest_gap_policy.py --db <sqlite> --models <models dir>   (a world created by train_all)
Limits (also saved in the result): simulated data, few removed engines (orders of one engine are not independent), real lead time reused, one seed."""
import argparse, json, os, sys, pathlib
import numpy as np, torch
torch.manual_seed(0); np.random.seed(0)  # the life forecast samples, so seed it for repeatable results
ROOT = pathlib.Path(__file__).resolve().parent.parent / "api"; sys.path.insert(0, str(ROOT)); os.chdir(ROOT)
ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); ap.add_argument("--models", required=True); ap.add_argument("--step", type=int, default=5); ap.add_argument("--out", default="data_public/backtest_gap_policy.json"); A = ap.parse_args()
from app import create_app
from app.db import connect
from app.ml import data as D, trigger as trg
from app.ml.score import Scorer
from app.ml.rescore import cost_pref, hist_features
LOCAL = {"India", "IN"}
try:
    from app.ml.rescore import LOCAL as _L; LOCAL = _L
except Exception: pass
app = create_app({"TESTING": True, "DB_PATH": A.db, "MODELS_DIR": A.models, "RATELIMIT_ENABLED": False, "SIM_RUN_THREAD": False, "RESCORE_THREAD": False, "PUBLIC_DIR": "data_public"})
conn = connect(A.db); sc = Scorer(conn); c_aog, c_hold = cost_pref(conn); hist, hdef = hist_features(conn)
q = conn.execute("""SELECT p.id po_id,p.engine_id,p.part_id,p.supplier_id,pt.criticality crit,p.created_day,rc.lead_days,rc.received_day,
                    (SELECT unit_price FROM supplier_parts sp WHERE sp.part_id=p.part_id AND sp.supplier_id=p.supplier_id) price
                    FROM pos p JOIN engines e ON e.id=p.engine_id JOIN receipts rc ON rc.po_id=p.id JOIN parts pt ON pt.id=p.part_id WHERE e.status='removed'""").fetchall()
sup = {s["id"]: dict(s) for s in conn.execute("SELECT id,region,tier,base_lead_days FROM suppliers").fetchall()}
_probe = trg.features(np.array([50.0]), np.array([10.0]), np.array([[5.0, 10.0, 20.0]]), [2], [100.0], [1])
AL = [a for a in (0.05, 0.1, 0.2) if sc.crc_wait(_probe, a) is not None]  # risk-control levels the trained trigger has a feasible setting for
RC = [f"risk_controlled_{a}" for a in AL]
POL = ["gap_policy"] + RC + ["rule_median_lead", "rule_p90_lead", "rule_tuned", "actual", "reactive"]
MULTS = (1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0)
series = {}  # per engine, scored once (the life forecast does not depend on the part): arrays of (day, mean, std)
def engine_series(eid, arr, days):
    if eid not in series:
        ks = list(range(30, len(arr) + 1, A.step)); R = sc.rul(np.array([arr[k - 30:k] for k in ks]))
        series[eid] = ([days[k - 1] for k in ks], np.asarray(R["mean"], float), np.asarray(R["std"], float))
    return series[eid]
def first(mask, dlist, default):
    i = np.flatnonzero(mask); return dlist[int(i[0])] if len(i) else default
rows = []
for r in q:
    cols = ",".join(D.COLS); rd = conn.execute(f"SELECT day,cycle,{cols} FROM sensor_readings WHERE engine_id=? ORDER BY cycle", (r["engine_id"],)).fetchall()
    if len(rd) < 40: continue
    removed = rd[-1]["day"]; arr = np.array([tuple(x)[2:] for x in rd], np.float32); days = [x["day"] for x in rd]
    s_ = sup[r["supplier_id"]]; row = {"region": s_["region"], "mode": "road" if s_["region"] in LOCAL else "air", "tier": s_["tier"], "promised": max(1, round(s_["base_lead_days"])),
                                       "crit": r["crit"], "price": r["price"] or 1.0, "qty": 1, "f_hist": hist.get(r["supplier_id"], hdef)}
    lq = sc.lead_quantiles(D.lead_matrix([row])); lead = float(r["lead_days"]); dl, mean, std = engine_series(r["engine_id"], arr, days); K = len(dl)
    F = trg.features(mean, std, np.repeat(lq, K, axis=0), [row["crit"]] * K, [row["price"]] * K, [1] * K)
    od = {"reactive": removed, "actual": r["created_day"], "gap_policy": first(sc.recommend(F, c_aog, c_hold)["wait_days"] == 0, dl, removed),
          "rule_median_lead": first(mean <= lq[0, 1], dl, removed), "rule_p90_lead": first(mean <= lq[0, 2], dl, removed)}
    for a in AL: od[f"risk_controlled_{a}"] = first(sc.crc_wait(F, a)["wait_days"] == 0, dl, removed)
    for m in MULTS: od[f"mult_{m}"] = first(mean <= m * lq[0, 2], dl, removed)
    rec = {"po_id": r["po_id"], "engine_id": r["engine_id"], "removed_day": removed, "lead_days": lead}
    for p in ["gap_policy"] + RC + ["rule_median_lead", "rule_p90_lead", "actual", "reactive"] + [f"mult_{m}" for m in MULTS]:
        arrive = r["received_day"] if p == "actual" else od[p] + lead
        rec[p] = {"order_day": od[p], "days_ahead": removed - od[p], "late_days": max(0.0, arrive - removed), "early_days": max(0.0, removed - arrive)}
    rows.append(rec)
def tot(p, key): return float(sum(x[p][key] for x in rows))
def cost(p, ca, ch): return ca * tot(p, "late_days") + ch * tot(p, "early_days")
best = min(MULTS, key=lambda m: cost(f"mult_{m}", c_aog, c_hold))
for x in rows: x["rule_tuned"] = x[f"mult_{best}"]
summary = {p: {"orders_grounded": sum(1 for x in rows if x[p]["late_days"] > 0), "grounded_days": tot(p, "late_days"), "early_days": tot(p, "early_days"),
               "mean_days_ordered_ahead": float(np.mean([x[p]["days_ahead"] for x in rows])), "total_cost": cost(p, c_aog, c_hold)} for p in POL}
sens = {f"c_aog={ca:g}": {p: cost(p, ca, c_hold) for p in POL} for ca in (c_aog / 10, c_aog, c_aog * 10)}
sens_h = {f"c_hold={ch:g}": {p: cost(p, c_aog, ch) for p in POL} for ch in (c_hold / 10, c_hold, c_hold * 10, c_hold * 50)}
late_t, early_t, late_g, early_g = tot("rule_tuned", "late_days"), tot("rule_tuned", "early_days"), tot("gap_policy", "late_days"), tot("gap_policy", "early_days")
breakeven = c_aog * (late_g - late_t) / (early_t - early_g) if early_t > early_g and late_g > late_t else None  # holding cost per day above which the learned policy is cheaper than the tuned rule
meta = {"n_orders": len(rows), "n_removed_engines": len({r["engine_id"] for r in q}), "tuned_rule": f"order when forecast life <= {best} x the 90th-percentile lead time; the multiple was picked with hindsight on these same orders, which favours this baseline", "c_aog_per_day": c_aog, "c_hold_per_day": c_hold, "summary": summary, "cost_sensitivity_to_c_aog": sens, "cost_sensitivity_to_c_hold": sens_h, "breakeven_c_hold_gap_vs_tuned_rule": breakeven,
        "risk_control_levels_available": AL, "limits": "Simulated data, few removed engines (orders of one engine are not independent), the real lead time of each order is reused, one seed, part prices cancel out. The sensitivity table changes the true cost of a grounded day but keeps the trigger as trained."}
json.dump({"rows": rows, "meta": meta}, open(A.out, "w"), indent=1); print(json.dumps(meta, indent=1))
