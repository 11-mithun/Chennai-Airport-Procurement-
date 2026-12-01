"""Request ids, the access log and the database backup command."""
import logging
import sqlite3
import sys
from logging.handlers import RotatingFileHandler

import pytest

from app import cli, create_app, limiter
from app.config import Config
from app.db import connect, init_db
from .conftest import H, PW


def access_lines(caplog):
    return [r.getMessage() for r in caplog.records if r.name == "maa.access"]


def detach(*apps):
    """Remove the handlers a normal-mode create_app() added, so later tests are not affected."""
    for lg in [logging.getLogger("maa")] + [a.logger for a in apps]:
        for h in list(lg.handlers):
            if getattr(h, "_maa", None):
                lg.removeHandler(h)
                h.close()


def normal_app(tmp_path, log_dir):
    a = create_app({"TESTING": False, "JWT_SECRET": "s" * 40, "DB_PATH": str(tmp_path / "n.sqlite"), "LOG_DIR": str(log_dir), "RATELIMIT_ENABLED": False,
                    "SIM_RUN_THREAD": False, "RESCORE_THREAD": False, "PUBLIC_DIR": str(tmp_path / "pub")})
    limiter.enabled = False
    return a


# ---------- request ids and the access log ----------

def test_every_response_has_a_new_request_id(app):
    c = app.test_client()
    a, b = c.get("/api/health").headers["X-Request-Id"], c.get("/api/health").headers["X-Request-Id"]
    assert a != b and len(a) == 16 and set(a) <= set("0123456789abcdef")


def test_a_good_request_id_from_the_caller_is_kept_and_a_bad_one_is_replaced(app):
    c = app.test_client()
    assert c.get("/api/health", headers={"X-Request-Id": "trace-1234.abc"}).headers["X-Request-Id"] == "trace-1234.abc"
    for bad in ("short", "has spaces in it 123", "x" * 65, "semi;colon-12345"):
        got = c.get("/api/health", headers={"X-Request-Id": bad}).headers["X-Request-Id"]
        assert got != bad and len(got) == 16


def test_blocked_and_unknown_requests_get_an_id_too(app):
    c = app.test_client()
    blocked = c.post("/api/auth/login", json={"username": "root", "password": PW})  # no X-MAA-Client header: stopped by the CSRF guard
    assert blocked.status_code == 400 and blocked.headers.get("X-Request-Id")
    missing = c.get("/api/does-not-exist")
    assert missing.status_code == 404 and missing.headers.get("X-Request-Id")


def test_the_access_log_has_one_line_per_request_and_never_the_query_or_the_body(app, caplog):
    c = app.test_client()
    with caplog.at_level(logging.INFO, logger="maa.access"):
        c.post("/api/auth/login", json={"username": "root", "password": PW}, headers=H)
        c.get("/api/auth/me?token=SECRET-QUERY-VALUE")
    first, second = access_lines(caplog)
    assert first.startswith("POST /api/auth/login -> 200") and first.endswith("user=-")
    assert second.startswith("GET /api/auth/me -> 200") and not second.endswith("user=-")
    assert "SECRET-QUERY-VALUE" not in caplog.text and PW not in caplog.text


def test_health_checks_are_not_logged(app, caplog):
    with caplog.at_level(logging.INFO, logger="maa.access"):
        app.test_client().get("/api/health")
    assert access_lines(caplog) == []


def test_odd_characters_in_a_path_cannot_forge_log_lines(app, caplog):
    with caplog.at_level(logging.INFO, logger="maa.access"):
        app.test_client().get("/api/x%0AINFO%20forged%20line")
    (line,) = access_lines(caplog)
    assert "\n" not in line and line.startswith("GET /api/x?INFO")


def test_server_errors_are_logged_as_errors_and_keep_the_callers_request_id(app, caplog):
    @app.get("/api/boom")
    def boom():
        raise RuntimeError("test failure")
    app.config["PROPAGATE_EXCEPTIONS"] = False  # return a real 500 instead of re-raising into the test
    with caplog.at_level(logging.INFO):
        r = app.test_client().get("/api/boom", headers={"X-Request-Id": "trace-500-abc"})
    assert r.status_code == 500 and r.headers["X-Request-Id"] == "trace-500-abc"
    rec = [x for x in caplog.records if x.name == "maa.access"][0]
    assert rec.levelno == logging.ERROR and "-> 500" in rec.getMessage()


def test_tests_write_no_log_file(app):
    assert not [h for lg in (logging.getLogger("maa"), app.logger) for h in lg.handlers if isinstance(h, RotatingFileHandler)]


def test_in_normal_mode_the_log_goes_to_a_rotating_file_tagged_with_the_request_id(tmp_path):
    a = normal_app(tmp_path, tmp_path / "logs")
    try:
        a.test_client().get("/api/auth/me?x=SECRET-QUERY", headers={"X-Request-Id": "trace-file-0001"})
        for h in logging.getLogger("maa").handlers:
            h.flush()
        text = (tmp_path / "logs" / "maa-api.log").read_text(encoding="utf-8")
        assert "rid=trace-file-0001" in text and "GET /api/auth/me -> " in text and "SECRET-QUERY" not in text
    finally:
        detach(a)
        a.extensions["writer"].close()


def test_an_unwritable_log_folder_does_not_stop_the_api(tmp_path, capsys):
    blocker = tmp_path / "not-a-folder"
    blocker.write_text("a file where the log folder should be")
    a = normal_app(tmp_path, blocker / "logs")
    try:
        assert a.test_client().get("/api/health").status_code == 200
        assert "cannot write logs" in capsys.readouterr().out
    finally:
        detach(a)
        a.extensions["writer"].close()


# ---------- database backup ----------

def live_db(tmp_path):
    p = tmp_path / "live.sqlite"
    init_db(str(p))
    c = connect(str(p))  # WAL mode like the running API; it stays open, so the new row may still sit in the -wal file
    c.execute("INSERT INTO users(username,password_hash,role) VALUES ('alice','x','buyer')")
    return p, c


def test_backup_copies_everything_even_while_the_database_is_open(tmp_path):
    p, live = live_db(tmp_path)
    out = cli.make_backup(str(p), str(tmp_path / "bk"))
    assert out.parent == tmp_path / "bk" and out.name.startswith("maa-") and out.suffix == ".sqlite"
    copy = sqlite3.connect(str(out))
    try:
        assert copy.execute("SELECT username FROM users WHERE username='alice'").fetchone() == ("alice",)
        assert copy.execute("PRAGMA quick_check").fetchone()[0] == "ok"
    finally:
        copy.close()
        live.close()


def test_backup_keeps_the_newest_few_and_never_touches_other_files(tmp_path):
    p, live = live_db(tmp_path)
    bk = tmp_path / "bk"
    bk.mkdir()
    (bk / "notes.txt").write_text("mine")
    (bk / "maa-manual.sqlite").write_text("mine too")  # looks similar but was not made by the tool
    made = [cli.make_backup(str(p), str(bk), keep=2) for _ in range(5)]  # several in the same second
    ours = sorted((x.name for x in bk.iterdir() if cli._BACKUP_RE.match(x.name)), key=cli._backup_key)
    assert ours == [m.name for m in made[-2:]]
    assert (bk / "notes.txt").read_text() == "mine" and (bk / "maa-manual.sqlite").read_text() == "mine too"
    live.close()


def test_keep_zero_keeps_everything(tmp_path):
    p, live = live_db(tmp_path)
    for _ in range(3):
        cli.make_backup(str(p), str(tmp_path / "bk"), keep=0)
    assert len(list((tmp_path / "bk").glob("maa-*.sqlite"))) == 3
    live.close()


def test_backup_command_writes_a_backup_and_explains_a_missing_database(tmp_path, monkeypatch, capsys):
    p, live = live_db(tmp_path)
    monkeypatch.setattr(Config, "DB_PATH", str(p))
    monkeypatch.setattr(sys, "argv", ["app.cli", "backup", "--dir", str(tmp_path / "bk"), "--keep", "3"])
    assert cli.main() == 0
    assert "backup written:" in capsys.readouterr().out and len(list((tmp_path / "bk").glob("maa-*.sqlite"))) == 1
    monkeypatch.setattr(Config, "DB_PATH", str(tmp_path / "nope.sqlite"))
    assert cli.main() == 1 and "no database at" in capsys.readouterr().out
    monkeypatch.setattr(sys, "argv", ["app.cli", "backup", "--keep", "-1"])
    with pytest.raises(SystemExit):
        cli.main()
    live.close()
