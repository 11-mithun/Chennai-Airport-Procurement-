import sqlite3
import pytest
from .conftest import H, PW


def test_health_and_security_headers(app):
    r = app.test_client().get("/api/health")
    assert r.json == {"status": "ok"}
    assert r.headers["X-Frame-Options"] == "DENY" and r.headers["X-Content-Type-Options"] == "nosniff"


def test_login_failures_and_csrf_header(app):
    c = app.test_client()
    assert c.post("/api/auth/login", json={"username": "root", "password": "x"}).status_code == 400
    assert c.post("/api/auth/login", json={"username": "root", "password": "bad"}, headers=H).status_code == 401
    assert c.post("/api/auth/login", json={"username": "ghost", "password": "bad"}, headers=H).status_code == 401


def test_me_and_cookie_flags(app):
    c = app.test_client()
    assert c.get("/api/auth/me").status_code == 401
    r = c.post("/api/auth/login", json={"username": "root", "password": PW}, headers=H)
    cookie = r.headers["Set-Cookie"]
    assert "HttpOnly" in cookie and "SameSite=Strict" in cookie
    assert c.get("/api/auth/me").json["role"] == "admin"


def test_rbac_matrix(login):
    assert login("bob").get("/api/users").status_code == 403
    assert login("aud").get("/api/users").status_code == 403
    assert login("root").get("/api/users").status_code == 200
    assert login("bob").post("/api/control/start", json={"speed": 1}, headers=H).status_code == 403
    assert login("quin").get("/api/control/status").status_code == 200


def test_unauthenticated_blocked(app):
    c = app.test_client()
    assert c.get("/api/users").status_code == 401
    assert c.get("/api/events/stream").status_code == 401


def test_generator_start_is_one_time(login):
    c = login("root")
    assert c.post("/api/control/start", json={"speed": 7}, headers=H).status_code == 400
    assert c.post("/api/control/start", json={"speed": 2}, headers=H).status_code == 200
    assert c.post("/api/control/start", json={"speed": 2}, headers=H).status_code == 409
    assert c.get("/api/control/status").json["started"] is True


def test_user_creation_rules(login):
    c = login("root")
    assert c.post("/api/users", json={"username": "n1", "role": "buyer", "password": "short"}, headers=H).status_code == 400
    assert c.post("/api/users", json={"username": "n1", "role": "wizard", "password": "long-enough-pass"}, headers=H).status_code == 400
    assert c.post("/api/users", json={"username": "n1", "role": "buyer", "password": "long-enough-pass"}, headers=H).status_code == 201
    assert c.post("/api/users", json={"username": "N1", "role": "buyer", "password": "long-enough-pass"}, headers=H).status_code == 409


def test_events_are_append_only(app):
    from app.events import append_event
    w = app.extensions["writer"]
    append_event(w, app.extensions["hub"], "t", "x", "system")
    with pytest.raises(sqlite3.DatabaseError):
        w.submit(lambda c: c.execute("UPDATE events SET type='y'"))
    with pytest.raises(sqlite3.DatabaseError):
        w.submit(lambda c: c.execute("DELETE FROM events"))


def test_deactivated_user_loses_access(app, login):
    c = login("bob")
    app.extensions["writer"].submit(lambda cn: cn.execute("UPDATE users SET active=0 WHERE username='bob'"))
    assert c.get("/api/auth/me").status_code == 401
