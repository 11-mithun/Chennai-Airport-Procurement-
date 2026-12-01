"""Request ids and a small access log for the API.

Every response carries an X-Request-Id header (a valid one sent by the caller is kept, anything else is replaced by a new one). One line per request is
written to api/logs/maa-api.log (rotating: 1 MB, 3 old files): method, path, status, milliseconds and the signed-in user id. Query strings, request bodies,
cookies and passwords are never logged, and odd characters in a path are replaced so nobody can forge log lines. Server errors (HTTP 5xx) are logged at
ERROR level and also appear in the terminal. Writing the log can never stop the API: if the log folder cannot be written, a warning is printed and the API
runs without the file. Settings: LOG_DIR and LOG_LEVEL in api/.env (see README, Configuration).
"""
import logging
import re
import time
import uuid
from logging.handlers import RotatingFileHandler
from pathlib import Path

from flask import Flask, g, request

_ID_OK = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
_UNSAFE = re.compile(r"[^\x20-\x7e]")
access_log = logging.getLogger("maa.access")


class _RequestIdFilter(logging.Filter):
    """Puts rid=<request id> on every record written while a request is being handled (so a traceback can be matched to its request)."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            record.rid = g.get("request_id", "-")
        except RuntimeError:  # outside an application context (start-up, background threads)
            record.rid = "-"
        return True


def _mark(handler: logging.Handler, kind: str) -> logging.Handler:
    handler._maa = kind  # lets a second create_app() in the same process see which handlers are already there
    return handler


def _has(logger: logging.Logger, kind: str) -> bool:
    return any(getattr(h, "_maa", None) == kind for h in logger.handlers)


def _install_handlers(app: Flask) -> None:
    logger = logging.getLogger("maa")
    if not _has(logger, "console"):
        console = _mark(logging.StreamHandler(), "console")
        console.setLevel(logging.WARNING)
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s rid=%(rid)s %(message)s"))
        console.addFilter(_RequestIdFilter())
        logger.addHandler(console)
    if _has(logger, "file"):
        return
    log_dir = Path(app.config["LOG_DIR"])
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        fh = _mark(RotatingFileHandler(log_dir / "maa-api.log", maxBytes=1_000_000, backupCount=3, encoding="utf-8"), "file")
    except OSError as exc:
        print(f"warning: cannot write logs to {log_dir} ({exc}); the API runs without a log file", flush=True)
        return
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s rid=%(rid)s %(message)s"))
    fh.addFilter(_RequestIdFilter())
    logger.addHandler(fh)
    app.logger.addHandler(fh)  # server-error tracebacks go to the same file, tagged with the request id


def init_observability(app: Flask) -> None:
    """Call before the other before_request hooks are registered, so even blocked requests get an id."""
    logging.getLogger("maa").setLevel(getattr(logging, str(app.config.get("LOG_LEVEL", "INFO")).upper(), logging.INFO))
    if not app.config["TESTING"]:  # tests write no files; they read the log through caplog instead
        _install_handlers(app)

    @app.before_request
    def _start_request() -> None:
        rid = request.headers.get("X-Request-Id", "")
        g.request_id = rid if _ID_OK.match(rid) else uuid.uuid4().hex[:16]
        g.t0 = time.perf_counter()

    @app.after_request
    def _finish_request(resp):
        rid = g.get("request_id")
        if rid:
            resp.headers["X-Request-Id"] = rid
        if request.path != "/api/health":  # polled often; keep the log readable
            user = g.get("user")
            ms = (time.perf_counter() - g.get("t0", time.perf_counter())) * 1000
            access_log.log(logging.ERROR if resp.status_code >= 500 else logging.INFO, "%s %s -> %s %.0f ms user=%s",
                           request.method, _UNSAFE.sub("?", request.path)[:200], resp.status_code, ms, user["id"] if user else "-")
        return resp
