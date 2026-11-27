#!/usr/bin/env bash
# Full offline test run: backend pytest + frontend typecheck + unit and accessibility tests + dependency audits.
# Optional live end-to-end run (API + web + SSE + CSP): RUN_E2E=1 scripts/test_all.sh   (about 5 minutes)
set -euo pipefail
cd "$(dirname "$0")/.."
( cd api && .venv/bin/python -m pytest -q )
( cd web && npm run typecheck && npm test && npm audit --audit-level=high )
# Fails on any advisory except (optionally) Pillow's, which are quarantined until 2026-10-30: ALLOW_PILLOW_ADVISORY=1 scripts/test_all.sh
api/.venv/bin/python scripts/audit_py.py
if [ "${RUN_E2E:-0}" = "1" ]; then scripts/e2e/run.sh; fi
echo "ALL OFFLINE TESTS PASSED"
