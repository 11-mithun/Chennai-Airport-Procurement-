# Smoke / acceptance test
Offline: `bash scripts/test_all.sh` (pytest, tsc, vitest, audits).
Live: start `scripts/dev.sh`, then `SMOKE_USER=<admin> SMOKE_PASS=<pw> python scripts/smoke_test.py`.
Manual checklist per phase: login/logout; each role sees only permitted actions; call `/api/control/start` twice (second = 409); open `/themes` and confirm six distinct palettes and fonts; kill and restart API (state persists); open two browsers and confirm a write in one appears in the other via SSE.
Later phases add Playwright specs under `web/tests/e2e` (one per page: loads, performs its user action, sees the live update, role restrictions hold).
