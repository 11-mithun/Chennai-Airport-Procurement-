"""python -m app.cli create-admin          (prompts for a password; nothing is hard-coded)
python -m app.cli bootstrap [--quick]    generate the world (400 days of history), train every model, score once. Re-runnable: skips the world if it exists."""
import getpass
import os
import sys
from . import create_app
from .auth import hash_password


def prepare(app, quick: bool, train: bool = True, retrain: bool = False, speed: int = 1) -> None:
    """Seed the world if it does not exist, train the models if none are in production (or retrain), and score the fleet once. Safe to re-run."""
    from .ml.train import train_all
    w = app.extensions["writer"]

    def _claim(conn):
        cur = conn.execute("UPDATE runtime_state SET value='1' WHERE key='generator_started' AND value='0'")
        if cur.rowcount == 1:
            conn.execute("INSERT OR REPLACE INTO runtime_state(key,value) VALUES ('generator_config',?)", (f"speed={speed}",))
        return cur.rowcount == 1
    if w.submit(_claim):
        print("[1/3] Seeding data: suppliers, parts, engines and 400 days of history...", flush=True); app.extensions["sim"].start(speed, run_thread=False)
    else:
        print("[1/3] Data already seeded: skipped", flush=True)
    n_models = w.submit(lambda c: c.execute("SELECT COUNT(*) FROM model_registry WHERE stage='production'").fetchone()[0])
    if train and (retrain or n_models == 0):
        print(f"[2/3] Training models ({'quick' if quick else 'full'} configuration); this takes a few minutes...", flush=True); train_all(app, quick=quick)
        print("[3/3] Scoring the fleet with the new models...", flush=True); app.extensions["rescorer"].run()
    else:
        print(f"[2/3] Models: {n_models} in production, training skipped", flush=True)


def bootstrap(quick: bool, speed: int = 1) -> int:
    app = create_app({"SIM_RUN_THREAD": False, "RESCORE_THREAD": False}); prepare(app, quick, True, False, speed)
    print("done. Start the API with: python run.py"); return 0


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "bootstrap":
        return bootstrap("--quick" in sys.argv)
    if len(sys.argv) < 2 or sys.argv[1] != "create-admin":
        print("usage: python -m app.cli create-admin | python -m app.cli bootstrap [--quick]")
        return 2
    username = input("Admin username: ").strip()
    pw = os.environ.get("MAA_ADMIN_PASSWORD") or getpass.getpass("Password (min 12 chars): ")  # the environment variable skips the prompt
    if not os.environ.get("MAA_ADMIN_PASSWORD") and pw != getpass.getpass("Repeat password: "):
        print("passwords differ")
        return 1
    app = create_app()
    app.extensions["writer"].submit(lambda c: c.execute(
        "INSERT INTO users(username,password_hash,role) VALUES (?,?,'admin')", (username, hash_password(pw))))
    print("admin created")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
