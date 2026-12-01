"""python -m app.cli create-admin          (prompts for a password; nothing is hard-coded)
python -m app.cli bootstrap [--quick]    generate the world (400 days of history), train every model, score once. Re-runnable: skips the world if it exists.
python -m app.cli backup [--dir D] [--keep N]   copy the database to api/backups (safe while the API runs); keeps the newest N (default 10, 0 = keep all)"""
import datetime
import getpass
import os
import re
import sqlite3
import sys
from pathlib import Path
from . import create_app
from .auth import hash_password
from .config import Config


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


_BACKUP_RE = re.compile(r"^maa-(\d{8}-\d{6})(?:-(\d+))?\.sqlite$")


def _backup_key(name: str) -> tuple[str, int]:
    m = _BACKUP_RE.match(name)
    return (m.group(1), int(m.group(2) or 1)) if m else ("", 0)


def make_backup(db_path: str, out_dir: str, keep: int = 10) -> Path:
    """Write a consistent copy of the database (safe while the API is running), check it, then delete the oldest backups beyond `keep` (0 = keep all).
    Only files this function made (maa-YYYYMMDD-HHMMSS[-n].sqlite) are ever deleted, and never the backup just written."""
    src = Path(db_path)
    if not src.is_file():
        raise FileNotFoundError(f"no database at {src}")
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    n = max([_backup_key(p.name)[1] for p in out.iterdir() if _backup_key(p.name)[0] == stamp], default=0) + 1
    dest = out / (f"maa-{stamp}.sqlite" if n == 1 else f"maa-{stamp}-{n}.sqlite")
    source = sqlite3.connect(str(src), timeout=30)
    try:
        target = sqlite3.connect(str(dest))
        try:
            source.backup(target)
        finally:
            target.close()
    finally:
        source.close()
    check = sqlite3.connect(str(dest))
    try:
        verdict = check.execute("PRAGMA quick_check").fetchone()[0]
    finally:
        check.close()
    if verdict != "ok":
        dest.unlink(missing_ok=True)
        raise RuntimeError(f"the copy did not pass the integrity check ({verdict}) and was removed")
    if keep > 0:
        older = sorted((p for p in out.iterdir() if _BACKUP_RE.match(p.name) and p != dest), key=lambda p: _backup_key(p.name))
        for old in older[:max(len(older) + 1 - keep, 0)]:
            old.unlink()
    return dest


def backup_cmd(argv: list[str]) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m app.cli backup", description="Copy the database to a backup file. Safe while the API is running.")
    ap.add_argument("--dir", default=Config.BACKUP_DIR, help="where to put the backup (default: api/backups)")
    ap.add_argument("--keep", type=int, default=10, help="how many backups to keep; the oldest are deleted, 0 keeps all (default: 10)")
    a = ap.parse_args(argv)
    if a.keep < 0:
        ap.error("--keep must be 0 or more")
    try:
        dest = make_backup(Config.DB_PATH, a.dir, a.keep)
    except (FileNotFoundError, RuntimeError, sqlite3.Error) as exc:
        print(f"backup failed: {exc}")
        return 1
    print(f"backup written: {dest} ({dest.stat().st_size / 1e6:.1f} MB)")
    return 0


def main() -> int:
    if len(sys.argv) >= 2 and sys.argv[1] == "bootstrap":
        return bootstrap("--quick" in sys.argv)
    if len(sys.argv) >= 2 and sys.argv[1] == "backup":
        return backup_cmd(sys.argv[2:])
    if len(sys.argv) < 2 or sys.argv[1] != "create-admin":
        print("usage: python -m app.cli create-admin | python -m app.cli bootstrap [--quick] | python -m app.cli backup [--dir D] [--keep N]")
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
