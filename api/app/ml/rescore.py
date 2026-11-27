"""Live rescoring: on every world tick / user action, re-run production models and write predictions + the Order-Now queue.
Outputs are written as source='model' events so every page updates over SSE. No hand-set thresholds: supplier choice uses the
learned lead-time distribution (expected cost); timing uses the learned quantile trigger net with the user's cost preference."""
import json
import threading
import numpy as np
from ..db import connect
from ..events import append_event
from . import data as D, reliability as rel
from .score import Scorer

TRIGGERS = {"sim.tick", "sim.ready", "order.decided", "receipt.logged", "costpref.set", "model.stage_changed", "model.train_finished"}
LOCAL = ("Chennai metro", "Sriperumbudur-Oragadam", "Hosur belt")


def hist_features(conn):
    """Time-safe supplier history features (same shrinkage as ml/data.lead_rows) using receipts to date."""
    rows = conn.execute("""SELECT p.supplier_id sid, r.lead_days lead, s.promised_day-s.dispatch_day promised, r.delay_cause cause
                           FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments s ON s.po_id=p.id""").fetchall()
    allr = [np.log(r["lead"] / max(r["promised"], 1)) for r in rows]
    gm, gs = (float(np.mean(allr)), float(np.std(allr))) if allr else (0.0, 0.2)
    gr = float(np.mean([r["cause"] != "none" for r in rows])) if rows else 0.1
    by = {}
    for r in rows:
        by.setdefault(r["sid"], []).append((np.log(r["lead"] / max(r["promised"], 1)), float(r["cause"] != "none")))
    k = 3.0; out = {}
    def f(h):
        n = len(h); sm = sum(x[0] for x in h); sq = sum(x[0] ** 2 for x in h); dl = sum(x[1] for x in h)
        mean = (sm + k * gm) / (n + k); var = (sq + k * (gs ** 2 + gm ** 2)) / (n + k) - mean ** 2
        return [float(np.log1p(n)), float(mean), float(np.sqrt(max(var, 1e-4))), float((dl + k * gr) / (n + k))]
    return {sid: f(h) for sid, h in by.items()}, f([])


def cost_pref(conn):
    r = conn.execute("SELECT value FROM runtime_state WHERE key='cost_pref'").fetchone()
    v = json.loads(r[0]) if r else {}
    return float(v.get("c_aog", 50000.0)), float(v.get("c_hold", 100.0))


def current_day(conn):
    return int(conn.execute("SELECT COALESCE(MAX(day),0) FROM price_series").fetchone()[0])


class Rescorer:
    def __init__(self, app):
        self.app, self.w, self.hub, self.path = app, app.extensions["writer"], app.extensions["hub"], app.config["DB_PATH"]
        self._lock = threading.Lock(); self._stop = threading.Event(); self._t = None; self.last = None

    def run(self):
        with self._lock:
            conn = connect(self.path)
            try:
                return self._run(conn)
            finally:
                conn.close()

    def _run(self, conn):
        sc = Scorer(conn)
        if not all(sc.has(n) for n in ("rul", "leadtime_mdn", "trigger_gap")):
            return {"skipped": "no production models"}
        day = current_day(conn)
        eng = conn.execute("SELECT id,family,cycle FROM engines WHERE status='active'").fetchall()
        W, ids = [], []
        for e in eng:
            a = conn.execute(f"SELECT {','.join(D.COLS)} FROM sensor_readings WHERE engine_id=? ORDER BY cycle DESC LIMIT 30", (e["id"],)).fetchall()
            if len(a) == 30:
                W.append(np.array([tuple(r) for r in a][::-1], np.float32)); ids.append(e)
        if not ids:
            return {"skipped": "no engines with 30 cycles"}
        R = sc.rul(np.array(W))
        health = {}
        if sc.has("health_suite"):
            for e in ids:
                full = conn.execute(f"SELECT {','.join(D.COLS)} FROM sensor_readings WHERE engine_id=? ORDER BY cycle", (e["id"],)).fetchall()
                try:
                    health[e["id"]] = sc.health(np.array([tuple(r) for r in full], np.float64))
                except Exception:  # noqa: BLE001 - a bad window must not stop the rescoring loop
                    health[e["id"]] = None
        hist, hdef = hist_features(conn); post, meta = rel.posterior(conn); rdef = rel.default(meta["global_rate"])
        c_aog, c_hold = cost_pref(conn)
        parts = {p["id"]: dict(p) for p in conn.execute("SELECT * FROM parts").fetchall()}
        sup = {s["id"]: dict(s) for s in conn.execute("SELECT id,region,tier,base_lead_days FROM suppliers").fetchall()}
        offers = {}
        for r in conn.execute("SELECT supplier_id,part_id,unit_price FROM supplier_parts").fetchall():
            offers.setdefault(r["part_id"], []).append((r["supplier_id"], r["unit_price"]))
        pred_rows, cand = [], []
        for i, e in enumerate(ids):
            pred_rows.append(("rul", f"engine:{e['id']}", day, json.dumps({"mean": float(R["mean"][i]), "std": float(R["std"][i]), "lo": float(R["lo"][i]), "hi": float(R["hi"][i]), "cycle": e["cycle"]})))
            if health.get(e["id"]):
                pred_rows.append(("health", f"engine:{e['id']}", day, json.dumps({**health[e["id"]], "cycle": e["cycle"]})))
            for pid, p in parts.items():
                if p["family"] != e["family"] or pid not in offers:
                    continue
                for sid, price in offers[pid]:
                    cand.append((i, e["id"], pid, sid, price))
        if not cand:
            return {"skipped": "no candidates"}
        rows = []
        for (_i, _eid, pid, sid, price) in cand:
            s = sup[sid]
            rows.append({"region": s["region"], "mode": "road" if s["region"] in LOCAL else "air", "tier": s["tier"], "promised": max(1, round(s["base_lead_days"])),
                         "crit": parts[pid]["criticality"], "price": price, "qty": 1, "f_hist": hist.get(sid, hdef)})
        X = D.lead_matrix(rows)
        lq = sc.lead_quantiles(X)
        # Supplier choice = minimum expected cost under the LEARNED lead-time distribution (price + c_aog * P(lead > remaining life)).
        # Reliability posterior is not used for ranking unless it passed validation (meta['informative']); see docs/MODEL_REPORT.md.
        best = {}
        for k, (i, eid, pid, sid, price) in enumerate(cand):
            p_late = 1.0 - float(np.interp(R["mean"][i], [0.0, lq[k, 0], lq[k, 1], lq[k, 2], lq[k, 2] * 1.5 + 1.0], [0.0, 0.1, 0.5, 0.9, 0.995]))
            cost = price + c_aog * min(max(p_late, 0.0), 1.0)
            if meta.get("informative"):
                cost *= 1.0 + (1.0 - post.get(sid, rdef)["mean"])
            if (i, pid) not in best or cost < best[(i, pid)][0]:
                best[(i, pid)] = (cost, k)
        keep = sorted(v[1] for v in best.values())
        cand = [cand[k] for k in keep]; rows = [rows[k] for k in keep]; X = X[keep]; lq = lq[keep]
        from . import trigger as trg
        ii = np.array([c[0] for c in cand])
        F = trg.features(R["mean"][ii], R["std"][ii], lq, [r["crit"] for r in rows], [r["price"] for r in rows], [1] * len(rows))
        rec = sc.recommend(F, c_aog, c_hold)
        out = []
        for k, (i, eid, pid, sid, _price) in enumerate(cand):
            rl = post.get(sid, rdef)
            out.append((eid, pid, sid, day, float(R["mean"][i]), float(R["lo"][i]), float(R["hi"][i]), float(lq[k, 0]), float(lq[k, 1]), float(lq[k, 2]),
                        rl["mean"], int(rec["wait_days"][k]), float(rec["gap_quantile_days"][k]), float(rec["p_aog_if_order_now"][k]), float(rec["tau"])))

        def _write(c):
            c.executemany("INSERT INTO predictions(model,entity,day,payload) VALUES (?,?,?,?)", pred_rows)
            c.execute("DELETE FROM predictions WHERE day < ?", (day - 120,))
            for o in out:
                c.execute("""INSERT INTO order_recs(engine_id,part_id,supplier_id,day,rul_mean,rul_lo,rul_hi,lead_p10,lead_p50,lead_p90,reliability,wait_days,gap_quantile_days,p_aog_now,tau)
                             VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                             ON CONFLICT(engine_id,part_id) DO UPDATE SET supplier_id=excluded.supplier_id, day=excluded.day, rul_mean=excluded.rul_mean, rul_lo=excluded.rul_lo,
                               rul_hi=excluded.rul_hi, lead_p10=excluded.lead_p10, lead_p50=excluded.lead_p50, lead_p90=excluded.lead_p90, reliability=excluded.reliability,
                               wait_days=excluded.wait_days, gap_quantile_days=excluded.gap_quantile_days, p_aog_now=excluded.p_aog_now, tau=excluded.tau
                             WHERE order_recs.status IN ('pending','deferred')""", o)
        self.w.submit(_write)
        pn = np.array([o[13] for o in out])
        summ = {"day": day, "engines": len(ids), "recs": len(out), "risk_index": float(100 * pn.mean()), "tau": float(rec["tau"])}
        append_event(self.w, self.hub, "model.rescored", "rescorer", "model", "world", summ)
        self.last = summ
        return summ

    def start(self):
        if self._t:
            return
        def loop():
            for chunk in self.hub.stream(heartbeat=5.0):
                if self._stop.is_set():
                    break
                if not chunk.startswith("data: "):
                    continue
                try:
                    ev = json.loads(chunk[6:])
                except ValueError:
                    continue
                if ev.get("source") == "model" or ev.get("type") not in TRIGGERS:
                    continue
                try:
                    self.run()
                except Exception as exc:  # noqa: BLE001 - keep the loop alive; surface as an event
                    append_event(self.w, self.hub, "model.rescore_error", "rescorer", "model", "world", {"error": str(exc)[:200]})
        self._t = threading.Thread(target=loop, name="rescorer", daemon=True); self._t.start()

    def stop(self):
        self._stop.set()
