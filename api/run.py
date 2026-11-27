"""One command for the whole backend:  python run.py [--quick] [--no-train] [--retrain] [--port N]

First run: creates api/.env (with a random JWT secret), asks for an admin username and password, seeds the data, trains the models, scores the fleet and starts the server.
Later runs: just start the server (and resume the simulator). Non-interactive: set MAA_ADMIN_USER and MAA_ADMIN_PASSWORD (12+ characters) first.
(There is no app.py on purpose: a file called app.py would clash with the app/ package.)"""
import argparse
import os
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def ensure_env() -> None:
    env, example = ROOT / ".env", ROOT / ".env.example"
    if not env.exists():
        shutil.copy(example, env); print("created api/.env")
    lines = env.read_text().splitlines(); out, changed = [], False
    for ln in lines:
        if ln.startswith("JWT_SECRET=") and not ln.split("=", 1)[1].strip(): ln = f"JWT_SECRET={secrets.token_hex(32)}"; changed = True
        out.append(ln)
    if changed: env.write_text("\n".join(out) + "\n"); print("generated a random JWT_SECRET in api/.env")


def ensure_admin(app) -> None:
    """No questions are asked in the terminal.
    Local use: the first run creates a demo admin (shown on the login page and printed below). Set MAA_ADMIN_USER and MAA_ADMIN_PASSWORD (12+ characters) before the first run to use your own admin instead.
    Production (MAA_ENV=production): no demo account is ever created, MAA_ADMIN_USER and MAA_ADMIN_PASSWORD are required when there is no real admin yet, and a demo account left over from local use is turned off.
    More accounts are made inside the app (Airline & team > Team accounts)."""
    import json
    from app.auth import hash_password
    w = app.extensions["writer"]; prod = app.config["ENV"] == "production"
    user, pw = os.environ.get("MAA_ADMIN_USER"), os.environ.get("MAA_ADMIN_PASSWORD")
    if (user or pw) and (len(user or "") < 3 or len(pw or "") < 12): sys.exit("MAA_ADMIN_USER needs 3+ characters and MAA_ADMIN_PASSWORD 12+ characters")
    def read(c):
        h = c.execute("SELECT value FROM runtime_state WHERE key='demo_hint'").fetchone(); demo = json.loads(h[0])["username"] if h else None
        real = c.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND username IS NOT ?", (demo,)).fetchone()[0]
        any_admin = c.execute("SELECT COUNT(*) FROM users WHERE role='admin'").fetchone()[0]
        return demo, real, any_admin
    demo, real, any_admin = w.submit(read)
    if prod and real == 0 and not (user and pw):
        sys.exit("MAA_ENV=production: there is no real admin yet. Set MAA_ADMIN_USER (3+ characters) and MAA_ADMIN_PASSWORD (12+ characters), then run again. The local demo account is turned off in production.")
    if user and pw and not w.submit(lambda c: c.execute("SELECT 1 FROM users WHERE username=?", (user,)).fetchone()):
        w.submit(lambda c: c.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,'admin')", (user, hash_password(pw)))); print(f"admin '{user}' created")
    elif not prod and not any_admin:
        user, pw = "demo", os.environ.get("MAA_DEMO_PASSWORD", "Demo-Pass-2026")
        if len(pw) < 12: sys.exit("MAA_DEMO_PASSWORD needs 12+ characters")
        def _w(c):
            c.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,'admin')", (user, hash_password(pw)))
            c.execute("INSERT INTO runtime_state(key,value) VALUES ('demo_hint',?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (json.dumps({"username": user, "password": pw}),))
        w.submit(_w); print(f"\nDemo admin created.  Username: {user}   Password: {pw}\n(local use only; change it or add real accounts in the app under Airline & team > Team accounts)\n")
    if prod and demo:  # leftover local demo account: off, and its password hint removed
        def off(c):
            c.execute("UPDATE users SET active=0 WHERE username=?", (demo,)); c.execute("DELETE FROM runtime_state WHERE key='demo_hint'")
        w.submit(off); print(f"demo account '{demo}' turned off for production")


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--quick", action="store_true", help="fast, smaller model training"); ap.add_argument("--no-train", action="store_true"); ap.add_argument("--retrain", action="store_true")
    ap.add_argument("--port", type=int); a = ap.parse_args()
    if sys.version_info < (3, 10): sys.exit(f"Python 3.10 or newer is required (you have {sys.version.split()[0]}).")
    try: import waitress, flask, torch, numpy, scipy, lightgbm  # noqa: F401
    except ModuleNotFoundError as e: sys.exit(f"Missing package '{e.name}'. Activate the virtual environment, then run:  pip install -r requirements.txt  (and check it finished without red ERROR lines).")
    ensure_env(); os.chdir(ROOT)
    from waitress import serve
    from app import create_app
    from app.cli import prepare
    from app.config import Config
    from wsgi import resume
    app = create_app(); ensure_admin(app); prepare(app, a.quick, not a.no_train, a.retrain)
    resume(app); port = a.port or Config.PORT
    print(f"\nBackend ready: http://127.0.0.1:{port}  (health: /api/health). Start the frontend in another terminal and open http://127.0.0.1:3000"); serve(app, host=Config.HOST, port=port, threads=16); return 0


if __name__ == "__main__":
    raise SystemExit(main())
