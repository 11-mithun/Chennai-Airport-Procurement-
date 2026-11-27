#!/usr/bin/env python3
"""Checks for real public data in api/data_public/. No URLs are hard-coded because hosting links change;
download these yourself and drop them in api/data_public/ (the generators auto-detect and fit to them):
  - NASA C-MAPSS turbofan degradation data: files train_FD001.txt ... train_FD004.txt (NASA Prognostics Data Repository)
  - (Phase 3+) FAA Service Difficulty Reports export (CSV), FRED/LME-style commodity CSVs, UN Comtrade CSVs
Without them the stack runs on a labelled 'bootstrap' prior corpus (see docs/DATA_ML.md)."""
from pathlib import Path
d = Path(__file__).resolve().parent.parent / "api" / "data_public"
d.mkdir(exist_ok=True)
found = sorted(p.name for p in d.glob("*"))
print("data_public contains:", found or "nothing yet")
print("C-MAPSS present:", any(n.startswith("train_FD00") for n in found))
