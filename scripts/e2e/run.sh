#!/usr/bin/env bash
# Live E2E: starts the API fixture (about 2 min to train), builds the web app against it, starts it, runs the checks, stops both. Needs internet only for Google Fonts (set NEXT_FONT_GOOGLE_MOCKED_RESPONSES offline).
set -euo pipefail
cd "$(dirname "$0")/../.."
( cd api && .venv/bin/python ../scripts/e2e/server.py > /tmp/e2e_api.log 2>&1 ) & API=$!
trap 'kill $API $WEB 2>/dev/null || true' EXIT
until grep -q READY /tmp/e2e_api.log 2>/dev/null; do sleep 5; done
( cd web && API_ORIGIN=http://127.0.0.1:5100 npx next build >/tmp/e2e_build.log 2>&1 && API_ORIGIN=http://127.0.0.1:5100 npx next start -p 3100 >/tmp/e2e_web.log 2>&1 ) & WEB=$!
until curl -sf http://127.0.0.1:3100/api/health >/dev/null 2>&1; do sleep 3; done
( cd api && .venv/bin/python ../scripts/e2e/client.py )
