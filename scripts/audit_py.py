#!/usr/bin/env python3
"""pip-audit wrapper. Fails on ANY advisory, except Pillow advisories when ALLOW_PILLOW_ADVISORY=1 (see docs/SECURITY.md: they are fixed only in 13.0.0,
which is inside the 14-day release quarantine until 2026-10-30). Remove the exception when Pillow is bumped. Run from the repo root with api/.venv."""
import json, os, subprocess, sys
exe = os.path.join("api", ".venv", "bin", "pip-audit")
out = subprocess.run([exe, "-r", "api/requirements.txt", "-f", "json"], capture_output=True, text=True).stdout
deps = json.loads(out)["dependencies"]; allow = os.environ.get("ALLOW_PILLOW_ADVISORY") == "1"; bad, waived = [], 0
for d in deps:
    for v in d.get("vulns", []):
        if allow and d["name"].lower() == "pillow": waived += 1
        else: bad.append(f"{d['name']} {d['version']} {v['id']} fix={v.get('fix_versions')}")
print(f"pip-audit: {len(bad)} unwaived advisories, {waived} waived (Pillow, ALLOW_PILLOW_ADVISORY)"); [print("  " + b) for b in bad[:20]]
sys.exit(1 if bad else 0)
