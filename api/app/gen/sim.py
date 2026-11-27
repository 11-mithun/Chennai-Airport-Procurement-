"""World simulator: fits generators, seeds + backfills history, then ticks 1 virtual day per tick.
All DB writes go through the single Writer; each tick emits one 'sim.tick' event (source=generator)."""
import threading
import numpy as np
from pathlib import Path
from ..events import append_event
from . import bootstrap, cmapss
from .ledger_gen import LedgerGenerator
from .sensor_gen import SensorGenerator
from .text_gen import LABELS, make_report
import json

FAMILIES = ["turbine blade", "HPT vane", "fuel nozzle", "bearing assembly", "actuator", "starter generator", "FADEC unit", "heat exchanger", "fuel pump", "igniter"]
SCOLS = ",".join(f"s{i}" for i in range(1, 15))
SQ = ",".join("?" * 14)


class Simulator:
    def __init__(self, writer, hub, db_path: str, seed: int = 7, public_dir: Path | None = None, n_engines=12, n_suppliers=60, n_parts=40, po_rate=3.0, rep_rate=6.0):
        self.w, self.hub, self.db_path, self.seed = writer, hub, db_path, seed
        self.public_dir = public_dir
        self.n_engines, self.n_suppliers, self.n_parts, self.po_rate, self.rep_rate = n_engines, n_suppliers, n_parts, po_rate, rep_rate
        self.fam: dict[int, str] = {}
        self.rng = np.random.default_rng(seed)
        self.states: dict[int, object] = {}
        self.sups: dict[int, dict] = {}
        self.day = 0
        self.corpus = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.ready = False
        self.urng = np.random.default_rng(seed + 99)  # separate stream for user-placed POs (no lock sharing with tick)

    # ---- fit + seed -------------------------------------------------------------------------------
    def prepare(self):
        rng = np.random.default_rng(self.seed + 1)
        f = cmapss.find_public(self.public_dir) if self.public_dir else None
        units, name = (cmapss.load_units(f), f"cmapss:{f.name}") if f else bootstrap.sensor_corpus(rng)
        self.sg = SensorGenerator().fit(units, self.seed)
        tbl, tname = bootstrap.supplier_table(rng)
        series, pname = bootstrap.price_corpus(rng)
        self.lg = LedgerGenerator().fit_suppliers(tbl, self.seed).fit_prices(series)
        self.lp = {k: v[3] for k, v in self.lg.ou.items()}
        self.corpus = {"sensor": name, "suppliers": tname, "prices": pname}
        self.w.submit(lambda c: c.execute("INSERT OR REPLACE INTO runtime_state(key,value) VALUES ('corpus',?)", (str(self.corpus),)))

    def seed_world(self, backfill_days: int = 400):
        rng = self.rng
        if self.w.submit(lambda c: c.execute("SELECT COUNT(*) FROM suppliers").fetchone()[0]) > 0:
            self._rebuild_state()
            return
        def _base(c):
            for i in range(self.n_parts):
                crit = int(rng.choice([1, 2, 3, 4, 5], p=[.1, .2, .3, .25, .15]))
                cost = float(np.exp(rng.normal(6.5 + 0.7 * crit, 0.8)))
                rot = int(rng.random() < 0.15 * crit)
                c.execute("INSERT INTO parts(part_no,family,criticality,unit_cost,is_rotable,shelf_life_days) VALUES (?,?,?,?,?,?)",
                          (f"PN-{i+1:04d}", FAMILIES[i % len(FAMILIES)], crit, cost, rot, None if rot else int(rng.choice([365, 730, 1825]))))
            for i in range(self.n_suppliers):
                s = self.lg.sample_supplier(rng)
                s["gen_defect_p"] = float(rng.beta(1.5, 18)); s["gen_mode_mix"] = [float(x) for x in rng.dirichlet(np.ones(len(LABELS)) * 0.8)]
                cur = c.execute("INSERT INTO suppliers(code,region,tier,base_lead_days,gen_sigma,gen_delay_p,gen_delay_scale,gen_defect_p,gen_mode_mix) VALUES (?,?,?,?,?,?,?,?,?)",
                                (f"SUP-{i+1:04d}", s["region"], s["tier"], s["base_lead_days"], s["gen_sigma"], s["gen_delay_p"], s["gen_delay_scale"], s["gen_defect_p"], json.dumps(s["gen_mode_mix"])))
                s["id"] = cur.lastrowid
                self.sups[s["id"]] = s
            deg = {k: 0 for k in self.sups}
            for sd in self.sups.values():  # sub-tier dependency graph: preferential attachment + regional affinity
                if sd["tier"] == 1:
                    continue
                pool = [p for p in self.sups.values() if p["tier"] == sd["tier"] - 1]
                if not pool:
                    continue
                w = np.array([np.exp(2.0 * (p["region"] == sd["region"])) * (1 + deg[p["id"]]) for p in pool]); w /= w.sum()
                for j in rng.choice(len(pool), size=min(int(rng.integers(2, 6)), len(pool)), replace=False, p=w):
                    pid = pool[int(j)]["id"]; deg[pid] += 1
                    c.execute("INSERT INTO supplier_links VALUES (?,?,?)", (pid, sd["id"], int(rng.random() < 0.7)))
            self.fam = {r[0]: r[1] for r in c.execute("SELECT id,family FROM parts").fetchall()}
            pids = [r[0] for r in c.execute("SELECT id FROM parts").fetchall()]
            costs = {r[0]: r[1] for r in c.execute("SELECT id,unit_cost FROM parts").fetchall()}
            for sid in self.sups:
                for pid in rng.choice(pids, size=int(rng.integers(5, 14)), replace=False):
                    c.execute("INSERT INTO supplier_parts VALUES (?,?,?)", (sid, int(pid), float(costs[int(pid)] * np.exp(rng.normal(0, 0.12)))))
            for name, lp in self.lp.items():
                c.execute("INSERT INTO price_series VALUES (?,?,?,'generated')", (name, 0, float(np.exp(lp))))
        self.w.submit(_base)
        for _ in range(self.n_engines):
            self._new_engine(age=int(rng.integers(0, 150)))
        for _ in range(backfill_days):
            self.tick(emit=False)

    def _rebuild_state(self):
        rows = self.w.submit(lambda c: c.execute("SELECT * FROM suppliers").fetchall())
        self.sups = {r["id"]: dict(r) for r in rows}
        for sd in self.sups.values():
            sd["gen_mode_mix"] = json.loads(sd["gen_mode_mix"])
        self.fam = {r[0]: r[1] for r in self.w.submit(lambda c: c.execute("SELECT id,family FROM parts").fetchall())}
        self.day = int(self.w.submit(lambda c: c.execute("SELECT COALESCE(MAX(day),0) FROM price_series").fetchone()[0]))
        # restore the serial counter so engines created after a restart do not collide with existing ESN-xxxxxx serials
        self.eng_n = int(self.w.submit(lambda c: c.execute("SELECT COALESCE(MAX(CAST(SUBSTR(serial, 5) AS INTEGER)), 100000) FROM engines").fetchone()[0])) - 100000
        for r in self.w.submit(lambda c: c.execute("SELECT id,cycle,fail_cycle FROM engines WHERE status='active'").fetchall()):
            st = self.sg.new_engine(self.rng); st.T = r["fail_cycle"]
            self.states[r["id"]] = st

    def _new_engine(self, age=0):
        st = self.sg.new_engine(self.rng)
        st.T = max(st.T, age + 5)
        self.eng_n = getattr(self, "eng_n", 0) + 1
        serial = f"ESN-{100000 + self.eng_n}"
        fam = FAMILIES[int(self.rng.integers(0, len(FAMILIES)))]
        eid = self.w.submit(lambda c: c.execute("INSERT INTO engines(serial,family,start_day,cycle,fail_cycle) VALUES (?,?,?,?,?)",
                                                (serial, fam, self.day - age, 0, st.T)).lastrowid)
        self.states[eid] = st
        rows = []
        for cyc in range(1, age + 1):  # backfill this engine's history in one transaction
            self._sensor_row(eid, st, cyc, self.day - age + cyc, bulk=rows)
        if rows:
            self.w.submit(lambda c: (c.executemany(f"INSERT INTO sensor_readings(engine_id,cycle,day,op1,op2,op3,{SCOLS}) VALUES (?,?,?,?,?,?,{SQ})", rows),
                                     c.execute("UPDATE engines SET cycle=? WHERE id=?", (age, eid))))
        return eid

    def _sensor_row(self, eid, st, cyc, day, bulk):
        ops, s = self.sg.step(st, cyc, self.rng)
        row = (eid, cyc, day, *map(float, ops), *map(float, s))
        if bulk is not None:
            bulk.append(row)
        else:
            self.w.submit(lambda c: (c.execute(f"INSERT INTO sensor_readings(engine_id,cycle,day,op1,op2,op3,{SCOLS}) VALUES (?,?,?,?,?,?,{SQ})", row),
                                     c.execute("UPDATE engines SET cycle=? WHERE id=?", (cyc, eid))))

    def place_user_po(self, c, part_id, supplier_id, qty, engine_id, price):
        """Run INSIDE the writer thread. A user PO enters the same world: the generator draws its (hidden) delivery outcome."""
        sup = self.sups[supplier_id]
        day = int(c.execute("SELECT COALESCE(MAX(day),0) FROM price_series").fetchone()[0])
        po = c.execute("INSERT INTO pos(part_id,supplier_id,engine_id,qty,unit_price,created_day,origin) VALUES (?,?,?,?,?,?,'user')",
                       (part_id, supplier_id, engine_id, qty, price, day)).lastrowid
        lead, cause = self.lg.lead_time(sup, self.urng)
        mode = "road" if sup["region"] in ("Chennai metro", "Sriperumbudur-Oragadam", "Hosur belt") else "air"
        c.execute("INSERT INTO shipments(po_id,mode,dispatch_day,promised_day,gen_actual_day,gen_cause) VALUES (?,?,?,?,?,?)",
                  (po, mode, day, day + int(round(sup["base_lead_days"])), day + lead, cause))
        return po

    # ---- one virtual day --------------------------------------------------------------------------
    def tick(self, emit: bool = True) -> dict:
        with self._lock:
            rng = self.rng
            self.day += 1
            sens_rows, upd, removed = [], [], []
            cycles = {r["id"]: r["cycle"] for r in self.w.submit(lambda c: c.execute("SELECT id,cycle FROM engines WHERE status='active'").fetchall())}
            for eid, st in list(self.states.items()):
                cyc = cycles.get(eid, 0) + 1
                self._sensor_row(eid, st, cyc, self.day, sens_rows)
                upd.append((cyc, eid))
                if cyc >= st.T:
                    removed.append(eid)
            n_po = int(rng.poisson(self.po_rate))
            price_rows = []
            for name in self.lp:
                self.lp[name] = self.lg.price_step(name, self.lp[name], rng)
                price_rows.append((name, self.day, float(np.exp(self.lp[name]))))
            day = self.day

            def _write(c):
                c.executemany(f"INSERT INTO sensor_readings(engine_id,cycle,day,op1,op2,op3,{SCOLS}) VALUES (?,?,?,?,?,?,{SQ})", sens_rows)
                c.executemany("UPDATE engines SET cycle=? WHERE id=?", upd)
                for e in removed:
                    c.execute("UPDATE engines SET status='removed' WHERE id=?", (e,))
                c.executemany("INSERT OR REPLACE INTO price_series VALUES (?,?,?,'generated')", price_rows)
                sp = c.execute("SELECT supplier_id,part_id,unit_price FROM supplier_parts").fetchall()
                eng = [r[0] for r in c.execute("SELECT id FROM engines WHERE status='active'").fetchall()]
                made = 0
                for _ in range(n_po):
                    r = sp[int(rng.integers(0, len(sp)))]
                    sup = self.sups[r["supplier_id"]]
                    qty = int(rng.integers(1, 6))
                    po = c.execute("INSERT INTO pos(part_id,supplier_id,engine_id,qty,unit_price,created_day) VALUES (?,?,?,?,?,?)",
                                   (r["part_id"], r["supplier_id"], int(rng.choice(eng)) if eng and rng.random() < .6 else None, qty, r["unit_price"], day)).lastrowid
                    lead, cause = self.lg.lead_time(sup, rng)
                    mode = "road" if sup["region"] in ("Chennai metro", "Sriperumbudur-Oragadam", "Hosur belt") else ("air" if rng.random() < .55 else "sea")
                    c.execute("INSERT INTO shipments(po_id,mode,dispatch_day,promised_day,gen_actual_day,gen_cause) VALUES (?,?,?,?,?,?)",
                              (po, mode, day, day + int(round(sup["base_lead_days"])), day + lead, cause))
                    made += 1
                ids = list(self.sups)
                pw = np.array([self.sups[i]["gen_defect_p"] for i in ids]); pw = pw / pw.sum()
                for _ in range(int(rng.poisson(self.rep_rate))):
                    sid = ids[int(rng.choice(len(ids), p=pw))]
                    parts_of = [r[1] for r in sp if r[0] == sid]
                    if not parts_of:
                        continue
                    pid = int(rng.choice(parts_of))
                    lab = LABELS[int(rng.choice(len(LABELS), p=self.sups[sid]["gen_mode_mix"]))]
                    c.execute("INSERT INTO sdr_reports(day,supplier_id,part_id,text,gen_label) VALUES (?,?,?,?,?)",
                              (day, sid, pid, make_report(lab, self.fam[pid], rng), lab))
                due = c.execute("SELECT po_id,dispatch_day,gen_actual_day,gen_cause FROM shipments WHERE status='in_transit' AND gen_actual_day<=?", (day,)).fetchall()
                for d in due:
                    c.execute("INSERT INTO receipts(po_id,received_day,lead_days,delay_cause) VALUES (?,?,?,?)", (d[0], day, day - d[1], d[3]))
                    c.execute("UPDATE shipments SET status='delivered' WHERE po_id=?", (d[0],))
                    c.execute("UPDATE pos SET status='received' WHERE id=?", (d[0],))
                return made, len(due)

            made, delivered = self.w.submit(_write)
            for e in removed:
                self.states.pop(e, None)
                self._new_engine(0)
            out = {"day": self.day, "sensor_rows": len(sens_rows), "pos_created": made, "delivered": delivered, "engines_removed": len(removed)}
        if emit:
            append_event(self.w, self.hub, "sim.tick", "generator", "generator", "world", out)
        return out

    # ---- lifecycle --------------------------------------------------------------------------------
    def start(self, speed: int, run_thread: bool = True):
        def _run():
            self.prepare(); self.seed_world(); self.ready = True
            append_event(self.w, self.hub, "sim.ready", "generator", "generator", "world", {"corpus": self.corpus, "day": self.day})
            while run_thread and not self._stop.wait(2.0 / speed):
                self.tick()
        if run_thread:
            self._thread = threading.Thread(target=_run, name="sim", daemon=True); self._thread.start()
        else:
            _run()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(5)
