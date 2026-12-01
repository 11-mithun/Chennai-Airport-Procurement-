# Security
## Controls implemented (Phase 1)
- Local only: servers bind 127.0.0.1. Dev/prod parity is not a goal; do not expose to a network without a reverse proxy, TLS and review.
- Auth: scrypt hashes, 12-char minimum, uniform-time failure, JWT (HS256) in HttpOnly SameSite=Strict cookie, 8h TTL, algorithm pinned on decode.
- CSRF: SameSite=Strict + required `X-MAA-Client` header on mutations.
- Rate limiting: login 5/min, global 300/min (in-memory; resets on restart).
- Headers: CSP, HSTS, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy (Next); strict CSP `default-src 'none'` (API).
- Integrity: `events` append-only via triggers; single writer prevents races; audit_log for privileged actions.
- Input: Zod on every web API response; server validates roles, speeds, lengths; 2 MB request cap.
- Supply chain: exact version pins, `npm ci`, `npm audit --audit-level=high`, `pip-audit`; no postinstall surprises accepted without review.
- No external calls at runtime: no API keys, no Hugging Face, no telemetry.
## Known limits (tracked for Phase 7)
- CSP is per-request and nonce-based (`web/src/proxy.ts`): scripts run only with that request's nonce plus `'strict-dynamic'`; there is no `'unsafe-inline'` for scripts. Styles use a nonce; inline style *attributes* (React style props) are allowed through `style-src-attr` only. The root layout awaits `connection()`, so every page is rendered dynamically (no static prerender) so that each response gets a fresh nonce. Verified against the running server: every `<script>` carried the response's nonce (13/13 on `/`, 12/12 on `/login`), nonces differed per request, and `scripts/e2e/client.py` checks the header on a live page.
- Rate limiter is per-process memory.
- Cookie `Secure` is off because localhost uses http; enable if TLS is added.
- Uploaded files (certificates, RFQs) in Phases 5-6 must be type/size-checked, stored outside web root, never executed.
- "No vulnerabilities" means zero **known** high/critical advisories at install time; re-run audits regularly.
## OWASP Top 10 mapping
A01 access control: `@require_perm`. A02 crypto: scrypt/JWT secret from env. A03 injection: parameterised SQL only. A04 insecure design: one-time control claim, append-only log. A05 misconfig: headers, local bind. A06 components: pinned+audited. A07 auth: rate limit, strong hashing. A08 integrity: audit/event triggers. A09 logging: audit_log + events. A10 SSRF: no server-side fetch of user URLs.


## Phase 7 additions
- **Certificate upload** (`POST /api/compliance/check`, permission `compliance:write`): magic-byte check (PNG or JPEG only), 2 MB cap, `Image.MAX_IMAGE_PIXELS` = 4 million, and Pillow is told to run only the PNG and JPEG decoders (`formats=("PNG","JPEG")`). Tests cover a non-image, an oversized file, a corrupt PNG, a tiny file with a huge canvas, and a GIF.
- **Dependency audit (2026-10-27): 0 known advisories in both stacks** (`npm audit`: 0; `pip-audit`: 0). Pillow was bumped 12.3.0 -> 13.0.0 (published 2026-10-16, 11 days old) at the owner's explicit request for zero advisories, overriding the project's usual 14-day wait for new releases. Checked after the bump: pip-audit clean, the certificate-upload tests pass (including the decompression-bomb and GIF cases) and the OCR still reads certificates correctly. Residual risk: a very new release has had less public scrutiny. `scripts/audit_py.py` still supports an optional waiver but none is needed.
- **Not covered:** no browser-level CSP violation report (no report-uri); no Playwright run (no browser in the build sandbox).

## v19 maintenance (2026-11-30)

- Re-audited: `npm audit` 0 advisories (all dependencies and production only); `scripts/audit_py.py` (pip-audit over `api/requirements-dev.txt`, 75 packages) 0 advisories after the pytest bump. Before the bump, pytest 8.4.2 had CVE-2025-71176 (predictable `/tmp/pytest-of-<user>` folders on Unix; test tooling only).
- The 14-day release quarantine was kept: every version adopted in v19 was at least 14 days old on 2026-11-30 (axe-core 4.14.1 exactly 14).
- Request ids and the access log (`app/obs.py`) never record request bodies, query strings, cookies or passwords. Non-printable characters in a path are replaced, so log lines cannot be forged. An incoming `X-Request-Id` is kept only if it matches `[A-Za-z0-9._-]{8,64}`.
- `python -m app.cli backup` reads the database through SQLite's online backup API, checks the copy, and deletes only backup files it created itself. A backup holds all user data (password hashes included): keep `api/backups/` private (it is git-ignored).
