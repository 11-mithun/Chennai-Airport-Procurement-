"""Single source of truth for roles and permissions. The web app reads them from /api/auth/me."""
from functools import wraps
from typing import Callable

from flask import g, jsonify

ROLES = ("admin", "procurement_manager", "buyer", "planner", "quality_lead", "auditor")

_READ = {"events:read", "dashboard:read"}
_WORK = {"tasks:write", "requests:write"}  # everyone except the auditor can keep a task list and raise a purchase request
PERMISSIONS: dict[str, set[str]] = {
    "admin": {"*"},
    "procurement_manager": _READ | _WORK | {"settings:write", "catalog:write", "orders:decide", "suppliers:write", "rfq:write", "models:promote",
                                    "copilot:use", "audit:read", "shipments:write", "inventory:write"},
    "buyer": _READ | _WORK | {"catalog:write", "orders:decide", "suppliers:write", "rfq:write", "shipments:write", "copilot:use"},
    "planner": _READ | _WORK | {"settings:write", "catalog:write", "fleet:write", "inventory:write", "models:train", "shipments:write", "copilot:use"},
    "quality_lead": _READ | _WORK | {"quality:write", "compliance:write", "copilot:use"},
    "auditor": _READ | {"audit:read"},
}


def has_perm(role: str, perm: str) -> bool:
    granted = PERMISSIONS.get(role, set())
    return "*" in granted or perm in granted


def perms_for(role: str) -> list[str]:
    granted = PERMISSIONS.get(role, set())
    return ["*"] if "*" in granted else sorted(granted)


def require_perm(perm: str) -> Callable:
    def deco(fn: Callable) -> Callable:
        @wraps(fn)
        def wrapper(*a, **kw):
            user = getattr(g, "user", None)
            if user is None:
                return jsonify(error="unauthenticated"), 401
            if not has_perm(user["role"], perm):
                return jsonify(error="forbidden", need=perm), 403
            return fn(*a, **kw)
        return wrapper
    return deco
