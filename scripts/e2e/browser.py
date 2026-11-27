"""Browser smoke specs (Playwright, Chromium). One check set per page, at desktop and phone width.

  python scripts/e2e/browser.py                    # MOCK mode: API answered by the script, so it needs only `npm run dev` or `next start` on :3000
  python scripts/e2e/browser.py --live --user mgr --password '<pw>'   # LIVE mode: real API behind the web proxy, real login

Per page: a heading is shown, no sideways scrolling, no uncaught script errors, no Content-Security-Policy violations.
Also: landing and login render, wrong password shows the plain-language message, the phone menu opens and closes,
a glossary hint appears on keyboard focus, and with reduced motion a card does not move on hover.
Exit code 0 only when every check passes. Needs: pip install playwright (Chromium installed). Base URL: --base (default http://127.0.0.1:3000)."""
import argparse, json, sys, time
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("--base", default="http://127.0.0.1:3000"); ap.add_argument("--live", action="store_true")
ap.add_argument("--user", default="mgr"); ap.add_argument("--password", default=""); ap.add_argument("--settle", type=float, default=6.0)
A = ap.parse_args()
SLUGS = "command-center fleet-health prognostics-lab trigger-engine lead-time supplier-360 network-graph quality inventory catalog price tender-rfq logistics compliance model-ops copilot settings".split()
fails = []
def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name, detail); ok or fails.append(name)

def mock(route):
    u = route.request.url
    def j(o, s=200): route.fulfill(status=s, content_type="application/json", body=json.dumps(o))
    if "/api/auth/me" in u: return j(dict(username="demo", role="admin", permissions=["*"]))
    if "/api/auth/login" in u: return j({"error": "bad credentials"}, 401)
    if "stream" in u or "/api/events" in u: return route.abort()
    return j({"error": "mock"}, 503)

def watch(pg):
    bag = {"errors": [], "csp": []}
    pg.on("pageerror", lambda e: bag["errors"].append(str(e)[:160]))
    pg.on("console", lambda m: bag["csp"].append(m.text[:400] + " @" + m.location.get("url","")[-60:]) if "Content Security Policy" in m.text or "Refused to" in m.text else None)
    return bag

def login_live(pg):
    pg.goto(A.base + "/login", wait_until="domcontentloaded"); pg.fill("input[name=u]", A.user); pg.fill("input[name=p]", A.password)
    pg.click("button[type=submit]"); pg.wait_for_url("**/app/**", timeout=30000)

with sync_playwright() as p:
    b = p.chromium.launch(args=["--use-gl=swiftshader", "--enable-unsafe-swiftshader"])
    def ctx(w, h, mobile=False, reduced=False):
        c = b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile, has_touch=mobile, device_scale_factor=1, reduced_motion="reduce" if reduced else "no-preference")
        pg = c.new_page()
        if not A.live: pg.route("**/api/**", mock)
        return pg
    # landing + login
    pg = ctx(1366, 820); bag = watch(pg)
    pg.goto(A.base + "/", wait_until="domcontentloaded"); time.sleep(A.settle)
    check("landing: headline shown", pg.locator("h1").first.inner_text().strip() != "")
    check("landing: no script errors or CSP violations", not bag["errors"] and not bag["csp"], bag)
    pg.goto(A.base + "/login", wait_until="domcontentloaded"); time.sleep(3)
    check("login: form shown", pg.locator("input[name=u]").count() == 1 and pg.locator("input[name=p]").count() == 1)
    pg.fill("input[name=u]", "nobody"); pg.fill("input[name=p]", "wrong-password"); pg.click("button[type=submit]"); time.sleep(2)
    check("login: wrong password shows a plain message", "don’t match" in pg.inner_text("body"))
    # pages
    for name, (w, h, mob) in {"desktop": (1366, 820, False), "phone": (390, 844, True)}.items():
        pg = ctx(w, h, mob); bag = watch(pg)
        if A.live: login_live(pg)
        for s in SLUGS:
            pg.goto(f"{A.base}/app/{s}", wait_until="domcontentloaded"); time.sleep(A.settle)
            try: pg.wait_for_selector("h1", timeout=15000)
            except Exception: pass
            title = (pg.locator("h1").first.text_content() or "").strip() if pg.locator("h1").count() else ""
            over = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
            check(f"{name} {s}: heading '{title[:28]}' and no sideways scroll", bool(title) and over <= 1, f"overflow {over}px")
        check(f"{name}: no script errors or CSP violations on any page", not bag["errors"] and not bag["csp"], bag)
        if mob:
            pg.goto(f"{A.base}/app/trigger-engine", wait_until="domcontentloaded"); time.sleep(A.settle)
            pg.click('button[aria-label="Open menu"]'); time.sleep(1)
            check("phone: menu opens", pg.locator('[role=dialog][aria-label="Menu"]').count() == 1)
            pg.click("text=Close"); time.sleep(1)
            check("phone: menu closes", pg.locator('[role=dialog][aria-label="Menu"]').count() == 0)
    # live only: the dashboard says who the app is for, and the catalog and settings pages show real data
    if A.live:
        pg = ctx(1366, 820); login_live(pg)
        pg.goto(f"{A.base}/app/command-center", wait_until="domcontentloaded"); pg.wait_for_selector("text=Welcome back", timeout=30000)
        check("dashboard: welcome band with the airline and fleet", "aircraft" in pg.inner_text("body") and "engines in service" in pg.inner_text("body"))
        pg.goto(f"{A.base}/app/catalog", wait_until="domcontentloaded"); pg.wait_for_selector("text=Browse parts", timeout=30000); time.sleep(3)
        check("catalog: categories and parts listed", pg.locator("button[aria-pressed]").count() >= 12 and pg.locator("tbody tr").count() > 5)
        pg.goto(f"{A.base}/app/inventory", wait_until="domcontentloaded"); time.sleep(A.settle)
        check("stock & spares: no raw 'part id' text box", pg.get_by_label("Part number (id)").count() == 0)
    # glossary hint on keyboard focus
    pg = ctx(1366, 820)
    if A.live: login_live(pg)
    pg.goto(f"{A.base}/app/trigger-engine", wait_until="domcontentloaded"); time.sleep(A.settle)
    t = pg.locator(".term").first; t.focus(); time.sleep(0.5)
    check("glossary hint shows on keyboard focus", t.count() == 1 and pg.locator(".term-tip").first.is_visible())
    # glossary hint stays inside the screen on a phone
    pg = ctx(390, 844, True)
    if A.live: login_live(pg)
    pg.goto(f"{A.base}/app/trigger-engine", wait_until="domcontentloaded"); time.sleep(A.settle)
    t = pg.locator(".term").last; t.scroll_into_view_if_needed(); t.focus(); time.sleep(0.5); box = pg.locator(".term-tip:visible").first.bounding_box()
    check("phone: glossary hint stays inside the screen", box is not None and box["x"] >= -1 and box["x"] + box["width"] <= 391, box)
    # reduced motion: cards stay put on hover
    pg = ctx(1366, 820, reduced=True)
    if A.live: login_live(pg)
    pg.goto(f"{A.base}/app/trigger-engine", wait_until="domcontentloaded"); time.sleep(A.settle)
    card = pg.locator(".glass.rounded-3xl").first; before = card.bounding_box(); card.hover(); time.sleep(0.6); after = card.bounding_box()
    check("reduced motion: card does not move on hover", abs(before["y"] - after["y"]) < 0.5, f"{before['y']} -> {after['y']}")
    b.close()
print("\nFAILED: " + ", ".join(fails) if fails else "\nALL BROWSER CHECKS PASSED"); sys.exit(1 if fails else 0)
