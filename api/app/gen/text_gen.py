"""Defect-report text generator (BOOTSTRAP PRIOR, labelled): lexicon composition with learned-from-nothing noise.
Real FAA SDR text can replace it (Phase 7 loader). Noise (label confusion, dropout, typos) keeps the task non-trivial."""
import numpy as np

LABELS = ["crack", "leak", "wear", "corrosion", "electrical", "vibration"]
SYM = {
    "crack": ["crack found near", "fatigue cracking at", "linear indication on", "hairline fracture of"],
    "leak": ["fluid seepage from", "oil leak at", "fuel weeping around", "seal leakage on"],
    "wear": ["excessive wear on", "fretting damage to", "worn beyond limits at", "abrasion marks on"],
    "corrosion": ["pitting corrosion on", "surface oxidation at", "corrosion product under", "galvanic attack near"],
    "electrical": ["intermittent signal fault on", "short circuit in", "connector arcing at", "sensor reading erratic from"],
    "vibration": ["high vibration reported from", "imbalance suspected at", "resonance noted on", "bearing noise from"],
}
OBS = {
    "crack": ["dye penetrant confirmed it", "visible under borescope", "growth between inspections"],
    "leak": ["fluid pooled below the unit", "pressure drop recorded in flight", "staining on the casing"],
    "wear": ["measured outside the manual limit", "tolerance exceeded at overhaul", "clearance out of range"],
    "corrosion": ["found during scheduled check", "coating breakdown visible", "scale removed during cleaning"],
    "electrical": ["fault code stored by the monitor", "continuity test failed", "harness pinout checked"],
    "vibration": ["trend rising over several cycles", "exceeded alert level on the monitor", "balance check failed"],
}
ACT = ["part removed from service", "replaced at next check", "reported to the manufacturer", "deferred per minimum equipment list", "sent to the repair shop"]
GENERIC = ["no further findings", "operator notified", "records updated", "aircraft released after rectification"]


def make_report(label: str, family: str, rng: np.random.Generator) -> str:
    # independent label confusion in BOTH sentences (25% each) so the task has a realistic noise ceiling
    sym_l = label if rng.random() > 0.25 else str(rng.choice(LABELS))
    obs_l = label if rng.random() > 0.25 else str(rng.choice(LABELS))
    parts = [f"{rng.choice(SYM[sym_l])} {family}", str(rng.choice(OBS[obs_l])), str(rng.choice(ACT))]
    if rng.random() < 0.5:
        parts.append(str(rng.choice(GENERIC)))
    words = " . ".join(parts).split()
    words = [w for w in words if rng.random() > 0.05]
    out = []
    for w in words:
        if len(w) > 4 and rng.random() < 0.03:
            i = int(rng.integers(1, len(w) - 2)); w = w[:i] + w[i + 1] + w[i] + w[i + 2:]
        out.append(w)
    return " ".join(out)
