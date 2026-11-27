"""Live E2E fixture: builds a quick-trained world in a temp dir and serves the API on 127.0.0.1:5100 (waitress). Run from api/: python ../scripts/e2e/server.py"""
import pathlib, sys, tempfile
sys.path.insert(0, str(pathlib.Path.cwd()))
from app import create_app, limiter
from app.auth import hash_password
from app.ml.train import train_all
from tests.conftest import PW
from tests.test_domain import ROLES

d = pathlib.Path(tempfile.mkdtemp())
app = create_app({"TESTING": True, "DB_PATH": str(d / "d.sqlite"), "RATELIMIT_ENABLED": False, "SIM_RUN_THREAD": False, "RESCORE_THREAD": False, "PUBLIC_DIR": str(d / "pub"), "MODELS_DIR": str(d / "models")})
limiter.enabled = False; w = app.extensions["writer"]; pw = hash_password(PW)
for n, r in ROLES.items(): w.submit(lambda c, n=n, r=r: c.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,?)", (n, pw, r)))
w.submit(lambda c: c.execute("UPDATE runtime_state SET value='1' WHERE key='generator_started'")); app.extensions["sim"].start(1, run_thread=False)
train_all(app, quick=True, models_dir=str(d / "models")); app.extensions["rescorer"].run(); print("READY", flush=True)
from waitress import serve
serve(app, host="127.0.0.1", port=5100, threads=8)
