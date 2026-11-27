import json
from flask import current_app, g, request
from ..events import append_event


def day(conn):
    return int(conn.execute("SELECT COALESCE(MAX(day),0) FROM price_series").fetchone()[0])


def ext(name):
    return current_app.extensions[name]


def act(action, target, etype, entity, payload, write_fn=None):
    """Privileged user action: optional DB write (writer thread), audit_log row, event -> SSE. Returns write_fn result."""
    w = ext("writer"); actor, ip = g.user["username"], request.remote_addr or ""
    res = w.submit(write_fn) if write_fn else None
    w.submit(lambda c: c.execute("INSERT INTO audit_log(actor,action,target,ip) VALUES (?,?,?,?)", (actor, action, str(target)[:200], ip)))
    append_event(w, ext("hub"), etype, actor, "user", entity, payload)
    return res


def body():
    return request.get_json(silent=True) or {}


def int_arg(v, lo=1, hi=10**9):
    try:
        n = int(v)
    except (TypeError, ValueError):
        return None
    return n if lo <= n <= hi else None


def jrow(r, drop=()):
    d = dict(r)
    for k in drop:
        d.pop(k, None)
    return d
