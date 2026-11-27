#!/usr/bin/env bash
# Starts API (127.0.0.1:5000) and web (127.0.0.1:3000). Ctrl-C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
( cd api && .venv/bin/python wsgi.py ) & API=$!
( cd web && npm run dev ) & WEB=$!
trap 'kill $API $WEB 2>/dev/null' EXIT INT TERM
wait
