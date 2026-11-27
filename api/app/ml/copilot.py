"""Narrow RAG copilot: a learned retriever (hashed dual tower, question <-> fact) + an EXTRACTIVE composer that quotes retrieved facts with citations.
There is no free-text generative decoder: every sentence in an answer is a stored fact, so it cannot invent numbers. Out-of-scope questions are
refused using a similarity threshold calibrated on in-domain validation questions."""
import numpy as np
import torch
import torch.nn as nn
from . import phase6 as p6
from .phase6c import OOD

NULL_TEXT = "unrelated general question outside procurement, aircraft engines, suppliers and parts"
OOD_TRAIN = ["what will the weather be like next week", "give me a recipe for dosa", "who is the best batsman ever", "tell me a story about a dragon", "how do i learn guitar", "what is the meaning of life", "recommend a good book",
             "how far is the moon", "write a song about rain", "which team will win the league", "how to lose weight fast", "what time is it in london", "explain photosynthesis", "suggest a name for my dog", "how do i fix my bicycle",
             "what is the population of india", "tell me about the roman empire", "how do vaccines work", "is it going to rain today", "best places to travel in europe", "how do i bake a cake", "what is bitcoin", "translate good morning into tamil",
             "who painted the mona lisa", "how do i meditate", "what movies are showing tonight", "give me a workout plan", "how do airplanes fly in general", "help me write a love letter", "what is the tallest building", "how to play chess",
             "tell me something funny", "what should i eat for lunch", "latest celebrity news", "how do i change a tyre", "what is machine learning", "explain the stock market", "who invented the telephone", "how many days in a leap year", "sing me a lullaby"]
GLOSSARY = [
    "The Gap is the order trigger: days between the failure horizon (remaining useful life) and the arrival horizon (learned lead time).",
    "Failure horizon: how many days until an engine part is expected to reach the end of its life, from the remaining-useful-life model with an 80% band.",
    "Arrival horizon: how many days a part will really take to arrive, from the learned lead-time distribution rather than the promised date.",
    "Order now means the quantile of the gap distribution at the critical ratio set by AOG cost and holding cost says waiting longer risks an aircraft on ground.",
    "AOG means aircraft on ground: the aircraft cannot fly because a part is missing.",
]
QT = {"supplier": ["how reliable is {k}", "tell me about supplier {k}", "is {k} late often", "what is the lead time of {k}", "{k} defect rate", "show supplier {k}"],
      "part": ["how many {k} are in stock", "stock of part {k}", "tell me about part {k}", "is {k} a rotable", "what family is {k}", "{k} on hand"],
      "engine": ["how much life is left on {k}", "remaining useful life of {k}", "health of engine {k}", "tell me about {k}", "when will {k} fail"],
      "model": ["how good is the {k} model", "{k} model accuracy", "which version of {k} is in production", "metrics for {k}"],
      "gloss": ["what is the gap", "explain the order trigger", "what does aog mean", "what is the failure horizon", "what is the arrival horizon", "how is the order date chosen"]}


def build_facts(conn):
    """List of {id, kind, key, text} from the live database (observable columns only)."""
    F = []; add = lambda kind, key, text: F.append({"id": len(F), "kind": kind, "key": key, "text": text})
    for i, t in enumerate(GLOSSARY): add("gloss", f"g{i}", t)
    for r in conn.execute("SELECT s.id,s.code,s.region,s.tier,s.base_lead_days, COUNT(r.id) n, COALESCE(AVG(r.lead_days),0) ml FROM suppliers s LEFT JOIN pos p ON p.supplier_id=s.id LEFT JOIN receipts r ON r.po_id=p.id GROUP BY s.id").fetchall():
        add("supplier", r["code"], f"Supplier {r['code']} is in {r['region']}, tier {r['tier']}, quotes about {r['base_lead_days']:.0f} days; {r['n']} receipts with a mean lead time of {r['ml']:.1f} days.")
    for r in conn.execute("SELECT id,part_no,family,criticality,is_rotable,unit_cost FROM parts").fetchall():
        oh = conn.execute("SELECT COALESCE(SUM(qty),0) FROM pos WHERE part_id=? AND status='received'", (r["id"],)).fetchone()[0] + conn.execute(
            "SELECT COALESCE(SUM(CASE kind WHEN 'receive' THEN qty ELSE -qty END),0) FROM inventory_moves WHERE part_id=?", (r["id"],)).fetchone()[0]
        add("part", r["part_no"], f"Part {r['part_no']} is a {r['family']} {'rotable' if r['is_rotable'] else 'consumable'}, criticality {r['criticality']} of 5, unit cost {r['unit_cost']:.0f}; {int(oh)} on hand.")
    for r in conn.execute("SELECT e.serial,e.family,e.cycle,p.payload FROM engines e LEFT JOIN predictions p ON p.id=(SELECT MAX(id) FROM predictions WHERE model='rul' AND entity='engine:'||e.id) WHERE e.status='active'").fetchall():
        import json
        pl = json.loads(r["payload"]) if r["payload"] else None
        add("engine", r["serial"], f"Engine {r['serial']} ({r['family']}) is at cycle {r['cycle']}" + (f" with about {pl['mean']:.0f} cycles of life left (80% band {pl['lo']:.0f} to {pl['hi']:.0f})." if pl else "; no life estimate yet."))
    for r in conn.execute("SELECT name,version,stage,metrics FROM model_registry WHERE stage='production'").fetchall():
        import json
        m = {k: v for k, v in json.loads(r["metrics"]).items() if isinstance(v, (int, float))}; first = ", ".join(f"{k} {v:.3g}" for k, v in list(m.items())[:3])
        add("model", r["name"], f"Model {r['name']} version {r['version']} is in production" + (f"; held-out metrics: {first}." if first else "."))
    return F


def make_pairs(F, rng):
    return [(str(rng.choice(QT[f["kind"]])).format(k=f["key"]), f["id"]) for f in F for _ in range(4) if f["kind"] in QT]


def train_retriever(F, seed=0, epochs=40):
    """Entities split 80/20: test questions name UNSEEN suppliers/parts/engines/models. Scope threshold = 10th percentile of in-domain top-1 scores on validation."""
    rng = np.random.default_rng(seed); torch.manual_seed(seed); null_id = len(F); F = F + [{"id": null_id, "kind": "null", "key": "null", "text": NULL_TEXT}]
    ids = [f["id"] for f in F if f["id"] != null_id]; rng.shuffle(ids); cut = int(len(ids) * 0.8); tr_ids = set(ids[:cut]) | {null_id}; te_ids = [i for i in ids[cut:]]
    P = np.stack([p6.hash_vec(f["text"]) for f in F]).astype(np.float32); pairs = make_pairs(F, rng); trp = [(q, i) for q, i in pairs if i in tr_ids] + [(q, null_id) for q in OOD_TRAIN for _ in range(3)]
    A = np.stack([p6.hash_vec(q) for q, _ in trp]).astype(np.float32); y = np.array([i for _, i in trp]); m = p6.DualEncoder(); opt = torch.optim.Adam(m.parameters(), lr=3e-3, weight_decay=1e-5); Pt = torch.tensor(P)
    trl = sorted(tr_ids); pos = {i: k for k, i in enumerate(trl)}
    for _ in range(epochs):
        perm = rng.permutation(len(A))
        for b in range(0, len(perm), 128):
            s = perm[b:b + 128]; lg = m.ad(torch.tensor(A[s])) @ m.part(Pt[trl]).T / 0.1
            loss = nn.functional.cross_entropy(lg, torch.tensor([pos[int(t)] for t in y[s]])); opt.zero_grad(); loss.backward(); opt.step()
    m.eval()
    tep = [(q, i) for q, i in pairs if i in set(te_ids)]
    with torch.no_grad():
        Z = m.part(Pt).numpy(); S = m.ad(torch.tensor(np.stack([p6.hash_vec(q) for q, _ in tep]))).numpy() @ Z.T; O = m.ad(torch.tensor(np.stack([p6.hash_vec(q) for q in OOD]))).numpy() @ Z.T
    tgt = np.array([i for _, i in tep]); rank = (S > S[np.arange(len(tgt)), tgt][:, None]).sum(1) + 1
    thr = float(np.quantile(S[:, :null_id].max(1), 0.10)); nulls = S[:, null_id]
    S_in = S[:, :null_id]; O_in = O[:, :null_id]; refuse_o = (O.argmax(1) == null_id) | (O_in.max(1) < thr); accept_i = (S.argmax(1) != null_id) & (S_in.max(1) >= thr)
    return m, {"threshold": thr}, {"n_facts": len(F), "n_test_questions": int(len(tgt)), "recall_at_1_unseen": float((rank == 1).mean()), "recall_at_3_unseen": float((rank <= 3).mean()),
                                    "in_scope_accept": float(accept_i.mean()), "ood_reject": float(refuse_o.mean()), "n_ood": len(OOD), "n_ood_train": len(OOD_TRAIN), "note": "generated question templates; unseen entities"}


class Retriever:
    def __init__(self, ck):
        self.m = p6.DualEncoder(); self.m.load_state_dict(ck["state"]); self.m.eval(); self.thr = ck["threshold"]

    def ask(self, question, F, k=3):
        with torch.no_grad():
            Z = self.m.part(torch.tensor(np.stack([p6.hash_vec(f["text"]) for f in F]).astype(np.float32))).numpy(); s = (self.m.ad(torch.tensor(p6.hash_vec(question)[None])).numpy() @ Z.T)[0]
        with torch.no_grad(): sn = float((self.m.ad(torch.tensor(p6.hash_vec(question)[None])).numpy() @ self.m.part(torch.tensor(p6.hash_vec(NULL_TEXT)[None])).numpy().T)[0, 0])
        top = np.argsort(-s)[:k]
        if s[top[0]] < self.thr or sn >= s[top[0]]: return {"in_scope": False, "answer": "I can only answer questions about this app's suppliers, parts, engines, models and the Gap logic.", "citations": [], "top_score": float(s[top[0]]), "null_score": sn}
        cites = [{"n": j + 1, "kind": F[i]["kind"], "key": F[i]["key"], "text": F[i]["text"], "score": float(s[i])} for j, i in enumerate(top) if s[i] >= 0.6 * s[top[0]]]
        return {"in_scope": True, "answer": " ".join(f"{c['text']} [{c['n']}]" for c in cites), "citations": cites, "top_score": float(s[top[0]])}
