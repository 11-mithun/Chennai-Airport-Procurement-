import sqlite3
from flask import Blueprint, current_app, g, jsonify, request
from ..auth import hash_password
from ..events import append_event
from ..rbac import ROLES, require_perm

bp = Blueprint("users", __name__, url_prefix="/api/users")


@bp.get("")
@require_perm("users:read")
def list_users():
    rows = g.db.execute("SELECT id,username,role,active,created_at FROM users ORDER BY id").fetchall()
    return jsonify([dict(r) for r in rows])


@bp.post("")
@require_perm("users:write")
def create_user():
    body = request.get_json(silent=True) or {}
    username, role = str(body.get("username", "")).strip()[:64], body.get("role")
    if not username or role not in ROLES:
        return jsonify(error="invalid username or role"), 400
    try:
        pw_hash = hash_password(str(body.get("password", "")))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    w = current_app.extensions["writer"]
    try:
        w.submit(lambda c: c.execute("INSERT INTO users(username,password_hash,role) VALUES (?,?,?)", (username, pw_hash, role)))
    except sqlite3.IntegrityError:
        return jsonify(error="username exists"), 409
    actor, ip = g.user["username"], request.remote_addr or ""
    w.submit(lambda c: c.execute("INSERT INTO audit_log(actor,action,target,ip) VALUES (?,?,?,?)",
                                 (actor, "user.create", f"{username}:{role}", ip)))
    append_event(w, current_app.extensions["hub"], "user.created", actor, "user", username, {"role": role})
    return jsonify(username=username, role=role), 201


@bp.patch("/<int:uid>")
@require_perm("users:write")
def update_user(uid):
    """Turn an account on or off, change its role or reset its password. An admin cannot lock themselves out."""
    body = request.get_json(silent=True) or {}
    row = g.db.execute("SELECT id,username,role,active FROM users WHERE id=?", (uid,)).fetchone()
    if row is None:
        return jsonify(error="no such user"), 404
    sets, vals = [], []
    if "active" in body:
        if row["username"] == g.user["username"] and not body["active"]:
            return jsonify(error="you cannot turn off your own account"), 400
        sets.append("active=?"); vals.append(1 if body["active"] else 0)
    if "role" in body:
        if body["role"] not in ROLES: return jsonify(error="invalid role"), 400
        if row["username"] == g.user["username"] and body["role"] != "admin": return jsonify(error="you cannot remove your own admin role"), 400
        sets.append("role=?"); vals.append(body["role"])
    if body.get("password"):
        try: sets.append("password_hash=?"); vals.append(hash_password(str(body["password"])))
        except ValueError as exc: return jsonify(error=str(exc)), 400
    if not sets:
        return jsonify(error="nothing to change"), 400
    w = current_app.extensions["writer"]
    def _w(c):
        c.execute(f"UPDATE users SET {','.join(sets)} WHERE id=?", (*vals, uid))
        if body.get("password"): c.execute("DELETE FROM runtime_state WHERE key='demo_hint' AND value LIKE ?", (f'%"username": "{row["username"]}"%',))  # a changed demo password is no longer shown on the login page
    w.submit(_w)
    actor, ip = g.user["username"], request.remote_addr or ""
    w.submit(lambda c: c.execute("INSERT INTO audit_log(actor,action,target,ip) VALUES (?,?,?,?)", (actor, "user.update", f"{row['username']}:{','.join(k for k in ('active','role','password') if k in body)}", ip)))
    return jsonify(ok=True)
