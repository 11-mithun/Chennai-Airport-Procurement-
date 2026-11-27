"""Phase 6 training for pages 10-15 (called from train.train_all). Each model is registered with held-out metrics; failures to train are reported, never hidden."""
import json
from pathlib import Path
import numpy as np
import torch
from . import copilot as cp, phase6b as pb, phase6c as pc


def _series(conn, table, key, val):
    rows = conn.execute(f"SELECT {key} k, day, {val} v FROM {table} ORDER BY k, day").fetchall(); by = {}
    for r in rows: by.setdefault(r["k"], []).append(r["v"])
    names = sorted(by); return names, [np.array(by[n], np.float32) for n in names]


def behaviour(conn, lo, hi):
    """Per-supplier behaviour vector for receipts in (lo, hi]: late rate, lead ratio mean/std, defect rate, mode shares, price ratio. Needs >=3 receipts."""
    rows = conn.execute("SELECT p.supplier_id sid, r.lead_days/ (s.promised_day-s.dispatch_day+0.0) ratio, (r.lead_days > CAST(ROUND(0.5 + 1.2*(s.promised_day-s.dispatch_day)) AS INTEGER)) late, s.mode mode, "
                        "p.unit_price/pt.unit_cost pr FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments s ON s.po_id=p.id JOIN parts pt ON pt.id=p.part_id WHERE r.received_day>? AND r.received_day<=?", (lo, hi)).fetchall()
    rep = {}
    for r in conn.execute("SELECT supplier_id sid, COUNT(*) n FROM sdr_reports WHERE day>? AND day<=? GROUP BY supplier_id", (lo, hi)).fetchall(): rep[r["sid"]] = r["n"]
    by = {}
    for r in rows: by.setdefault(r["sid"], []).append(r)
    out = {}
    for sid, rs in by.items():
        if len(rs) < 3: continue
        ra = np.array([x["ratio"] for x in rs]); out[sid] = [np.mean([x["late"] for x in rs]), ra.mean(), ra.std(), rep.get(sid, 0) / len(rs)] + [np.mean([x["mode"] == m for x in rs]) for m in ("air", "sea", "road")] + [np.mean([x["pr"] for x in rs])]
    return out


def ranker_groups(conn, cut):
    sup = {r["id"]: r for r in conn.execute("SELECT id,tier,base_lead_days FROM suppliers").fetchall()}; past = behaviour(conn, -1, cut)
    mx = conn.execute("SELECT MAX(received_day) FROM receipts").fetchone()[0] or cut; fut = behaviour(conn, cut, mx); groups = []
    for pid in [r["id"] for r in conn.execute("SELECT id FROM parts").fetchall()]:
        offers = conn.execute("SELECT supplier_id,unit_price FROM supplier_parts WHERE part_id=?", (pid,)).fetchall(); offers = [o for o in offers if o["supplier_id"] in past and o["supplier_id"] in fut]
        if len(offers) < 3: continue
        mn = min(o["unit_price"] for o in offers); X = np.array([[o["unit_price"] / mn, *past[o["supplier_id"]][:4], sup[o["supplier_id"]]["tier"], sup[o["supplier_id"]]["base_lead_days"]] for o in offers], np.float32)
        util = np.array([o["unit_price"] * (1 + 2 * fut[o["supplier_id"]][0]) for o in offers]); rank = np.argsort(np.argsort(util)); rel = np.clip(3 - rank, 0, 3)
        groups.append((X, rel.astype(int)))
    return groups


def train_rest(conn, w, models_dir, done, _dir, seed, quick, out, today):
    from ..gen.phase6_gen import ensure_ports
    ensure_ports(w, conn, today, seed)
    # ---- commodity + port forecasters (series nets) ----
    names, S = _series(conn, "price_series", "commodity", "price")
    for tag, names_, S_, H in (("commodity_nn", names, S, 14), ("port_nn", *_series(conn, "port_series", "port", "queue_days"), 7)):
        if not S_: continue
        m, met = pb.train_series(S_, H, seed, epochs=80 if quick else 200)
        if m is None: out[tag] = met; continue
        v, d = _dir(models_dir, conn, tag); torch.save({"state": m.state_dict(), "names": names_, "H": H, "n_series": len(S_)}, d / "model.pt"); done(tag, v, d, met, "crps_nn")
    # ---- should-cost / overpayment ----
    fam = {r["family"]: i for i, r in enumerate(conn.execute("SELECT DISTINCT family FROM parts ORDER BY family").fetchall())}
    cs = {n: s for n, s in zip(names, S)}; idx = (np.mean([s / s[0] for s in S], 0) if S else np.ones(1))
    pos = conn.execute("SELECT p.id,p.created_day d,p.qty,p.unit_price,pt.unit_cost,pt.criticality crit,pt.family FROM pos p JOIN parts pt ON pt.id=p.part_id ORDER BY p.created_day,p.id").fetchall()
    rows, y = [], []
    for r in pos:
        i = min(r["d"], len(idx) - 1); j = max(i - 30, 0); rows.append({"unit_cost": r["unit_cost"], "crit": r["crit"], "qty": r["qty"], "family_idx": fam[r["family"]], "commodity": float(idx[i]), "commodity_ret": float(np.log(idx[i] / idx[j]))}); y.append(np.log(r["unit_price"] / r["unit_cost"]))
    res, met = pb.train_shouldcost(rows, np.array(y, np.float32), seed)
    if res:
        m, cal = res; v, d = _dir(models_dir, conn, "should_cost"); m.save_model(str(d / "model.txt")); (d / "calib.json").write_text(json.dumps({**cal, "fam": fam})); torch.save({}, d / "model.pt"); done("should_cost", v, d, met, "mae_log")
    else: out["should_cost"] = met
    # ---- win / award ----
    (m, q), met = pb.train_win(np.random.default_rng(seed + 11), 1500 if quick else 3000, seed)
    v, d = _dir(models_dir, conn, "tender_win"); m.save_model(str(d / "win.txt")); [q[t].save_model(str(d / f"award_{int(t * 100)}.txt")) for t in q]; torch.save({}, d / "model.pt"); done("tender_win", v, d, met, "brier")
    # ---- quote ranker + supplier embeddings ----
    mx = conn.execute("SELECT COALESCE(MAX(received_day),0) FROM receipts").fetchone()[0]; cut = int(mx * 0.7)
    rk, met = pb.train_ranker(ranker_groups(conn, cut), seed)
    if rk is not None:
        v, d = _dir(models_dir, conn, "quote_ranker"); rk.save_model(str(d / "model.txt")); torch.save({}, d / "model.pt"); done("quote_ranker", v, d, met, "ndcg3_lambdarank", lower=False)
    else: out["quote_ranker"] = met
    A, B = behaviour(conn, -1, mx // 2), behaviour(conn, mx // 2, mx); ids = sorted(set(A) & set(B))
    res, met = pb.train_supemb(np.array([A[i] for i in ids], np.float32), np.array([B[i] for i in ids], np.float32), seed, 150 if quick else 300) if len(ids) >= 12 else (None, {"skipped": f"only {len(ids)} suppliers with 3+ receipts in both windows"})
    if res:
        m, nrm = res; full = behaviour(conn, -1, mx); fid = sorted(full); Z = pb.embed_suppliers(m, nrm, np.array([full[i] for i in fid], np.float32))
        v, d = _dir(models_dir, conn, "supplier_embedding"); torch.save({"state": m.state_dict(), "mu": nrm["mu"].tolist(), "sd": nrm["sd"].tolist(), "ids": fid, "Z": Z.tolist()}, d / "model.pt"); done("supplier_embedding", v, d, met, "id_top1", lower=False)
    else: out["supplier_embedding"] = met
    # ---- customs ----
    rc = conn.execute("SELECT s.mode, su.region, r.received_day d, r.lead_days-(s.promised_day-s.dispatch_day) extra, (r.delay_cause='customs') cf FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments s ON s.po_id=p.id JOIN suppliers su ON su.id=p.supplier_id ORDER BY r.received_day,r.id").fetchall()
    cust, met = pb.customs_check([(r["mode"], r["region"], r["d"], float(r["extra"]), int(r["cf"])) for r in rc]) if len(rc) > 60 else ({}, {"skipped": "too few receipts"})
    if cust:
        v, d = _dir(models_dir, conn, "customs_model"); torch.save({"modes": {k: {a: float(b) for a, b in x.items()} for k, x in cust.items()}}, d / "model.pt"); done("customs_model", v, d, met, "brier_mode")
    # ---- RFQ tagger, OCR, suspect detector ----
    pns = [r["part_no"] for r in conn.execute("SELECT part_no FROM parts").fetchall()]; mfrs = [r["code"] for r in conn.execute("SELECT code FROM suppliers").fetchall()]
    m, met = pc.train_tagger(pns, seed, epochs=3 if quick else 6, n=200 if quick else 500)
    v, d = _dir(models_dir, conn, "rfq_tagger"); torch.save({"state": m.state_dict()}, d / "model.pt"); done("rfq_tagger", v, d, met, "f1_unseen_templates", lower=False)
    m, met = pc.train_ocr(pns, mfrs, seed, steps=2500)
    v, d = _dir(models_dir, conn, "cert_ocr"); torch.save({"state": m.state_dict()}, d / "model.pt"); done("cert_ocr", v, d, met, "cer")
    recs = [(r["part_no"], r["code"], r["d"]) for r in conn.execute("SELECT pt.part_no, su.code, rc.received_day d FROM receipts rc JOIN pos p ON p.id=rc.po_id JOIN parts pt ON pt.id=p.part_id JOIN suppliers su ON su.id=p.supplier_id").fetchall()]
    if len(recs) >= 20:
        m, met = pc.train_suspect(recs, seed); v, d = _dir(models_dir, conn, "suspect_detector"); m.save_model(str(d / "model.txt")); torch.save({}, d / "model.pt"); done("suspect_detector", v, d, met, "auc", lower=False)
    # ---- copilot retriever ----
    F = cp.build_facts(conn)
    m, cal, met = cp.train_retriever(F, seed, epochs=20 if quick else 40)
    v, d = _dir(models_dir, conn, "copilot_retriever"); torch.save({"state": m.state_dict(), **cal}, d / "model.pt"); done("copilot_retriever", v, d, met, "recall_at_3_unseen", lower=False)
