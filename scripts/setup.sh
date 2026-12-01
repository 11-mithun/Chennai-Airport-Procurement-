#!/usr/bin/env bash
# One-time local setup (Linux/macOS/WSL). Creates venv, installs pinned deps, audits, generates api/.env.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v python3 >/dev/null || { echo "Python 3.11+ required"; exit 1; }
python3 -c 'import sys; assert sys.version_info>=(3,11), "Python 3.11+ required"'
command -v node >/dev/null || { echo "Node 22.22+ (or 24.15+, 26+) required"; exit 1; }
python3 -m venv api/.venv
api/.venv/bin/python -m pip install --upgrade pip
api/.venv/bin/pip install -r api/requirements-dev.txt
api/.venv/bin/pip-audit -r api/requirements.txt || echo "WARN: review pip-audit findings above"
if [ ! -f api/.env ]; then
  cp api/.env.example api/.env
  SECRET=$(api/.venv/bin/python -c 'import secrets;print(secrets.token_hex(32))')
  sed -i.bak "s/^JWT_SECRET=.*/JWT_SECRET=$SECRET/" api/.env && rm -f api/.env.bak
  echo "Generated api/.env with a fresh JWT_SECRET"
fi
( cd web && npm ci || npm install; npm audit --audit-level=high )
echo "No password prompt. The first run of the API (python run.py) creates a local demo account and shows it on the login page."
echo "For your own admin, set MAA_ADMIN_USER and MAA_ADMIN_PASSWORD (12+ characters) before that first run."
echo "Setup done. Run: scripts/dev.sh"
