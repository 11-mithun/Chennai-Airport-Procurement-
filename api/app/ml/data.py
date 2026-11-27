"""Dataset builders. Read-only; use hidden truth columns ONLY to build supervised labels (documented in docs/DATA_ML.md)."""
import bisect
import numpy as np
from ..gen.bootstrap import REGIONS

COLS = ["op1", "op2", "op3"] + [f"s{i}" for i in range(1, 15)]
MODES = ["air", "sea", "road"]


def engine_arrays(conn):
    out = {}
    for e in conn.execute("SELECT id,fail_cycle FROM engines").fetchall():
        rows = conn.execute(f"SELECT cycle,day,{','.join(COLS)} FROM sensor_readings WHERE engine_id=? ORDER BY cycle", (e["id"],)).fetchall()
        if rows:
            out[e["id"]] = {"fail": e["fail_cycle"], "arr": np.array([tuple(r) for r in rows], float)}  # col0 cycle, col1 day, 2: features
    return out


def rul_windows(eng, ids, window=30, cap=125):
    X, y, meta = [], [], []
    for i in ids:
        a = eng[i]["arr"]
        for t in range(window - 1, len(a)):
            X.append(a[t - window + 1: t + 1, 2:])
            y.append(max(0, min(eng[i]["fail"] - a[t, 0], cap)))
            meta.append((i, int(a[t, 0]), int(a[t, 1])))
    return np.array(X, np.float32), np.array(y, np.float32), meta


def lead_rows(conn):
    """One row per shipment (delivered or in transit), ordered by dispatch day, with time-safe supplier history features."""
    q = """SELECT p.id po,p.created_day day,p.supplier_id sid,p.part_id pid,p.engine_id eid,p.qty,p.unit_price price,pa.criticality crit,
                  s.promised_day-s.dispatch_day promised,s.mode,su.region,su.tier,r.lead_days lead,r.delay_cause cause,r.received_day rday
           FROM pos p JOIN shipments s ON s.po_id=p.id JOIN suppliers su ON su.id=p.supplier_id JOIN parts pa ON pa.id=p.part_id
           LEFT JOIN receipts r ON r.po_id=p.id ORDER BY p.created_day,p.id"""
    rows = [dict(r) for r in conn.execute(q).fetchall()]
    hist = {}
    for r in rows:
        if r["lead"] is not None:
            hist.setdefault(r["sid"], []).append((r["rday"], np.log(r["lead"] / max(r["promised"], 1)), float(r["cause"] != "none")))
    pre = {}
    for sid, h in hist.items():
        h.sort()
        days = [x[0] for x in h]
        c = np.cumsum([[x[1], x[1] ** 2, x[2]] for x in h], 0)
        pre[sid] = (days, c)
    allr = [np.log(r["lead"] / max(r["promised"], 1)) for r in rows if r["lead"] is not None]
    g_mean, g_std = (float(np.mean(allr)), float(np.std(allr))) if allr else (0.0, 0.2)
    g_rate = float(np.mean([r["cause"] != "none" for r in rows if r["lead"] is not None])) if allr else 0.1
    k = 3.0
    for r in rows:
        n = 0; sm = sq = dl = 0.0
        if r["sid"] in pre:
            days, c = pre[r["sid"]]
            n = bisect.bisect_right(days, r["day"])
            if n:
                sm, sq, dl = c[n - 1]
        mean = (sm + k * g_mean) / (n + k)
        var = (sq + k * (g_std ** 2 + g_mean ** 2)) / (n + k) - mean ** 2
        r["f_hist"] = [np.log1p(n), mean, float(np.sqrt(max(var, 1e-4))), (dl + k * g_rate) / (n + k)]
    return rows


def lead_matrix(rows):
    X = []
    for r in rows:
        reg = np.zeros(len(REGIONS)); reg[REGIONS.index(r["region"])] = 1
        mode = np.zeros(3); mode[MODES.index(r["mode"])] = 1
        X.append(np.concatenate([reg, mode, [r["tier"], np.log(max(r["promised"], 1)), r["crit"], np.log(r["price"]), r["qty"]], r["f_hist"]]))
    return np.array(X, np.float32)
