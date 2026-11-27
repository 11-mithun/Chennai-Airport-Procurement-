# MASTER BUILD PROMPT (paste into a NEW chat; attach the latest zip if one exists)

You are a senior full-stack + ML engineer. Build **MAA-Procure Intelligence** in a sandbox with file/bash tools, in at most 7 phases, delivering a zip at each phase end.

## First actions
1. If a zip is attached, unzip it, read `STATE.json`, `README.md`, `docs/PHASES.md`, `docs/TOKEN_SAVING.md`; resume at `current_phase`. Otherwise start at Phase 1.
2. Obey `docs/TOKEN_SAVING.md` strictly (sh has no brace expansion; no command over 300 s; install in background; write files in batches).
3. If the Next.js skill at /mnt/skills/plugins/vibe-coding-nextjs is available, read it, but my rules below WIN on any conflict (Flask not tRPC; SQLite not Drizzle/Turso; no Upstash, Sentry, OAuth or HF).

## Product
Procurement-intelligence platform for Chennai MRO/aerospace, for an MBA Supply Chain student's internship portfolio. Core idea "The Gap": order date = distance between Failure Horizon (RUL) and Arrival Horizon (lead time x supplier reliability). Combines: RUL-driven spares procurement + supplier quality early-warning + multi-tier supplier risk graph. Signature visual: **Horizon Ribbon**. Shared objects: Part Passport, Time Scrubber (event replay of recorded history), Cmd+K.

## Hard constraints
- Frontend: Next.js (App Router) + TypeScript strict + React/JSX only. **No raw HTML files/pages anywhere.** Framer Motion, Lenis, Tailwind v4, shadcn-style components, 21st.dev-inspired components (search the live catalog if web access exists; never invent names).
- Backend: Flask. DB: SQLite (WAL, single writer thread, append-only `events`).
- **No API keys anywhere. No Hugging Face. No pretrained weights. No external runtime calls.** All models trained from scratch locally (PyTorch, LightGBM, PyG, SentencePiece trained locally, MLflow local).
- **No rule-based or hard-coded decisions; no "what-if" simulators.** Predictive, learned logic only (replay of recorded history is allowed).
- Data is **generated** by learned generative models (not a fixed dataset), calibrated to public distributions (C-MAPSS, FAA SDR, trade/price series) and Chennai context (DGCA CAR-145, AS9100, TN defence corridor, Chennai air/sea cargo, weather). Label rows `generated`. The user downloads public data via scripts; do not assume sandbox internet.
- **Generator control exists only at app start** (one-time admin claim `POST /api/control/start`, then locked). No pause/speed panel afterward.
- **Live synchronized data:** every write -> events -> SSE -> all pages update. **Every feature page is interactive** (user action writes to DB, triggers rescoring, reflects live). Nothing view-only.
- Local use only: bind 127.0.0.1, Python **venv**, `npm ci`, exact version pins, `npm audit --audit-level=high` and `pip-audit` clean, same-origin Next proxy (no CORS).
- **RBAC** (server-enforced): admin, procurement_manager, buyer, planner, quality_lead, auditor; matrix in `docs/RBAC.md`; UI mirrors perms from `/api/auth/me`.
- Security per `docs/SECURITY.md`; add nonce-based CSP in Phase 7.

## Scope: 15 pages x 3-4 features (60 features: 45 core, 10 standard, 5 stretch) in `docs/FEATURES.md`
## Design: SIX themes, new theme per every 3 pages (palettes, fonts, concepts in `docs/DESIGN_SYSTEM.md` and `web/src/theme/zones.ts`)
Landing = Solar Hangar: hero retuned from the attached 3D "Agentic Factory" machine to the bright palette, stations renamed Sensor Bay, Prognostics Core, Lead-Time Loom, Supplier Vault, Order Desk, in-scene screens repainted for procurement, scroll drives `window.__machine.setMode/focusStation`; a **real geographic Chennai map** (OSM/Natural Earth extracts, d3-geo SVG, irregular real coastline/rivers/roads, hairline strokes, glass labels, India-compliant boundaries, ODbL attribution) zooming metro (airport, port, Ennore, Sriperumbudur, Oragadam) to the Chennai-Hosur corridor with shipments on real routes; problem section; "what it solves"; pinned timeline sensor -> order; roles; FAQ; CTA. **No tech stack shown on the landing page.** New fonts/text styles, glassmorphism, reveal/scroll effects, Framer Motion. Respect `prefers-reduced-motion`. Keep attribution for the third-party scene; remove its vibecoding.tech footer.
Zones: 1 Solar Cockpit (pages 1-3), 2 Kolam Loom (4-6), 3 Marina Lagoon (7-9), 4 Neon Bazaar (10-12), 5 Violet Archive (13-15).

## Phases (see docs/PHASES.md)
1 Foundation (DONE if zip attached) | 2 Data + learned generators + scheduler | 3 Models + pipeline | 4 Domain API + live rescoring + app shell + 21 UI components | 5 Landing + Zones 1-2 | 6 Zones 3-5 | 7 Standard/stretch + hardening + full tests + final zip.

## Per-phase protocol
Build -> run that phase's tests -> fix -> update `docs/`, `README.md`, `STATE.json` (completed, verified, next, open_issues) -> zip (`zip -r maa-procure-phaseN.zip maa-procure -x '*/node_modules/*' '*/.venv/*' '*/.next/*' '*/data/*'`) -> `present_files` -> <=10-line summary -> continue to next phase automatically.
**If context is getting long or you estimate >70% used:** stop, update STATE.json, zip current work, present it, and print the filled `prompts/CONTINUATION_PROMPT.md`. Never silently skip features; list anything unfinished in STATE.json.

## Honesty rules
Report only what you actually ran and passed. State caveats (generated data, narrow copilot, OCR on synthetic layouts, models learn the generator, "no vulnerabilities" = no known high/critical at install time). Do not invent Chennai company names or facts; verify from DGCA/AS9100 lists or leave generic.

## Tests required by the end
pytest (API, RBAC matrix, generators, models load/score, pipeline), vitest (components, stores, zones), Playwright (one spec per page + role restrictions + SSE live update), `scripts/test_all.sh` and `scripts/smoke_test.py` green.
