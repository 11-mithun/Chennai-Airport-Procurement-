#!/usr/bin/env python3
"""Live smoke test against a RUNNING local stack (stdlib only).
Usage: SMOKE_USER=... SMOKE_PASS=... python scripts/smoke_test.py   (API :5000, web :3000)
Checks: health, headers, 401 guards, login cookie flags, /me, RBAC permissions, control status, SSE opens, web proxy.
"""
import http.cookiejar, json, os, sys, urllib.request, urllib.error

API = os.environ.get("API", "http://127.0.0.1:5000")
WEB = os.environ.get("WEB", "http://127.0.0.1:3000")
H = {"X-MAA-Client": "web", "Content-Type": "application/json"}
ok = True


def check(name, cond, extra=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra and not cond else ""))


def call(opener, url, method="GET", body=None, headers=None):
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=json.dumps(body).encode() if body is not None else None)
    try:
        return opener.open(req, timeout=10)
    except urllib.error.HTTPError as e:
        return e


jar = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
anon = urllib.request.build_opener()

r = call(anon, f"{API}/api/health")
check("API health", r.status == 200)
check("API security headers", r.headers.get("X-Frame-Options") == "DENY" and r.headers.get("X-Content-Type-Options") == "nosniff")
check("API blocks anonymous /users", call(anon, f"{API}/api/users").status == 401)
check("API rejects POST without client header", call(anon, f"{API}/api/auth/login", "POST", {"username": "x", "password": "y"}).status == 400)
check("API rejects bad login", call(anon, f"{API}/api/auth/login", "POST", {"username": "nobody", "password": "wrong-password-1"}, H).status == 401)

user, pw = os.environ.get("SMOKE_USER"), os.environ.get("SMOKE_PASS")
if user and pw:
    r = call(op, f"{API}/api/auth/login", "POST", {"username": user, "password": pw}, H)
    check("login ok", r.status == 200)
    sc = r.headers.get("Set-Cookie", "")
    check("cookie HttpOnly + SameSite=Strict", "HttpOnly" in sc and "SameSite=Strict" in sc)
    me = json.loads(call(op, f"{API}/api/auth/me").read() or "{}")
    check("/me returns role + permissions", "role" in me and "permissions" in me, str(me))
    check("control status", call(op, f"{API}/api/control/status").status == 200)
    s = call(op, f"{API}/api/events/stream")
    check("SSE stream opens", s.status == 200 and "text/event-stream" in s.headers.get("Content-Type", ""))
    s.close()
else:
    print("SKIP authenticated checks (set SMOKE_USER and SMOKE_PASS)")

try:
    w = call(anon, f"{WEB}/")
    check("web landing", w.status == 200)
    check("web CSP header", "default-src 'self'" in (w.headers.get("Content-Security-Policy") or ""))
    check("web proxies /api/health", call(anon, f"{WEB}/api/health").status == 200)
except Exception as e:  # noqa: BLE001
    print("SKIP web checks (web not running):", e)

print("\nSMOKE TEST", "PASSED" if ok else "FAILED")
sys.exit(0 if ok else 1)
