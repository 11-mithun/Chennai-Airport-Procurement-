"""Local auth: scrypt password hashes, JWT in an HttpOnly SameSite=Strict cookie."""
import time
import jwt
from flask import current_app, g, request
from werkzeug.security import check_password_hash, generate_password_hash

MIN_PASSWORD = 12
_DUMMY = generate_password_hash("timing-equaliser-value")


def hash_password(pw: str) -> str:
    if len(pw) < MIN_PASSWORD:
        raise ValueError(f"password must be at least {MIN_PASSWORD} characters")
    return generate_password_hash(pw)


def verify(user_row, pw: str) -> bool:
    # always run a hash check so unknown users and wrong passwords take similar time
    ok = check_password_hash(user_row["password_hash"] if user_row else _DUMMY, pw)
    return bool(ok and user_row is not None)


def issue_token(user_row) -> str:
    now = int(time.time())
    return jwt.encode(
        {"sub": str(user_row["id"]), "iat": now, "exp": now + current_app.config["JWT_TTL_SECONDS"]},
        current_app.config["JWT_SECRET"], algorithm="HS256")


def load_user() -> None:
    g.user = None
    token = request.cookies.get(current_app.config["COOKIE_NAME"])
    if not token:
        return
    try:
        claims = jwt.decode(token, current_app.config["JWT_SECRET"], algorithms=["HS256"])
    except jwt.PyJWTError:
        return
    row = g.db.execute("SELECT id,username,role,active FROM users WHERE id=?", (claims["sub"],)).fetchone()
    if row and row["active"]:
        g.user = {"id": row["id"], "username": row["username"], "role": row["role"]}  # role re-read from DB each request
