"""Scoring service: loads PRODUCTION models from the registry (weights_only torch loads) and exposes predict functions."""
from pathlib import Path
import numpy as np
import torch
import lightgbm as lgb
import sentencepiece as spm
from ..gen.text_gen import LABELS
from . import graph as gm, leadtime as ltm, phase8 as p8, registry as reg, rul as rulm, text as tm, trigger as trg


def _load(path):
    return torch.load(Path(path) / "model.pt", weights_only=True)


class Scorer:
    def __init__(self, conn):
        self.conn = conn; self.m = {}
        for name in ("rul", "leadtime_mdn", "supplier_ontime", "trigger_gap", "link_sage", "sdr_classifier", "health_suite", "ad_encoder", "demand_nn"):
            row = reg.production(conn, name)
            if row:
                self.m[name] = row
        self._cache = {}

    def has(self, name):
        return name in self.m

    def _torch(self, name, build):
        if name not in self._cache:
            ck = _load(self.m[name]["path"]); self._cache[name] = (build(ck), ck)
        return self._cache[name]

    def rul(self, windows_raw, mc=20):
        """windows_raw: (N, 30, 17) un-normalised sensor windows -> dict(mean, std, lo, hi) in cycles (conformal interval)."""
        m, ck = self._torch("rul", lambda c: _restore(rulm.ARCHS[c["arch"]](c["d"]), c))
        X = ((np.asarray(windows_raw, np.float32) - np.array(ck["mean"], np.float32)) / np.array(ck["std"], np.float32)).astype(np.float32)
        mean, std = rulm.predict(m, X, mc=mc)
        mean = np.clip(mean, 0, rulm.CAP)
        q = ck["conformal"]
        return {"mean": mean, "std": std, "lo": np.maximum(0, mean - q), "hi": np.minimum(rulm.CAP, mean + q)}

    def _raw_lead_q(self, X):
        m, ck = self._torch("leadtime_mdn", lambda c: _restore(ltm.MDN(c["d"]), c))
        return ltm.quantiles(m, {"mu": np.array(ck["mu"], np.float32), "sd": np.array(ck["sd"], np.float32)}, X, (0.1, 0.5, 0.9)), ck

    def _recent_rows(self, n):
        from . import data as D
        rows = sorted([r for r in D.lead_rows(self.conn) if r["lead"] is not None and r.get("rday") is not None], key=lambda r: r["rday"])[-n:]
        return rows, (D.lead_matrix(rows) if rows else None), np.array([r["lead"] for r in rows], np.float32)

    def _recent_calib(self):
        """Adaptive conformal inference (Gibbs & Candes) per transport mode over the latest 300 delivered shipments: the interval width tracks drift online and
        re-fits only when new receipts arrive. Limitation: those receipts were partly seen in training, so the widening is a lower bound."""
        key = self.conn.execute("SELECT COALESCE(MAX(received_day),0) FROM receipts").fetchone()[0]
        if self._cache.get("rc_key") == key: return self._cache.get("rc")
        rows, X, y = self._recent_rows(300); calib = None; trace = None
        if len(rows) >= 60 and "leadtime_mdn" in self.m:
            from .data import MODES
            raw, _ck = self._raw_lead_q(X); calib, flag, tr = p8.aci_by_mode(raw, y, ltm._mode_idx(X), MODES); trace = {"flag": flag, "alpha_t": tr}
        self._cache["rc_key"], self._cache["rc"], self._cache["aci_trace"] = key, calib, trace; return calib

    def aci_live(self):
        """Running coverage of the ACI interval on the latest shipments, per mode, plus the alpha_t trace (for the live coverage panel)."""
        self._recent_calib(); tr = self._cache.get("aci_trace")
        if not tr: return None
        from .data import MODES
        rows, X, y = self._recent_rows(300); mode = ltm._mode_idx(X); out = {}
        for j, name in enumerate(MODES):
            f = tr["flag"][mode == j]; f = f[~np.isnan(f)]
            if len(f) >= 10: out[name] = {"n": int(len(f)), "coverage_all": float(f.mean()), "coverage_last_40": float(f[-40:].mean()), "running": [float(x) for x in (np.cumsum(f) / np.arange(1, len(f) + 1))[-60:]], "alpha_t": [float(x) for x in tr["alpha_t"][name][-60:]]}
        return out

    def recent_backtest(self):
        """Out-of-sample comparison on the latest 120 shipments: frozen (training-time) widening, rolling (fit on the 120 before), and ACI (online over all 240; the first 120 are warm-up)."""
        rows, X, y = self._recent_rows(240)
        if len(rows) < 240 or "leadtime_mdn" not in self.m: return None
        from .data import MODES
        raw, ck = self._raw_lead_q(X); mode = ltm._mode_idx(X); h = 120; calib = ltm.calibrate_quantiles(raw[:h], y[:h], mode[:h], min_n=15)
        base = ltm.apply_calibration(raw[h:], mode[h:], ck.get("calib") or {}); roll = ltm.apply_calibration(raw[h:], mode[h:], {k: v for k, v in calib.items() if v["calibrated"]})
        cov = lambda q: float(((y[h:] >= q[:, 0]) & (y[h:] <= q[:, 2])).mean()); _c, flag, _t = p8.aci_by_mode(raw, y, mode, MODES); f = flag[h:]; ok = ~np.isnan(f)
        return {"n_test": 120, "coverage_frozen": cov(base), "coverage_rolling": cov(roll), "coverage_aci": float(f[ok].mean()) if ok.any() else None, "n_aci_scored": int(ok.sum()), "target": 0.8,
                "by_mode_frozen": ltm.coverage_by_mode(base, y[h:], mode[h:]), "by_mode_rolling": ltm.coverage_by_mode(roll, y[h:], mode[h:])}

    def crc_wait(self, F, alpha):
        """Wait-days under conformal risk control at level alpha (lambda fitted at training time), or None if the trigger has no feasible lambda for that alpha."""
        net, ck = self._torch("trigger_gap", lambda c: _restore(trg.QNet(c["d"]), c)); lam = (ck.get("crc") or {}).get(str(alpha), {}).get("lambda")
        if lam is None: return None
        Q = np.sort(trg.predict_q(net, {"mu": np.array(ck["mu"], np.float32), "sd": np.array(ck["sd"], np.float32)}, F, trg.TAUS, ck.get("delta")), 1)
        return {"lambda": lam, "wait_days": p8.waits_at(Q, trg.TAUS, lam).astype(int)}

    def lead_quantiles(self, X, qs=(0.1, 0.5, 0.9)):
        m, ck = self._torch("leadtime_mdn", lambda c: _restore(ltm.MDN(c["d"]), c))
        q = ltm.quantiles(m, {"mu": np.array(ck["mu"], np.float32), "sd": np.array(ck["sd"], np.float32)}, X, qs)
        if tuple(qs) == (0.1, 0.5, 0.9):  # per-mode conformal widening: rolling (latest receipts) where it has enough data, else the one frozen at training
            calib = dict(ck.get("calib") or {}); rc = self._recent_calib()
            for k, v in (rc or {}).items():
                if v["calibrated"]: calib[k] = v
            if calib: q = ltm.apply_calibration(q, ltm._mode_idx(np.asarray(X)), calib)
        return q

    def ontime(self, X):
        if "ontime_booster" not in self._cache:
            self._cache["ontime_booster"] = lgb.Booster(model_file=str(Path(self.m["supplier_ontime"]["path"]) / "model.txt"))
        b = self._cache["ontime_booster"]; return b.predict(X, num_iteration=b.best_iteration or None)

    def reliability(self, X, promised_days):
        """P(on time within 20% tolerance): lead-time MDN distribution + Platt calibration fitted on validation data."""
        import json
        m, ck = self._torch("leadtime_mdn", lambda c: _restore(ltm.MDN(c["d"]), c))
        pl = json.loads((Path(self.m["supplier_ontime"]["path"]) / "platt.json").read_text())
        raw = ltm.prob_le(m, {"mu": np.array(ck["mu"], np.float32), "sd": np.array(ck["sd"], np.float32)}, X, np.ceil(1.2 * np.asarray(promised_days)))
        return ltm.platt_apply(raw, pl["a"], pl["b"])

    def recommend(self, F, c_aog, c_hold):
        net, ck = self._torch("trigger_gap", lambda c: _restore(trg.QNet(c["d"]), c))
        return trg.recommend(net, {"mu": np.array(ck["mu"], np.float32), "sd": np.array(ck["sd"], np.float32)}, F, c_aog, c_hold, ck.get("delta"))

    def health(self, f):
        """Phase-5 suite (regime, health VAE, anomaly AE, survival) for one engine's raw feature history; None if the suite is not trained."""
        if "health_suite" not in self.m:
            return None
        if "health" not in self._cache:
            from . import health as hm
            self._cache["health"] = (hm.HealthScorer(_load(self.m["health_suite"]["path"])), None)
        return self._cache["health"][0].infer(f)

    def _ad(self):
        if "ad" not in self._cache:
            from . import phase6 as p6
            ck = _load(self.m["ad_encoder"]["path"]); m = p6.DualEncoder(); m.load_state_dict(ck["state"]); m.eval()
            with torch.no_grad(): Z = m.part(torch.tensor(np.array(ck["part_vecs"], np.float32))).numpy()
            self._cache["ad"] = (m, Z, ck)
        return self._cache["ad"]

    def ad_match(self, text, k=5):
        from . import phase6 as p6
        m, Z, ck = self._ad()
        with torch.no_grad(): s = (m.ad(torch.tensor(p6.hash_vec(text)[None])).numpy() @ Z.T)[0]
        return [{"part_id": int(ck["part_ids"][i]), "part_no": ck["part_nos"][i], "family": ck["families"][i], "score": float(s[i])} for i in np.argsort(-s)[:k]]

    def similar_parts(self, pid, k=8):
        """Nearest same-family parts in the learned part-embedding space (interchangeability candidates, to be confirmed by a person)."""
        m, Z, ck = self._ad(); ids = list(ck["part_ids"])
        if pid not in ids: return []
        i = ids.index(pid); s = Z @ Z[i]; out = []
        for j in np.argsort(-s):
            if j != i and ck["families"][j] == ck["families"][i]: out.append({"part_id": int(ids[j]), "part_no": ck["part_nos"][j], "similarity": float(s[j])})
            if len(out) >= k: break
        return out

    def demand_rate(self, series, info):
        from . import phase6 as p6
        if "demand" not in self._cache:
            ck = _load(self.m["demand_nn"]["path"]); m = p6.NHiTSLite(2); m.load_state_dict(ck["state"]); m.eval(); self._cache["demand"] = m
        x = torch.tensor(np.asarray(series[-p6.L:], np.float32)[None]); st = torch.tensor([[info["criticality"] / 5.0, float(info["is_rotable"])]], dtype=torch.float32)
        with torch.no_grad(): return float(self._cache["demand"](x, st)[0])

    def classify(self, texts):
        (m, sp), ck = self._torch("sdr_classifier", lambda c: (_restore(tm.TextCNN(c["V"]), c), spm.SentencePieceProcessor(model_file=str(Path(self.m["sdr_classifier"]["path"]) / "spm.model"))))
        with torch.no_grad():
            p = torch.softmax(m(tm.encode(sp, texts)), 1).numpy()
        return [LABELS[i] for i in p.argmax(1)], p

    def links(self):
        """Ranked UNOBSERVED tier-adjacent supplier pairs by predicted link probability (hidden dependency candidates)."""
        sage, _ = self._torch("link_sage", lambda c: _restore(gm.SAGE(c["d"]), c))
        S, idx, X, tier = gm.node_data(self.conn); obs, _h = gm.links(self.conn, idx)
        cand, s = gm.score_all(sage, X, tier, obs, gm.regions(S)); known = {tuple(e) for e in obs}
        code = [x["id"] for x in S]
        return sorted([(code[p], code[c], float(sc)) for (p, c), sc in zip(cand, s) if (p, c) not in known], key=lambda t: -t[2])


def _restore(model, ck):
    model.load_state_dict(ck["state"]); model.eval(); return model
