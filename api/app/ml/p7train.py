"""Phase 7 training hook: offline RL reorder policy and rotable transfer. Called from train.train_all."""
import numpy as np
import torch
from . import phase6 as p6, phase7 as p7


def rl_params(conn, c_aog):
    parts = conn.execute("SELECT id,criticality,unit_cost FROM parts ORDER BY id").fetchall(); today = conn.execute("SELECT COALESCE(MAX(created_day),0) FROM pos").fetchone()[0]; weeks = max(today / 7.0, 1.0)
    tot = {r["part_id"]: r["q"] for r in conn.execute("SELECT part_id, SUM(qty) q FROM pos GROUP BY part_id").fetchall()}
    leads = {}
    for r in conn.execute("SELECT p.part_id, r.lead_days FROM receipts r JOIN pos p ON p.id=r.po_id").fetchall(): leads.setdefault(r["part_id"], []).append(max(r["lead_days"], 1) / 7.0)
    allv = np.log(np.concatenate([np.array(v) for v in leads.values()])) if leads else np.log([2.0]); gm, gs = float(allv.mean()), float(allv.std() + 0.05)
    ids, lam, mu, sig, crit, ch, cs, co = [], [], [], [], [], [], [], []
    for p in parts:
        v = leads.get(p["id"], []); l = np.log(np.array(v)) if len(v) >= 5 else None
        ids.append(p["id"]); lam.append(max(tot.get(p["id"], 0) / weeks, 0.05)); mu.append(float(l.mean()) if l is not None else gm); sig.append(float(l.std() + 0.05) if l is not None else gs)
        crit.append(p["criticality"]); ch.append(0.01 * p["unit_cost"] / c_aog); cs.append(7.0 * p["criticality"] / 5.0); co.append(0.002)
    return ids, tuple(np.array(x, float) for x in (lam, mu, sig, crit, ch, cs, co))


def weekly(conn, sql, key, weeks):
    S = {}
    for r in conn.execute(sql).fetchall(): S.setdefault(r[key], np.zeros(weeks, np.float32))[min(r["d"] // 7, weeks - 1)] += r["n"]
    return S


def train_p7(conn, w, models_dir, done, _dir, seed, quick, out, today):
    from ..gen.phase6_gen import ensure_fx
    from .rescore import cost_pref
    ensure_fx(w, conn, today, seed); c_aog, _h = cost_pref(conn)
    ids, params = rl_params(conn, c_aog); q, met = p7.train_rl(params, seed, n_traj=8 if quick else 16, iters=8 if quick else 12, quick=quick)
    if q is not None:
        v, d = _dir(models_dir, conn, "offline_rl"); torch.save({"state": q.state_dict()}, d / "model.pt"); done("offline_rl", v, d, met, "rl_minus_tuned", lower=False)
    else: out["offline_rl"] = met
    weeks = today // 7 + 1; rot = {r["id"]: r for r in conn.execute("SELECT id,criticality FROM parts WHERE is_rotable=1").fetchall()}; con = {r["id"]: r for r in conn.execute("SELECT id,criticality FROM parts WHERE is_rotable=0").fetchall()}
    sp = weekly(conn, "SELECT part_id, created_day d, qty n FROM pos", "part_id", weeks); sr = weekly(conn, "SELECT part_id, removed_day d, 1 n FROM rotable_repairs", "part_id", weeks)
    src_ids = [i for i in con if i in sp]; tgt_ids = [i for i in rot if i in sr]
    if len(src_ids) >= 5 and len(tgt_ids) >= 3:
        stat = lambda ids_, P: np.array([[P[i]["criticality"] / 5.0, float(i in rot)] for i in ids_], np.float32)
        m, met = p7.transfer_demand([sp[i] for i in src_ids], stat(src_ids, con), [sr[i] for i in tgt_ids], stat(tgt_ids, rot), seed)
        if m is not None:
            v, d = _dir(models_dir, conn, "rotable_transfer"); torch.save({"state": m.state_dict(), "ids": tgt_ids}, d / "model.pt"); done("rotable_transfer", v, d, met, "pdev_finetuned")
        else: out["rotable_transfer"] = met
    else: out["rotable_transfer"] = {"skipped": f"{len(src_ids)} consumable and {len(tgt_ids)} rotable series"}
