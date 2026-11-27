"""First-run account creation in run.py: no terminal prompts, demo account only for local use, production never keeps it."""
import pytest
from app import create_app, limiter
import run
from .conftest import H, PW


def fresh(tmp_path, env="development"):
    a = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "f.sqlite"), "RATELIMIT_ENABLED": False, "SIM_RUN_THREAD": False, "RESCORE_THREAD": False, "PUBLIC_DIR": str(tmp_path / "pub"), "ENV": env})
    limiter.enabled = False; return a


def users(a): return {r["username"]: r["active"] for r in a.extensions["writer"].submit(lambda c: [dict(x) for x in c.execute("SELECT username, active FROM users").fetchall()])}
def hint(a): return a.extensions["writer"].submit(lambda c: c.execute("SELECT value FROM runtime_state WHERE key='demo_hint'").fetchone())


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for k in ("MAA_ADMIN_USER", "MAA_ADMIN_PASSWORD", "MAA_DEMO_PASSWORD"): monkeypatch.delenv(k, raising=False)


def test_local_first_run_creates_a_demo_admin_without_any_prompt(tmp_path, capsys):
    a = fresh(tmp_path); run.ensure_admin(a)
    assert users(a) == {"demo": 1} and "Demo-Pass-2026" in capsys.readouterr().out
    c = a.test_client(); assert c.get("/api/auth/demo-info").get_json()["username"] == "demo"
    assert c.post("/api/auth/login", json={"username": "demo", "password": "Demo-Pass-2026"}, headers=H).status_code == 200
    run.ensure_admin(a); assert users(a) == {"demo": 1}  # a second start changes nothing


def test_own_admin_from_environment_replaces_the_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("MAA_ADMIN_USER", "owner"); monkeypatch.setenv("MAA_ADMIN_PASSWORD", PW)
    a = fresh(tmp_path); run.ensure_admin(a); assert users(a) == {"owner": 1} and hint(a) is None


def test_short_environment_password_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("MAA_ADMIN_USER", "owner"); monkeypatch.setenv("MAA_ADMIN_PASSWORD", "short")
    with pytest.raises(SystemExit): run.ensure_admin(fresh(tmp_path))


def test_production_needs_a_real_admin_and_never_makes_a_demo(tmp_path):
    a = fresh(tmp_path, "production")
    with pytest.raises(SystemExit): run.ensure_admin(a)
    assert users(a) == {} and hint(a) is None


def test_production_start_turns_a_leftover_demo_off(tmp_path, monkeypatch):
    a = fresh(tmp_path); run.ensure_admin(a); assert users(a) == {"demo": 1}  # made locally
    a.config["ENV"] = "production"
    with pytest.raises(SystemExit): run.ensure_admin(a)  # only the demo admin exists: a real one is required first
    monkeypatch.setenv("MAA_ADMIN_USER", "owner"); monkeypatch.setenv("MAA_ADMIN_PASSWORD", PW); run.ensure_admin(a)
    assert users(a) == {"demo": 0, "owner": 1} and hint(a) is None
    assert a.test_client().post("/api/auth/login", json={"username": "demo", "password": "Demo-Pass-2026"}, headers=H).status_code == 401
