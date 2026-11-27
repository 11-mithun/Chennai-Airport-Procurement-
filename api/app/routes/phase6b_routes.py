"""Phase 6 endpoints, pages 10-15 (Price, Tender/RFQ, Logistics, Compliance, Model Ops, Copilot). Observable columns only; every route has @require_perm."""
import io
import json
from datetime import date, timedelta
from pathlib import Path
import numpy as np
import torch
from flask import Blueprint, g, jsonify, request
from ..ml import copilot as cp, phase6b as pb, phase6c as pc, registry as reg
from ..ml.rescore import hist_features, LOCAL
from ..ml import data as D
from ..rbac import require_perm
from ._util import act, body, day, int_arg
from .domain_routes import _on_hand, _scorer

bp = Blueprint("phase6b", __name__, url_prefix="/api")
_cache = {}
MAX_UPLOAD = 2_000_000


def _prod(name):
    """(dir, metrics, version) of the production model or None. Models are cached per (name, version)."""
    r = reg.production(g.db, name)
    return (Path(r["path"]), json.loads(r["metrics"]), r["version"]) if r else None


def _cached(name, build):
    p = _prod(name)
    if not p: return None, None
    k = (name, p[2]); _cache.setdefault(k, build(p[0])); return _cache[k], p[1]


def _booster(name, fname="model.txt"):
    import lightgbm as lgb
    p = _prod(name)
    if not p: return None, None
    k = (name, p[2], fname); _cache.setdefault(k, lgb.Booster(model_file=str(p[0] / fname))); return _cache[k], p[1]


def _index():
    rows = g.db.execute("SELECT commodity, day, price FROM price_series ORDER BY commodity, day").fetchall(); by = {}
    for r in rows: by.setdefault(r["commodity"], []).append(r["price"])
    if not by: return np.ones(1)
    return np.mean([np.array(v) / v[0] for v in by.values()], 0)


def _sc_row(part, qty, d, idx, fam):
    i = min(d, len(idx) - 1); j = max(i - 30, 0)
    return {"unit_cost": part["unit_cost"], "crit": part["criticality"], "qty": qty, "family_idx": fam.get(part["family"], 0), "commodity": float(idx[i]), "commodity_ret": float(np.log(idx[i] / idx[j]))}


def _should_cost(part, qty, d):
    m, met = _booster("should_cost")
    if m is None: return None
    cal = json.loads((_prod("should_cost")[0] / "calib.json").read_text()); idx = _index(); row = _sc_row(part, qty, d, idx, cal["fam"])
    mu = float(m.predict(pb.sc_features([row]))[0]); base = part["unit_cost"]
    return {"p10": base * np.exp(mu + cal["q10"]), "p50": base * np.exp(mu), "p90": base * np.exp(mu + cal["q90"]), "thr_ratio": float(np.exp(cal["thr"])), "mu": mu, "cal": cal, "metrics": met}


# ------------------------------------------------------------------ page 10: price
@bp.get("/price/commodities")
@require_perm("dashboard:read")
def commodities():
    rows = g.db.execute("SELECT commodity, day, price FROM price_series ORDER BY commodity, day").fetchall(); by = {}
    for r in rows: by.setdefault(r["commodity"], []).append(r["price"])
    art, met = _cached("commodity_nn", lambda d: torch.load(d / "model.pt", weights_only=True)); net = None
    if art:
        net = pb.SeriesNet(art["n_series"]); net.load_state_dict(art["state"]); net.eval()
    out = []
    for k, name in enumerate(sorted(by)):
        s = np.array(by[name], np.float32); f = pb.forecast_series(net, s, k, len(by), 14) if net is not None and len(s) >= pb.LB and name in art["names"] else None
        out.append({"commodity": name, "last": float(s[-1]), "change_30d": float(s[-1] / s[max(-31, -len(s))] - 1), "history": [float(x) for x in s[-90:]], "forecast_14d": f})
    from .phase8_routes import gated
    gt = gated("commodity_nn")
    if gt:  # governance: no skill over a random walk, so no forecast is shown
        for o in out: o["forecast_14d"] = None
    return jsonify(commodities=out, meta={**(met or {}), "gated": gt})


@bp.post("/price/should-cost")
@require_perm("dashboard:read")
def should_cost():
    b = body(); pid, qty = int_arg(b.get("part_id")), int_arg(b.get("qty"), 1, 10000) or 1
    part = g.db.execute("SELECT id,part_no,family,criticality,unit_cost FROM parts WHERE id=?", (pid,)).fetchone() if pid else None
    if not part: return jsonify(error="part_id not found"), 404
    sc = _should_cost(dict(part), qty, day(g.db))
    if sc is None: return jsonify(error="no production should_cost model"), 503
    out = {"part_no": part["part_no"], "should_cost": {k: sc[k] for k in ("p10", "p50", "p90")}, "model": {k: v for k, v in sc["metrics"].items() if isinstance(v, (int, float))}}
    try: price = float(b.get("unit_price")) if b.get("unit_price") is not None else None
    except (TypeError, ValueError): return jsonify(error="unit_price must be a number"), 400
    if price: out["offer"] = {"unit_price": price, "ratio_to_should_cost": price / sc["p50"], "overpaying": bool(price / sc["p50"] > sc["thr_ratio"]), "flag_threshold_ratio": sc["thr_ratio"]}
    return jsonify(out)


@bp.get("/price/overpay")
@require_perm("dashboard:read")
def overpay():
    m, met = _booster("should_cost")
    if m is None: return jsonify(pos=[], meta={"error": "no model"})
    cal = json.loads((_prod("should_cost")[0] / "calib.json").read_text()); idx = _index(); fam = cal["fam"]; out = []
    rows = g.db.execute("SELECT p.id,p.created_day d,p.qty,p.unit_price,p.status,pt.part_no,pt.unit_cost,pt.criticality,pt.family,s.code supplier FROM pos p JOIN parts pt ON pt.id=p.part_id JOIN suppliers s ON s.id=p.supplier_id ORDER BY p.created_day DESC,p.id DESC LIMIT 400").fetchall()
    X = pb.sc_features([_sc_row({"unit_cost": r["unit_cost"], "criticality": r["criticality"], "family": r["family"]}, r["qty"], r["d"], idx, fam) for r in rows]) if rows else None
    if X is not None:
        mu = m.predict(X)
        for r, u in zip(rows, mu):
            res = float(np.log(r["unit_price"] / r["unit_cost"]) - u); out.append({"po_id": r["id"], "supplier": r["supplier"], "part_no": r["part_no"], "unit_price": r["unit_price"], "should_cost": float(r["unit_cost"] * np.exp(u)),
                                                                                  "excess_pct": float(np.expm1(res)), "flag": bool(res > cal["thr"]), "day": r["d"]})
    flagged = sorted([o for o in out if o["flag"]], key=lambda o: -o["excess_pct"])[:25]
    from .phase8_routes import gated
    gt = gated("should_cost"); withheld = len(flagged) if gt else 0; flagged = [] if gt else flagged  # governance: should-cost has no skill over a typical markup, so flags are withheld
    return jsonify(pos=flagged, meta={"gated": gt, "withheld": withheld, "n_checked": len(out), "n_flagged": sum(o["flag"] for o in out), "target_flag_rate": met.get("flag_target"), "test_flag_rate": met.get("flag_rate_test"), "cover80": met.get("cover80"),
                                        "note": "Flag = price above the 95th percentile of calibration residuals; it marks unusual prices, not proven overpayment."})


# ------------------------------------------------------------------ page 11: tender / rfq
@bp.post("/rfq/parse")
@require_perm("rfq:write")
def rfq_parse():
    text = str(body().get("text", ""))[:1500].strip()
    if len(text) < 8: return jsonify(error="text required"), 400
    art, met = _cached("rfq_tagger", lambda d: torch.load(d / "model.pt", weights_only=True))
    if not art: return jsonify(error="no production rfq_tagger model"), 503
    m = pc.BiLSTMCRF(); m.load_state_dict(art["state"]); m.eval(); toks = pc.TOKEN.findall(text)
    if not toks: return jsonify(error="no tokens"), 400
    ids, sh = pc.encode(toks); found = pc.spans(toks, m.decode(ids, sh)); parts = {r["part_no"].upper(): r["id"] for r in g.db.execute("SELECT id,part_no FROM parts").fetchall()}
    ents = [{"type": k, "text": t, "part_id": parts.get(t.upper()) if k == "PN" else None} for k, t in found]
    return jsonify(entities=ents, meta={k: v for k, v in met.items() if isinstance(v, (int, float))})


@bp.post("/rfq/win")
@require_perm("rfq:write")
def rfq_win():
    b = body(); pid = int_arg(b.get("part_id")); part = g.db.execute("SELECT id,part_no,family,criticality,unit_cost FROM parts WHERE id=?", (pid,)).fetchone() if pid else None
    if not part: return jsonify(error="part_id not found"), 404
    try: offer, nb, lead = float(b["offer_price"]), int(b.get("n_bidders", 4)), float(b.get("lead_ratio", 1.0))
    except (KeyError, TypeError, ValueError): return jsonify(error="offer_price (number) required"), 400
    sc = _should_cost(dict(part), 1, day(g.db)); win, met = _booster("tender_win", "win.txt")
    if sc is None or win is None: return jsonify(error="models missing"), 503
    ratio = offer / sc["p50"]; X = np.array([[ratio, min(max(nb, 2), 8), int_arg(b.get("tier"), 1, 3) or 2, lead]], np.float32)
    qs = {t: float(np.exp(_booster("tender_win", f"award_{int(t * 100)}.txt")[0].predict(X[:, 1:2])[0])) * sc["p50"] for t in (0.1, 0.5, 0.9)}
    return jsonify(win_probability=float(win.predict(X)[0]), ratio_to_should_cost=ratio, award_price={"p10": qs[0.1], "p50": qs[0.5], "p90": qs[0.9]}, meta={"auc": met.get("auc"), "note": met.get("note")})


@bp.post("/rfq/rank")
@require_perm("rfq:write")
def rfq_rank():
    b = body(); pid = int_arg(b.get("part_id")); quotes = b.get("quotes") or []
    part = g.db.execute("SELECT id,part_no,criticality FROM parts WHERE id=?", (pid,)).fetchone() if pid else None
    if not part or not isinstance(quotes, list) or not 2 <= len(quotes) <= 12: return jsonify(error="part_id and 2-12 quotes required"), 400
    sc, hist, hdef = _scorer(), *hist_features(g.db)
    sup = {r["id"]: r for r in g.db.execute("SELECT id,code,region,tier,base_lead_days FROM suppliers").fetchall()}; rows, ok = [], []
    for q in quotes:
        try: sid, price, lead = int(q["supplier_id"]), float(q["price"]), float(q["lead_days"])
        except (KeyError, TypeError, ValueError): return jsonify(error="each quote needs supplier_id, price, lead_days"), 400
        if sid not in sup or price <= 0 or lead <= 0: return jsonify(error=f"bad quote for supplier {sid}"), 400
        s = sup[sid]; ok.append((sid, price, lead)); rows.append({"region": s["region"], "mode": "road" if s["region"] in LOCAL else "air", "tier": s["tier"], "promised": max(1, round(lead)), "crit": part["criticality"], "price": price, "qty": 1, "f_hist": hist.get(sid, hdef)})
    lq = sc.lead_quantiles(D.lead_matrix(rows)); from ..ml.rescore import cost_pref
    c_aog, c_hold = cost_pref(g.db); need = float(b.get("need_in_days") or 30)
    cost = [p + c_aog * (1 - float(np.interp(need, [0.0, lq[i, 0], lq[i, 1], lq[i, 2], lq[i, 2] * 1.5 + 1.0], [0.0, 0.1, 0.5, 0.9, 0.995]))) for i, (_s, p, _l) in enumerate(ok)]
    from .phase8_routes import gated
    alt, met = _booster("quote_ranker"); beh = pb_behaviour(sup)
    if gated("quote_ranker"): alt = None  # governance: no lift over price-only ranking
    altscore = None
    if alt is not None:
        mn = min(p for _s, p, _l in ok); X = np.array([[p / mn, *(beh.get(s, [0.2, 1.0, 0.2, 0.0])[:4]), sup[s]["tier"], sup[s]["base_lead_days"]] for s, p, _l in ok], np.float32); altscore = alt.predict(X)
    order = np.argsort(cost); alt_order = list(np.argsort(-altscore)) if altscore is not None else None
    out = [{"supplier_id": ok[i][0], "code": sup[ok[i][0]]["code"], "price": ok[i][1], "lead_days_quoted": ok[i][2], "p50_lead": float(lq[i, 1]), "p90_lead": float(lq[i, 2]), "expected_cost": float(cost[i]), "rank": r + 1,
            "alt_rank": (alt_order.index(i) + 1) if alt_order else None} for r, i in enumerate(order)]
    return jsonify(ranking=out, meta={"primary": "expected cost under the learned lead-time distribution", "alt": "LambdaRank trained on past behaviour -> future cost",
                                      "alt_informative": (met.get("informative") if met else None) and alt is not None, "alt_gated": alt is None, "alt_lift_vs_price_only": met.get("lift_vs_price_only") if met else None})


def pb_behaviour(sup):
    from ..ml.p6train import behaviour
    mx = g.db.execute("SELECT COALESCE(MAX(received_day),0) FROM receipts").fetchone()[0]; return behaviour(g.db, -1, mx)


# ------------------------------------------------------------------ page 12: logistics
@bp.get("/logistics/ports")
@require_perm("dashboard:read")
def ports():
    art, met = _cached("port_nn", lambda d: torch.load(d / "model.pt", weights_only=True)); rows = g.db.execute("SELECT port, day, queue_days FROM port_series ORDER BY port, day").fetchall(); by = {}
    for r in rows: by.setdefault(r["port"], []).append(r["queue_days"])
    net = None
    if art: net = pb.SeriesNet(art["n_series"]); net.load_state_dict(art["state"]); net.eval()
    out = []
    for k, name in enumerate(sorted(by)):
        s = np.array(by[name], np.float32); f = pb.forecast_series(net, s, k, len(by), 7) if net is not None and name in art["names"] else None
        out.append({"port": name, "now": float(s[-1]), "avg_30d": float(s[-30:].mean()), "history": [float(x) for x in s[-60:]], "forecast_7d": f})
    return jsonify(ports=out, meta=met or {})


@bp.get("/logistics/customs")
@require_perm("dashboard:read")
def customs():
    p = _prod("customs_model")
    if not p: return jsonify(modes={}, meta={})
    art = torch.load(p[0] / "model.pt", weights_only=True)
    return jsonify(modes={k: {"p_customs_delay": v["p"], "n": int(v["n"]), "events": int(v.get("n_events", 0)), "median_extra_days": float(np.exp(v.get("mu", 0))), "p90_extra_days": float(np.exp(v.get("mu", 0) + 1.2816 * v.get("sigma", 0.5)))} for k, v in art["modes"].items()},
                   meta={k: v for k, v in p[1].items() if isinstance(v, (int, float, bool))})


RATE = {"air": 0.12, "sea": 0.03, "road": 0.05}  # freight as a fraction of unit price: BOOTSTRAP rate card (assumption, not learned)


@bp.post("/logistics/mode")
@require_perm("shipments:write")
def mode_reco():
    b = body(); sid, pid = int_arg(b.get("supplier_id")), int_arg(b.get("part_id")); need = float(b.get("need_in_days") or 30); qty = int_arg(b.get("qty"), 1, 10000) or 1
    s = g.db.execute("SELECT id,region,tier,base_lead_days FROM suppliers WHERE id=?", (sid,)).fetchone() if sid else None
    part = g.db.execute("SELECT id,criticality FROM parts WHERE id=?", (pid,)).fetchone() if pid else None
    offer = g.db.execute("SELECT unit_price FROM supplier_parts WHERE supplier_id=? AND part_id=?", (sid, pid)).fetchone() if s and part else None
    if not (s and part and offer): return jsonify(error="supplier_id and part_id must reference an existing offer"), 404
    sc, (hist, hdef) = _scorer(), hist_features(g.db); from ..ml.rescore import cost_pref
    from ..ml import phase8 as p8
    cp = max(float(b.get("carbon_price", 0) or 0), 0.0); c_aog, _ = cost_pref(g.db); rows = [{"region": s["region"], "mode": m, "tier": s["tier"], "promised": max(1, round(s["base_lead_days"])), "crit": part["criticality"], "price": offer["unit_price"], "qty": qty, "f_hist": hist.get(sid, hdef)} for m in ("air", "sea", "road")]
    lq = sc.lead_quantiles(D.lead_matrix(rows)); out = []
    for i, m in enumerate(("air", "sea", "road")):
        p_late = 1 - float(np.interp(need, [0.0, lq[i, 0], lq[i, 1], lq[i, 2], lq[i, 2] * 1.5 + 1.0], [0.0, 0.1, 0.5, 0.9, 0.995])); fr = RATE[m] * offer["unit_price"] * qty; kg = p8.carbon_kg(m, s["region"], qty)
        out.append({"mode": m, "p10": float(lq[i, 0]), "p50": float(lq[i, 1]), "p90": float(lq[i, 2]), "p_late": p_late, "freight": fr, "carbon_kg": kg, "carbon_cost": cp * kg, "expected_cost": fr + cp * kg + c_aog * p_late})
    out.sort(key=lambda r: r["expected_cost"]); return jsonify(modes=out, recommended=out[0]["mode"], meta={"freight_assumption": "rate card is a labelled assumption, not learned", "carbon_assumption": "emission factors, distances and a 25 kg part mass are labelled assumptions", "carbon_price_per_kg": cp, "need_in_days": need, "greenest": min(out, key=lambda r: r["carbon_kg"])["mode"]})


# ------------------------------------------------------------------ page 13: compliance
def _ocr_model():
    art, met = _cached("cert_ocr", lambda d: torch.load(d / "model.pt", weights_only=True))
    if not art: return None, None
    m = pc.CRNN(); m.load_state_dict(art["state"]); m.eval(); return m, met


@bp.post("/compliance/check")
@require_perm("compliance:write")
def cert_check():
    f = request.files.get("file"); po_id = int_arg(request.form.get("po_id"))
    if not f or not po_id: return jsonify(error="file and po_id required"), 400
    raw = f.read(MAX_UPLOAD + 1)
    if len(raw) > MAX_UPLOAD: return jsonify(error="file larger than 2 MB"), 413
    if not (raw[:8] == b"\x89PNG\r\n\x1a\n" or raw[:3] == b"\xff\xd8\xff"): return jsonify(error="only PNG or JPEG images are accepted"), 415
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = 4_000_000  # decompression-bomb guard (explicit, not Pillow's default)
        # Only the two decoders we accept may run: this narrows the attack surface of an untrusted upload (see docs/SECURITY.md)
        im = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG")); im.verify(); im = Image.open(io.BytesIO(raw), formats=("PNG", "JPEG"))
        if im.width * im.height > 4_000_000: return jsonify(error="image too large"), 413
        gray = np.asarray(im.convert("L"), np.uint8)
    except Exception:  # noqa: BLE001 - any decode failure is a client error
        return jsonify(error="could not read image"), 400
    po = g.db.execute("SELECT p.id,pt.part_no,s.code,r.received_day FROM pos p JOIN parts pt ON pt.id=p.part_id JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN receipts r ON r.po_id=p.id WHERE p.id=?", (po_id,)).fetchone()
    if not po: return jsonify(error="po not found"), 404
    ocr, _ = _ocr_model(); sus, smet = _booster("suspect_detector")
    if ocr is None or sus is None: return jsonify(error="compliance models not trained"), 503
    lines = pc.ocr_image(ocr, gray); fields = pc.parse_cert(lines); rd = po["received_day"] if po["received_day"] is not None else day(g.db)
    score = float(sus.predict(np.array([pc.cert_features(fields, po["part_no"].upper(), po["code"].upper(), rd)], np.float32))[0]); verdict = "suspect" if score > 0.7 else "review" if score > 0.3 else "ok"
    row = (day(g.db), g.user["username"], po_id, "\n".join(lines)[:2000], json.dumps(fields), score, verdict)  # resolved here: the write runs on the writer thread, outside the request context
    act("compliance.check", f"po:{po_id}:{verdict}", "compliance.checked", f"po:{po_id}", {"verdict": verdict, "score": round(score, 3)},
        lambda c: c.execute("INSERT INTO cert_checks(day,actor,po_id,ocr_text,fields,suspect_score,verdict) VALUES (?,?,?,?,?,?,?)", row))
    return jsonify(lines=lines, fields=fields, expected={"pn": po["part_no"], "mfr": po["code"]}, suspect_score=score, verdict=verdict), 201


@bp.get("/compliance/checks")
@require_perm("dashboard:read")
def cert_history():
    return jsonify([dict(r) for r in g.db.execute("SELECT id,day,actor,po_id,suspect_score,verdict,fields FROM cert_checks ORDER BY id DESC LIMIT 50").fetchall()])


@bp.get("/compliance/trace/<int:po_id>")
@require_perm("dashboard:read")
def trace(po_id):
    r = g.db.execute("""SELECT p.id po_id,p.qty,p.created_day,p.status,pt.part_no,pt.family,s.code supplier,s.region,sh.mode,sh.dispatch_day,sh.promised_day,rc.received_day,rc.lead_days,rc.delay_cause,e.serial engine
                        FROM pos p JOIN parts pt ON pt.id=p.part_id JOIN suppliers s ON s.id=p.supplier_id LEFT JOIN shipments sh ON sh.po_id=p.id LEFT JOIN receipts rc ON rc.po_id=p.id LEFT JOIN engines e ON e.id=p.engine_id WHERE p.id=?""", (po_id,)).fetchone()
    if not r: return jsonify(error="not found"), 404
    up = [dict(x) for x in g.db.execute("SELECT s.code supplier FROM supplier_links l JOIN suppliers s ON s.id=l.parent_id WHERE l.child_id=(SELECT supplier_id FROM pos WHERE id=?) AND l.observed=1", (po_id,)).fetchall()]
    certs = [dict(x) for x in g.db.execute("SELECT id,day,verdict,suspect_score FROM cert_checks WHERE po_id=? ORDER BY id", (po_id,)).fetchall()]
    chain = [{"step": "Upstream supplier", "detail": u["supplier"]} for u in up] + [{"step": "Supplier", "detail": f"{r['supplier']} ({r['region']})"}, {"step": "Purchase order", "detail": f"PO {po_id}, qty {r['qty']}, day {r['created_day']}"},
             {"step": "Shipment", "detail": f"{r['mode']}, dispatched day {r['dispatch_day']}, promised day {r['promised_day']}" if r["mode"] else "not yet dispatched"},
             {"step": "Receipt", "detail": f"day {r['received_day']}, {r['lead_days']} days, delay: {r['delay_cause']}" if r["received_day"] is not None else "not yet received"},
             {"step": "Part", "detail": f"{r['part_no']} ({r['family']})"}, {"step": "Installed on", "detail": r["engine"] or "stock"}]
    return jsonify(po_id=po_id, chain=chain, certificates=certs)


# ------------------------------------------------------------------ page 14: model ops
@bp.get("/models/drift")
@require_perm("dashboard:read")
def drift():
    mx = g.db.execute("SELECT COALESCE(MAX(day),0) FROM sensor_readings").fetchone()[0]; a, b = int(mx * 0.6), int(mx * 0.8); feats = {}
    for col in ("s2", "s7", "s11", "s12", "s15"):
        try:
            ref = [r[0] for r in g.db.execute(f"SELECT {col} FROM sensor_readings WHERE day<=? LIMIT 6000", (a,)).fetchall()]; cur = [r[0] for r in g.db.execute(f"SELECT {col} FROM sensor_readings WHERE day>? LIMIT 6000", (b,)).fetchall()]
            feats[f"sensor {col}"] = (ref, cur)
        except Exception:  # noqa: BLE001 - column naming differs per world
            continue
    mxr = g.db.execute("SELECT COALESCE(MAX(received_day),0) FROM receipts").fetchone()[0]
    q = "SELECT r.lead_days*1.0/MAX(s.promised_day-s.dispatch_day,1) FROM receipts r JOIN shipments s ON s.po_id=r.po_id WHERE r.received_day"
    feats["lead-time ratio"] = ([r[0] for r in g.db.execute(q + " <= ?", (int(mxr * 0.6),)).fetchall()], [r[0] for r in g.db.execute(q + " > ?", (int(mxr * 0.8),)).fetchall()])
    q2 = "SELECT unit_price/(SELECT unit_cost FROM parts WHERE id=part_id) FROM pos WHERE created_day"
    feats["price / unit cost"] = ([r[0] for r in g.db.execute(q2 + " <= ?", (int(mx * 0.6),)).fetchall()], [r[0] for r in g.db.execute(q2 + " > ?", (int(mx * 0.8),)).fetchall()])
    rep = pb.drift_report({k: (np.array(v[0], float), np.array(v[1], float)) for k, v in feats.items()}); flagged = [r["feature"] for r in rep if r["drift"]]
    return jsonify(features=rep, retrain_recommended=bool(flagged), flagged=flagged, meta={"rule": "A data field is flagged only when it has clearly shifted (shift score above 0.25) and a strict statistical test agrees; reference = first 60% of days, current = last 20%"})


@bp.get("/models/<name>/explain")
@require_perm("dashboard:read")
def explain(name):
    if name == "supplier_ontime":
        m, met = _booster("supplier_ontime")
        if m is None: return jsonify(error="no production supplier_ontime"), 503
        gain = m.feature_importance("gain"); tot = float(gain.sum()) or 1.0
        return jsonify(features=sorted([{"feature": n, "importance": float(x / tot)} for n, x in zip(m.feature_name(), gain)], key=lambda r: -r["importance"])[:12], note="Share of total split gain in the LightGBM on-time model (not causal).")
    if name == "rul":
        sc = _scorer()
        if not sc.has("rul"): return jsonify(error="no production rul"), 503
        return jsonify(rul_explain(sc))
    return jsonify(error="explanations exist for supplier_ontime and rul only", available=["supplier_ontime", "rul"]), 404


def rul_explain(sc):
    eng = D.engine_arrays(g.db); ids = sorted(eng)[-8:]; X, y, _ = D.rul_windows(eng, ids)
    if len(X) == 0: return {"features": [], "note": "no windows"}
    X, y = X[-300:], y[-300:]; imp, base = _perm_rul(sc, X, y, D.COLS)
    return {"features": imp[:12], "base_rmse": base, "n_windows": int(len(X)), "note": "Increase in RMSE (cycles) when one channel is shuffled across windows; larger = more relied on."}


def _perm_rul(sc, X, y, names):
    rng = np.random.default_rng(0); rm = lambda a, p: float(np.sqrt(np.mean((a - p) ** 2))); base = rm(y, np.array(sc.rul(X)["mean"])); out = []
    for j, nm in enumerate(names):
        d = []
        for _ in range(2):
            Xp = X.copy(); Xp[:, :, j] = Xp[rng.permutation(len(X)), :, j]; d.append(rm(y, np.array(sc.rul(Xp)["mean"])) - base)
        out.append({"feature": nm, "importance": float(np.mean(d)), "sd": float(np.std(d))})
    return sorted(out, key=lambda r: -r["importance"]), base


# ------------------------------------------------------------------ page 15: copilot, brief, ledger
@bp.post("/copilot/ask")
@require_perm("copilot:use")
def copilot_ask():
    q = str(body().get("question", "")).strip()[:300]
    if len(q) < 3: return jsonify(error="question required"), 400
    art, _ = _cached("copilot_retriever", lambda d: torch.load(d / "model.pt", weights_only=True))
    if not art: return jsonify(error="no production copilot_retriever"), 503
    ret = cp.Retriever(art); return jsonify(ret.ask(q, cp.build_facts(g.db)))


@bp.get("/brief/<int:sid>")
@require_perm("copilot:use")
def brief(sid):
    s = g.db.execute("SELECT id,code,region,tier,base_lead_days FROM suppliers WHERE id=?", (sid,)).fetchone()
    if not s: return jsonify(error="not found"), 404
    st = g.db.execute("SELECT COUNT(*) n, AVG(r.lead_days*1.0/MAX(sh.promised_day-sh.dispatch_day,1)) ratio, AVG(r.delay_cause!='none') delayed FROM receipts r JOIN pos p ON p.id=r.po_id JOIN shipments sh ON sh.po_id=p.id WHERE p.supplier_id=?", (sid,)).fetchone()
    causes = [dict(x) for x in g.db.execute("SELECT r.delay_cause cause, COUNT(*) n FROM receipts r JOIN pos p ON p.id=r.po_id WHERE p.supplier_id=? AND r.delay_cause!='none' GROUP BY r.delay_cause ORDER BY n DESC", (sid,)).fetchall()]
    open_ = [dict(x) for x in g.db.execute("SELECT p.id po_id, pt.part_no, p.qty, p.status FROM pos p JOIN parts pt ON pt.id=p.part_id WHERE p.supplier_id=? AND p.status='open' ORDER BY p.id DESC LIMIT 8", (sid,)).fetchall()]
    recs = [dict(x) for x in g.db.execute("SELECT pt.part_no, o.wait_days, o.p_aog_now p_aog FROM order_recs o JOIN parts pt ON pt.id=o.part_id WHERE o.supplier_id=? AND o.day=(SELECT MAX(day) FROM order_recs) ORDER BY o.p_aog_now DESC LIMIT 5", (sid,)).fetchall()]
    rep = g.db.execute("SELECT COUNT(*) FROM sdr_reports WHERE supplier_id=?", (sid,)).fetchone()[0]
    lines = [f"{s['code']} ({s['region']}, tier {s['tier']}) quotes about {s['base_lead_days']:.0f} days.", f"History: {st['n']} receipts; lead time averages {0 if st['ratio'] is None else st['ratio']:.2f} x the promise; {0 if st['delayed'] is None else st['delayed'] * 100:.0f}% had a recorded delay.",
             (f"Delay causes: " + ", ".join(f"{c['cause']} ({c['n']})" for c in causes) + ".") if causes else "No recorded delay causes.", f"{rep} quality reports on file.",
             (f"Open POs: " + ", ".join(f"PO {o['po_id']} {o['part_no']} x{o['qty']}" for o in open_) + ".") if open_ else "No open POs.",
             (f"Order recommendations naming this supplier: " + ", ".join(f"{r['part_no']} (wait {r['wait_days']}d, AOG risk {r['p_aog'] * 100:.0f}%)" for r in recs) + ".") if recs else "No current order recommendations name this supplier."]
    return jsonify(supplier=dict(s), lines=lines, text="\n".join(lines))


@bp.get("/ledger")
@require_perm("dashboard:read")
def ledger():
    """Value of ordering AHEAD of failure, measured on engines that were actually removed: AOG days actually suffered vs a REACTIVE baseline
    (order only once the part is found failed, so the whole realised lead time is AOG). Observable columns only. This is NOT a test of the Gap policy:
    that is scripts/backtest_gap_policy.py, which replays the forecasts as they stood on each day; and the lead times are the ones that really happened."""
    rows = []
    q = g.db.execute("""SELECT p.id po_id,pt.part_no,e.serial,(SELECT MAX(day) FROM sensor_readings WHERE engine_id=e.id) removed_day,rc.received_day,rc.lead_days
                        FROM pos p JOIN engines e ON e.id=p.engine_id JOIN receipts rc ON rc.po_id=p.id JOIN parts pt ON pt.id=p.part_id
                        WHERE e.status='removed' ORDER BY removed_day DESC LIMIT 60""").fetchall()
    for r in q: rows.append({"po_id": r["po_id"], "serial": r["serial"], "part_no": r["part_no"], "actual_aog_days": max(0, r["received_day"] - r["removed_day"]), "reactive_aog_days": float(r["lead_days"])})
    a, b = sum(r["actual_aog_days"] for r in rows), sum(r["reactive_aog_days"] for r in rows)
    return jsonify(rows=rows, meta={"n": len(rows), "actual_aog_days": a, "reactive_aog_days": b, "avoided": b - a,
                                    "caveat": "Baseline is reactive ordering (order only after failure). It shows the value of ordering ahead, not the value of this app's Gap policy. That is replayed day by day in scripts/backtest_gap_policy.py (results in docs/MODEL_REPORT.md)."})
