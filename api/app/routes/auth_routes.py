import json
from flask import Blueprint, current_app, g, jsonify, request
from .. import limiter
from ..auth import issue_token, verify
from ..rbac import perms_for

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/login")
@limiter.limit("5 per minute")
def login():
    body = request.get_json(silent=True) or {}
    username, password = str(body.get("username", ""))[:64], str(body.get("password", ""))[:256]
    row = g.db.execute("SELECT * FROM users WHERE username=? AND active=1", (username,)).fetchone()
    if not verify(row, password):
        return jsonify(error="invalid credentials"), 401
    resp = jsonify(username=row["username"], role=row["role"], permissions=perms_for(row["role"]))
    resp.set_cookie(current_app.config["COOKIE_NAME"], issue_token(row), httponly=True, samesite="Strict",
                    secure=current_app.config["COOKIE_SECURE"], max_age=current_app.config["JWT_TTL_SECONDS"], path="/")
    return resp


@bp.post("/logout")
def logout():
    resp = jsonify(ok=True)
    resp.delete_cookie(current_app.config["COOKIE_NAME"], path="/")
    return resp


@bp.get("/me")
def me():
    if g.user is None:
        return jsonify(error="unauthenticated"), 401
    return jsonify(username=g.user["username"], role=g.user["role"], permissions=perms_for(g.user["role"]))


@bp.get("/demo-info")
def demo_info():
    """Tells the login page whether a local demo account exists, so the person is not left guessing. Off in production or once its password is changed."""
    if current_app.config["ENV"] == "production":
        return jsonify(enabled=False)
    r = g.db.execute("SELECT value FROM runtime_state WHERE key='demo_hint'").fetchone()
    if not r:
        return jsonify(enabled=False)
    hint = json.loads(r["value"]); u = g.db.execute("SELECT active FROM users WHERE username=?", (hint["username"],)).fetchone()
    return jsonify(enabled=bool(u and u["active"]), username=hint["username"], password=hint["password"])
