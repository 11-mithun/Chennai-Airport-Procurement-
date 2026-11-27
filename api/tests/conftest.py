import pytest
from app import create_app, limiter
from app.auth import hash_password

H = {"X-MAA-Client": "web"}
PW = "correct-horse-battery"


@pytest.fixture(scope="session")
def pw_hash():
    return hash_password(PW)


@pytest.fixture()
def app(tmp_path, pw_hash):
    a = create_app({"TESTING": True, "DB_PATH": str(tmp_path / "t.sqlite"), "RATELIMIT_ENABLED": False,
                    "SIM_RUN_THREAD": False, "RESCORE_THREAD": False, "PUBLIC_DIR": str(tmp_path / "pub")})
    limiter.enabled = False
    w = a.extensions["writer"]
    for name, role in [("root", "admin"), ("bob", "buyer"), ("aud", "auditor"), ("quin", "quality_lead")]:
        w.submit(lambda c, n=name, r=role: c.execute(
            "INSERT INTO users(username,password_hash,role) VALUES (?,?,?)", (n, pw_hash, r)))
    yield a
    w.close()


@pytest.fixture()
def login(app):
    def _login(name):
        c = app.test_client()
        r = c.post("/api/auth/login", json={"username": name, "password": PW}, headers=H)
        assert r.status_code == 200
        return c
    return _login
