"""Live E2E checks through the WEB proxy (127.0.0.1:3100 built with API_ORIGIN=http://127.0.0.1:5100), exactly as a browser would call it:
login, 401 when anonymous, 403 for a role without permission, a manager decision, the order.decided SSE event, and the page served with a nonce CSP.
Exit code 0 only if every check passes. Run from api/: python ../scripts/e2e/client.py"""
import http.cookiejar, json, pathlib, sys, threading, time, urllib.error, urllib.request
sys.path.insert(0, str(pathlib.Path.cwd()))
from tests.conftest import PW

B = "http://127.0.0.1:3100"; H = {"X-MAA-Client": "web", "Content-Type": "application/json"}; fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail); ok or fails.append(name)
def login(user):
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def call(method, path, body=None):
        req = urllib.request.Request(B + path, data=None if body is None else json.dumps(body).encode(), headers=H, method=method)
        try:
            with op.open(req, timeout=30) as r: return r.status, r.read(), {k.lower(): v for k, v in r.headers.items()}
        except urllib.error.HTTPError as e: return e.code, e.read(), {k.lower(): v for k, v in e.headers.items()}
    return call, op, call("POST", "/api/auth/login", {"username": user, "password": PW})[0]
mgr, mop, s1 = login("mgr"); aud, _, s2 = login("aud"); check("login manager and auditor", s1 == 200 and s2 == 200)
try: urllib.request.urlopen(B + "/api/orders", timeout=10); anon = 200
except urllib.error.HTTPError as e: anon = e.code
check("anonymous request is rejected", anon == 401, anon)
events = []
def reader():
    try:
        with mop.open(urllib.request.Request(B + "/api/events/stream", headers={"X-MAA-Client": "web"}), timeout=40) as r:
            for line in r:
                if line.strip(): events.append(line.decode().strip())
    except Exception as e: events.append("ERR " + repr(e))
threading.Thread(target=reader, daemon=True).start(); time.sleep(3)
pend = json.loads(mgr("GET", "/api/orders?status=pending")[1]); check("pending recommendations exist", len(pend) > 0, len(pend)); rid = pend[0]["id"]; before = len(events)
check("role without permission gets 403", aud("POST", f"/api/orders/{rid}/decide", {"action": "defer"})[0] == 403)
check("manager decision accepted", mgr("POST", f"/api/orders/{rid}/decide", {"action": "defer"})[0] == 200)
t0 = time.time(); got = None
while time.time() - t0 < 10 and not got: got = next((e for e in events[before:] if '"order.decided"' in e), None); time.sleep(0.2)
check("SSE delivers order.decided", bool(got), f"{time.time() - t0:.1f}s")
code, raw, h = mgr("GET", "/app/command-center"); csp = h.get("content-security-policy", "")
check("page served with nonce CSP and no script unsafe-inline", code == 200 and "nonce-" in csp and "unsafe-inline" not in csp.split("script-src")[1].split(";")[0], code)
sys.exit(1 if fails else 0)
