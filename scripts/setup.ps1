# One-time local setup (Windows PowerShell). Run from repo root: .\scripts\setup.ps1
$ErrorActionPreference = "Stop"
python -m venv api\.venv
api\.venv\Scripts\python -m pip install --upgrade pip
api\.venv\Scripts\pip install -r api\requirements-dev.txt
api\.venv\Scripts\pip-audit -r api\requirements.txt
if (-not (Test-Path api\.env)) {
  Copy-Item api\.env.example api\.env
  $secret = api\.venv\Scripts\python -c "import secrets;print(secrets.token_hex(32))"
  (Get-Content api\.env) -replace '^JWT_SECRET=.*', "JWT_SECRET=$secret" | Set-Content api\.env
}
Push-Location web; npm ci; if ($LASTEXITCODE -ne 0) { npm install }; npm audit --audit-level=high; Pop-Location
Write-Host 'No password prompt. The first run of the API (python run.py) creates a local demo account and shows it on the login page. For your own admin set MAA_ADMIN_USER and MAA_ADMIN_PASSWORD (12+ characters) before that first run.'
