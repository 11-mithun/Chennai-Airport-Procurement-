"""Scores suppliers with the federated global model (mean predicted late-probability over each supplier's latest 40 delivered shipments)."""
import numpy as np
from . import data as D, phase8 as p8


def supplier_scores(conn, art):
    rows = [r for r in D.lead_rows(conn) if r["lead"] is not None]
    if not rows: return []
    X = (D.lead_matrix(rows).astype(np.float64) - np.array(art["mu"])) / np.array(art["sd"]); p = p8._sigmoid(np.c_[np.ones(len(X)), X] @ np.array(art["w"])); by = {}
    for r, v in zip(rows, p): by.setdefault(r["sid"], []).append(v)
    code = {r["id"]: r["code"] for r in conn.execute("SELECT id,code FROM suppliers").fetchall()}
    out = [{"supplier_id": s, "code": code.get(s, str(s)), "federated_late_prob": float(np.mean(v[-40:])), "n": len(v)} for s, v in by.items() if len(v) >= 5]
    return sorted(out, key=lambda r: -r["federated_late_prob"])[:15]
