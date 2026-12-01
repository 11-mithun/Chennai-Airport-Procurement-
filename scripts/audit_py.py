#!/usr/bin/env python3
"""pip-audit wrapper: checks every Python dependency (api/requirements-dev.txt includes api/requirements.txt, so this covers what ships and the test tooling)
and fails on ANY known advisory.

Run it from the repo root with the API virtual environment active (any venv name, Windows, macOS or Linux):   python scripts/audit_py.py
It uses the active Python (python -m pip_audit), which is installed by:   pip install -r api/requirements-dev.txt
"""
import json
import subprocess
import sys
from pathlib import Path

REQ = Path(__file__).resolve().parent.parent / "api" / "requirements-dev.txt"


def main() -> int:
    p = subprocess.run([sys.executable, "-m", "pip_audit", "-r", str(REQ), "-f", "json"], capture_output=True, text=True)
    try:
        deps = json.loads(p.stdout)["dependencies"]
    except (ValueError, KeyError):
        print(f"pip-audit did not produce a report. Is it installed in this environment (pip install -r api/requirements-dev.txt)?\n{p.stderr[-800:]}")
        return 2
    bad = [f"{d['name']} {d['version']} {v['id']} fix={v.get('fix_versions')}" for d in deps for v in d.get("vulns", [])]
    print(f"pip-audit: {len(deps)} packages checked, {len(bad)} advisories")
    for b in bad[:30]:
        print("  " + b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
