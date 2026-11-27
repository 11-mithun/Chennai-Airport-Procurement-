"""Phase 6 part C (pages 11, 13, 15): text and vision models, trained locally on GENERATED data (BOOTSTRAP PRIORS, labelled).
  RFQ tagger        : hashed-word + shape embeddings -> BiLSTM -> CRF (forward algorithm + Viterbi written here)
  certificate OCR   : CRNN (conv -> BiGRU) trained with CTC on rendered certificate lines; line segmentation by ink projection
  suspect detector  : LightGBM on cert-vs-record consistency features, with OCR noise injected into genuine certificates
  copilot retriever : reuses the hashed dual tower from phase6 (question <-> fact), with a scope threshold calibrated on out-of-domain questions
Synthetic layouts mean the OCR and tagger numbers say little about real documents (documented in docs/MODEL_REPORT.md)."""
import io
import re
import zlib
from datetime import date, timedelta
import numpy as np
import torch
import torch.nn as nn

# ------------------------------------------------------------------ RFQ tagger (BiLSTM-CRF)
TYPES = ["PN", "QTY", "DATE", "INCO", "COND"]
TAGS = ["O"] + [f"{p}-{t}" for t in TYPES for p in ("B", "I")]
T2I = {t: i for i, t in enumerate(TAGS)}
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9\-/\.]*|[^\s\w]")
WB = 2048
INCO = ["EXW", "FOB", "CIF", "DAP", "DDP", "FCA"]
COND = ["new", "overhauled", "serviceable", "as removed", "repaired"]
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
TEMPLATES = [  # (template, held_out?) placeholders: {pn} {qty} {date} {inco} {cond}
    ("Please quote {qty} units of {pn} in {cond} condition, delivery {date}, terms {inco}.", False),
    ("RFQ: P/N {pn} qty {qty} required by {date} ({inco}) condition {cond}", False),
    ("We need {qty} x {pn}, {cond}, to arrive before {date}. Incoterm {inco}.", False),
    ("Kindly offer {pn} - {qty} pcs - {inco} - needed {date} - {cond}", False),
    ("Request for quotation. Item {pn}. Quantity: {qty}. Delivery date: {date}. Incoterms: {inco}. Condition: {cond}.", True),
    ("Can you supply {qty} of part {pn} ({cond}) under {inco} by {date}?", True),
]


def make_rfq(pns, rng, held_out=False):
    pool = [t for t, h in TEMPLATES if h == held_out]; tpl = str(rng.choice(pool)); pn = str(rng.choice(pns)); qty = str(int(rng.integers(1, 60)))
    d = date(2026, 1, 1) + timedelta(days=int(rng.integers(30, 420))); ds = [f"{d.day} {MONTHS[d.month - 1]} {d.year}", d.isoformat(), f"{d.day:02d}/{d.month:02d}/{d.year}"][int(rng.integers(3))]
    vals = {"pn": pn, "qty": qty, "date": ds, "inco": str(rng.choice(INCO)), "cond": str(rng.choice(COND))}
    toks, tags = [], []
    for piece in re.split(r"(\{\w+\})", tpl):
        m = re.fullmatch(r"\{(\w+)\}", piece)
        if m:
            k = m.group(1); tt = [x for x in TOKEN.findall(vals[k])]
            for i, t in enumerate(tt): toks.append(t); tags.append(f"{'B' if i == 0 else 'I'}-{k.upper()}")
        else:
            for t in TOKEN.findall(piece): toks.append(t); tags.append("O")
    return toks, tags


def tok_feats(tok):
    return [float(any(c.isdigit() for c in tok)), float("-" in tok or "/" in tok), float(tok.isupper()), float(tok[:1].isupper()), float(tok.isdigit()), min(len(tok), 12) / 12.0]


def encode(toks):
    ids = torch.tensor([zlib.crc32(t.lower().encode()) % WB for t in toks]); sh = torch.tensor([tok_feats(t) for t in toks], dtype=torch.float32); return ids, sh


class BiLSTMCRF(nn.Module):
    def __init__(s, h=48, e=32):
        super().__init__(); n = len(TAGS); s.emb = nn.Embedding(WB, e); s.lstm = nn.LSTM(e + 6, h, bidirectional=True, batch_first=True); s.out = nn.Linear(2 * h, n)
        s.trans = nn.Parameter(torch.zeros(n, n)); s.start = nn.Parameter(torch.zeros(n)); s.end = nn.Parameter(torch.zeros(n))

    def emissions(s, ids, sh):
        return s.out(s.lstm(torch.cat([s.emb(ids), sh], -1)[None])[0][0])  # (T, n)

    def nll(s, ids, sh, y):
        em = s.emissions(ids, sh); T = len(y)
        score = s.start[y[0]] + em[0, y[0]] + sum(s.trans[y[t - 1], y[t]] + em[t, y[t]] for t in range(1, T)) + s.end[y[-1]]
        a = s.start + em[0]
        for t in range(1, T): a = torch.logsumexp(a[:, None] + s.trans, 0) + em[t]
        return torch.logsumexp(a + s.end, 0) - score

    def decode(s, ids, sh):
        with torch.no_grad():
            em = s.emissions(ids, sh); a = s.start + em[0]; bp = []
            for t in range(1, len(em)):
                v, i = (a[:, None] + s.trans).max(0); a = v + em[t]; bp.append(i)
            best = int((a + s.end).argmax()); path = [best]
            for i in reversed(bp): best = int(i[best]); path.append(best)
            return [TAGS[j] for j in reversed(path)]


def spans(tokens, tags):
    out, cur = [], None
    for i, t in enumerate(tags):
        if t.startswith("B-") or (t.startswith("I-") and (cur is None or cur[0] != t[2:])):
            if cur: out.append(cur)
            cur = [t[2:], i, i]
        elif t.startswith("I-") and cur: cur[2] = i
        else:
            if cur: out.append(cur); cur = None
    if cur: out.append(cur)
    return [(k, " ".join(tokens[a:b + 1])) for k, a, b in out]


def train_tagger(pns, seed=0, epochs=6, n=500):
    rng = np.random.default_rng(seed); torch.manual_seed(seed); tr = [make_rfq(pns, rng, False) for _ in range(n)]
    te_in = [make_rfq(pns, rng, False) for _ in range(120)]; te_out = [make_rfq(pns, rng, True) for _ in range(120)]
    m = BiLSTMCRF(); opt = torch.optim.Adam(m.parameters(), lr=5e-3)
    for _ in range(epochs):
        for i in rng.permutation(len(tr)):
            toks, tags = tr[i]; ids, sh = encode(toks); loss = m.nll(ids, sh, torch.tensor([T2I[t] for t in tags])); opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(m.parameters(), 5.0); opt.step()
    m.eval()

    def f1(data):
        tp = fp = fn = 0
        for toks, tags in data:
            ids, sh = encode(toks); p = set(spans(toks, m.decode(ids, sh))); g = set(spans(toks, tags)); tp += len(p & g); fp += len(p - g); fn += len(g - p)
        pr, rc = tp / max(tp + fp, 1), tp / max(tp + fn, 1); return 2 * pr * rc / max(pr + rc, 1e-9)
    return m, {"f1_seen_templates": f1(te_in), "f1_unseen_templates": f1(te_out), "n_train": n, "n_test_each": 120, "note": "generated RFQ templates (BOOTSTRAP PRIOR)"}


# ------------------------------------------------------------------ certificate OCR (CRNN-CTC)
CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-/:. "
C2I = {c: i + 1 for i, c in enumerate(CHARS)}
IH, IW = 32, 256
EPOCH0 = date(2026, 1, 1)  # synthetic calendar: world day d = EPOCH0 + d days


def _font():
    from PIL import ImageFont
    try: return ImageFont.load_default(size=17)
    except TypeError: return ImageFont.load_default()


_F = None


def render_line(text, rng=None, noise=True):
    from PIL import Image, ImageDraw, ImageFilter
    global _F
    _F = _F or _font(); img = Image.new("L", (IW, IH), 255); d = ImageDraw.Draw(img); ox, oy = (int(rng.integers(2, 10)), int(rng.integers(3, 9))) if rng is not None else (4, 5)
    d.text((ox, oy), text, fill=int(rng.integers(0, 70)) if rng is not None else 0, font=_F)
    if noise and rng is not None:
        img = img.rotate(float(rng.uniform(-1.2, 1.2)), fillcolor=255)
        if rng.random() < 0.4: img = img.filter(ImageFilter.GaussianBlur(float(rng.uniform(0.2, 0.7))))
        a = np.asarray(img, np.float32) + rng.normal(0, 5, (IH, IW)); return np.clip(a, 0, 255).astype(np.uint8)
    return np.asarray(img, np.uint8)


class CRNN(nn.Module):
    def __init__(s, h=96):
        super().__init__(); cb = lambda i, o, pool: [nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU(), nn.MaxPool2d(pool)]
        s.cnn = nn.Sequential(*cb(1, 24, 2), *cb(24, 48, 2), *cb(48, 64, (2, 1)))  # width /4, height /8: more vertical detail kept for small glyphs
        s.fc = nn.Linear(64 * (IH // 8), h); s.rnn = nn.GRU(h, h, num_layers=2, bidirectional=True, batch_first=True); s.out = nn.Linear(2 * h, len(CHARS) + 1)

    def forward(s, x):  # x (B,1,H,W) in [0,1] -> (B, W/4, classes) log-probs
        f = s.cnn(x); b, c, h, w = f.shape; f = f.permute(0, 3, 1, 2).reshape(b, w, c * h)
        return s.out(s.rnn(torch.relu(s.fc(f)))[0]).log_softmax(-1)


def ctc_decode(lp):
    best = lp.argmax(-1).numpy(); out = []
    for row in best:
        s, prev = [], 0
        for k in row:
            if k != prev and k != 0: s.append(CHARS[k - 1])
            prev = k
        out.append("".join(s).strip())
    return out


def edit_distance(a, b):
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        p, d[0] = d[0], i
        for j in range(1, len(b) + 1): p, d[j] = d[j], min(d[j] + 1, d[j - 1] + 1, p + (a[i - 1] != b[j - 1]))
    return d[-1]


def cert_lines(pn, sn, mfr, d, cond="NEW"):
    return [f"P/N {pn}", f"S/N {sn}", f"MFR {mfr}", f"DATE {d.isoformat()}", f"COND {cond}"]


def _rand_lines(pns, mfrs, rng):
    pn = str(rng.choice(pns)).upper(); sn = str(int(rng.integers(100000, 999999))); mfr = str(rng.choice(mfrs)).upper(); d = date(2025, 1, 1) + timedelta(days=int(rng.integers(0, 900)))
    return cert_lines(pn, sn, mfr, d, str(rng.choice(["NEW", "OH", "SV", "AR"])))


CACHE = __import__("pathlib").Path(__file__).with_name("cache") / "cert_ocr_v1.pt"


def train_ocr(pns, mfrs, seed=0, steps=400, bs=32, use_cache=True):
    """CTC needs ~2500 steps on CPU, so a locally trained checkpoint is cached in ml/cache and re-evaluated on FRESH renders each call (steps=0 skips training)."""
    rng = np.random.default_rng(seed); torch.manual_seed(seed); m = CRNN()
    if use_cache and CACHE.exists():
        m.load_state_dict(torch.load(CACHE, weights_only=True)); steps = 0
    opt = torch.optim.Adam(m.parameters(), lr=3e-3); ctc = nn.CTCLoss(blank=0, zero_infinity=True)
    for st in range(steps):
        lines = [l for _ in range(bs // 5 + 1) for l in _rand_lines(pns, mfrs, rng)][:bs]
        x = torch.tensor(np.stack([render_line(l, rng) for l in lines]).astype(np.float32) / 255.0)[:, None]; x = 1 - x
        tg = torch.tensor([C2I[c] for l in lines for c in l]); tl = torch.tensor([len(l) for l in lines]); lp = m(x); il = torch.full((len(lines),), lp.shape[1], dtype=torch.long)
        loss = ctc(lp.permute(1, 0, 2), tg, il, tl); opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(m.parameters(), 5.0); opt.step()
        if steps >= 1500 and (st + 1) % 500 == 0:
            print('step', st + 1, 'loss', float(loss), flush=True)
        for g in opt.param_groups: g["lr"] = 3e-3 * (0.15 + 0.85 * (1 - st / steps))
    if steps > 1500: CACHE.parent.mkdir(exist_ok=True); torch.save(m.state_dict(), CACHE)
    m.eval(); trng = np.random.default_rng(seed + 999); lines = [l for _ in range(80) for l in _rand_lines(pns, mfrs, trng)]
    x = 1 - torch.tensor(np.stack([render_line(l, trng) for l in lines]).astype(np.float32) / 255.0)[:, None]
    with torch.no_grad(): pr = ctc_decode(m(x))
    cer = sum(edit_distance(p, l) for p, l in zip(pr, lines)) / sum(len(l) for l in lines)
    ok = tot = 0
    for _ in range(40):  # end to end: render a whole certificate, segment it, read it, parse the fields
        ls = _rand_lines(pns, mfrs, trng); got = parse_cert(ocr_image(m, np.asarray(render_certificate(ls, trng).convert("L"))), ); want = parse_cert(ls); ok += sum(got.get(k) == v for k, v in want.items()); tot += len(want)
    return m, {"cer": float(cer), "cert_field_exact": ok / max(tot, 1), "n_test_certs": 40, "line_exact": float(np.mean([p == l for p, l in zip(pr, lines)])), "n_test_lines": len(lines), "steps": steps, "from_cache": bool(use_cache and CACHE.exists() and steps == 0), "note": "synthetic rendered certificate lines"}


def segment_lines(gray):
    """gray: 2-D uint8 (dark text on light). Returns list of (IH, IW) float arrays (ink=1) from horizontal ink projection."""
    g = np.asarray(gray, np.float32); ink = g < (g.mean() - 25); rows = ink.sum(1) > 0; bands, start = [], None
    for i, r in enumerate(list(rows) + [False]):
        if r and start is None: start = i
        if not r and start is not None:
            if i - start >= 6: bands.append((start, i))
            start = None
    out = []
    for a, b in bands[:12]:
        cols = np.where(ink[a:b].sum(0) > 0)[0]; x0 = cols.min(); band = g[a:b, x0:x0 + IW - 6]
        canvas = np.full((IH, IW), 255.0, np.float32); h = min(band.shape[0], IH); oy = max((IH - h) // 2, 0); canvas[oy:oy + h, 6:6 + band.shape[1]] = band[:h]; out.append(1 - canvas / 255.0)
    return out


def ocr_image(m, gray):
    ls = segment_lines(gray)
    if not ls: return []
    with torch.no_grad(): return ctc_decode(m(torch.tensor(np.stack(ls))[:, None].float()))


def render_certificate(lines, rng=None):
    from PIL import Image
    rows = [render_line(l, rng, noise=rng is not None) for l in lines]; gap = np.full((14, IW), 255, np.uint8)
    return Image.fromarray(np.vstack([np.vstack([r, gap]) for r in rows]))


def parse_cert(lines):
    f = {}
    for l in lines:
        for k, pat in (("pn", r"P/?N\s*[:\-]?\s*(\S+)"), ("sn", r"S/?N\s*[:\-]?\s*(\d+)"), ("mfr", r"MFR\s*[:\-]?\s*(\S+)"), ("date", r"DATE\s*[:\-]?\s*(\d{4}-\d{2}-\d{2})"), ("cond", r"COND\s*[:\-]?\s*(\S+)")):
            mm = re.match(pat, l.strip())
            if mm and k not in f: f[k] = mm.group(1)
    return f


# ------------------------------------------------------------------ suspect part detector
SUS_FEATS = ["pn_exact", "pn_edit", "mfr_match", "date_gap_days", "sn_ok", "fields_missing", "cond_known"]


def cert_features(f, expect_pn, expect_mfr, received_day):
    dd = None
    try: dd = (date.fromisoformat(f["date"]) - (EPOCH0 + timedelta(days=int(received_day)))).days
    except Exception:  # noqa: BLE001 - unreadable date is itself a signal
        dd = 9999
    pn = f.get("pn", ""); return [float(pn == expect_pn), float(edit_distance(pn, expect_pn)), float(f.get("mfr", "") == expect_mfr), float(dd), float(bool(re.fullmatch(r"\d{6}", f.get("sn", "")))),
                                  float(5 - len(f)), float(f.get("cond", "") in ("NEW", "OH", "SV", "AR"))]


def train_suspect(records, seed=0):
    """records: [(pn, mfr, received_day)] from real POs. Generates genuine and tampered certificates; genuine ones get OCR-like character noise."""
    import lightgbm as lgb
    from .common import auc
    rng = np.random.default_rng(seed); X, y = [], []
    for _ in range(3000):
        pn, mfr, rd = records[int(rng.integers(len(records)))]; f = {"pn": pn.upper(), "sn": str(int(rng.integers(100000, 999999))), "mfr": mfr.upper(), "cond": str(rng.choice(["NEW", "OH", "SV", "AR"])),
                                                                     "date": (EPOCH0 + timedelta(days=int(rd) - int(rng.integers(0, 365)))).isoformat()}
        bad = rng.random() < 0.35
        if rng.random() < 0.25:  # OCR noise on any certificate
            s = list(f["pn"]); i = int(rng.integers(len(s))); s[i] = str(rng.choice(list("0O1I8B5S"))); f["pn"] = "".join(s) if not bad else f["pn"]
        if bad:
            k = int(rng.integers(5))
            if k == 0: f["pn"] = records[int(rng.integers(len(records)))][0].upper()
            elif k == 1: f["mfr"] = "SUP-" + str(int(rng.integers(1000, 9999)))
            elif k == 2: f["date"] = (EPOCH0 + timedelta(days=int(rd) + int(rng.integers(5, 400)))).isoformat()
            elif k == 3: f["sn"] = str(int(rng.integers(10, 999)))
            else: f.pop(str(rng.choice(["pn", "mfr", "date"])), None)
        X.append(cert_features(f, pn.upper(), mfr.upper(), rd)); y.append(int(bad))
    X, y = np.array(X, np.float32), np.array(y); a, b = int(len(y) * 0.7), int(len(y) * 0.85)
    m = lgb.train(dict(objective="binary", learning_rate=0.05, num_leaves=8, min_data_in_leaf=20, verbose=-1, seed=seed), lgb.Dataset(X[:a], y[:a]), 300, valid_sets=[lgb.Dataset(X[a:b], y[a:b])], callbacks=[lgb.early_stopping(30, verbose=False)])
    pr = m.predict(X[b:], num_iteration=m.best_iteration)
    return m, {"auc": float(auc(y[b:], pr)), "recall_at_5pct_fpr": float(((pr >= np.quantile(pr[y[b:] == 0], 0.95)) & (y[b:] == 1)).sum() / max((y[b:] == 1).sum(), 1)), "n_test": int(len(pr)), "note": "generated tampering patterns (BOOTSTRAP PRIOR)"}


# ------------------------------------------------------------------ copilot retriever scope threshold
OOD = ["what is the weather in chennai tomorrow", "write me a poem about the sea", "who won the cricket match", "how do i cook biryani", "translate hello into french", "tell me a joke", "what is the capital of france",
       "recommend a movie for tonight", "best phone to buy", "explain quantum physics", "how tall is mount everest", "give me stock tips"]
