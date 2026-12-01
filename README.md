# MAA-Procure

Spare-part planning for an airline's engineering and procurement team: it watches engine health, learns how long deliveries really take, and suggests **when to place each order** so fewer aircraft wait for a part. Everything in this repository runs on **simulated data**; no real airline records are used.

---

## Quick start: run it on your computer

You need **Python 3.10, 3.11 or 3.12** (`python --version`; 3.10 is untested and `scripts/setup.sh` asks for 3.11 or newer), **Node.js 22.22 or newer** (`node --version`; 24.15+ and 26+ also work; the test tools do not run on older Node) and about 3 GB of free disk space (PyTorch is large). Use **two terminals**.

### Windows (PowerShell)

**Terminal 1 - the API (backend)**
```powershell
cd maa-procure\api
python -m venv venv
venv\Scripts\Activate
pip install -r requirements.txt
python run.py 
```
Wait for `Backend ready: http://127.0.0.1:5000`. The first run builds the data and trains small models (a few minutes). Later runs start in seconds: `python run.py`.

**Terminal 2 - the website (frontend)**
```powershell
cd maa-procure\web
npm install --legacy-peer-deps
npm run dev
```
Open **http://127.0.0.1:3000** (the first page takes 10-15 seconds to compile).

### macOS / Linux
```bash
# Terminal 1
cd maa-procure/api && python3 -m venv venv && source venv/bin/activate
python -m pip install --upgrade pip && pip install -r requirements.txt
python run.py --quick

# Terminal 2
cd maa-procure/web && npm install --legacy-peer-deps && npm run dev
```

### Signing in (no password prompt in the terminal)
The first run creates a **local demo account** and prints it. The login page also shows it with a **Sign in as demo** button:

| Username | Password |
|---|---|
| `demo` | `Demo-Pass-2026` |

This account exists for local use only. Inside the app, open **Airline & team > Team accounts** to create real accounts, change roles, turn accounts off and set new passwords.

Want your own admin from the start instead of the demo? Set two variables **before the first run** (12+ character password), then start the API:
```powershell
$env:MAA_ADMIN_USER = "owner"; $env:MAA_ADMIN_PASSWORD = "a-long-password-123"; python run.py --quick   # PowerShell
```
```bash
MAA_ADMIN_USER=owner MAA_ADMIN_PASSWORD='a-long-password-123' python run.py --quick                  # macOS / Linux
```

### Other useful commands
| Command (in `api/`) | What it does |
|---|---|
| `python run.py` | Start with the data and models already made |
| `python run.py --retrain` | Rebuild the models |
| `python run.py --port 5001` | Use another port (then set `API_ORIGIN` for the website, see Configuration) |
| `python -m pytest -q` | Backend tests (104 tests) |
| `python -m app.cli backup` | Copy the database to `api/backups/` (safe while the API runs; keeps the newest 10; `--keep N` or `--dir D` change that) |

| Command (in `web/`) | What it does |
|---|---|
| `npm run typecheck` | TypeScript check |
| `npm test` | Frontend tests (61 tests) |
| `npm run build` then `npm start` | Production build of the website (needs internet once for Google Fonts) |
| `npm run audit` | Security check of the dependencies that ship (`npm run audit:all` also checks test tooling) |

**Backups.** `python -m app.cli backup` (in `api/`, virtual environment active) writes `api/backups/maa-<date>-<time>.sqlite`. To restore: stop the API, copy the chosen file over `api/data/maa.sqlite`, delete `maa.sqlite-wal` and `maa.sqlite-shm` next to it if they exist, then start the API. Saved models (`api/models_store/`) and `api/.env` are separate; copy them too for a full copy.

**Logs.** `api/logs/maa-api.log` has one line per request (method, path, status, milliseconds, user id) and a request id that the API also returns in the `X-Request-Id` header, so a problem you see in the browser can be found in the log. Passwords, cookies, query strings and request bodies are never logged. Server errors also show in the terminal.

Something failed? See [Troubleshooting](#16-troubleshooting).

---

## Contents
1. [What the app is, and who it is for](#1-what-the-app-is-and-who-it-is-for) · 2. [The 17 pages](#2-the-17-pages) · 3. [How the decisions are made](#3-how-the-decisions-are-made) · 4. [Architecture and folder map](#4-architecture-and-folder-map) · 5. [Data model](#5-data-model) · 6. [API reference](#6-api-reference) · 7. [Accounts, roles and permissions](#7-accounts-roles-and-permissions) · 8. [Security](#8-security) · 9. [Configuration](#9-configuration) · 10. [Hosting checklist](#10-hosting-checklist) · 11. [Testing](#11-testing-and-verification) · 12. [Models](#12-the-models) · 13. [Design system](#13-design-system) · 14. [Known limits](#14-known-limits-and-open-items) · 15. [Attribution and licences](#15-attribution-and-licences) · 16. [Troubleshooting](#16-troubleshooting)

---

## 1. What the app is, and who it is for

**For whom.** An airline's (or MRO's) engineering planners, buyers, quality leads, procurement managers and auditors. In **Airline & team** you set the airline name, codes, base airport and **how many aircraft of each type you fly** (A319, A320ceo/neo, A321neo, B737-800, B737 MAX 8, B777-300ER, B787-8, ATR 72-600, DHC-8-400, E190). The app gives every aircraft a registration (for example `VT-DAA`) and fits the tracked engines to them, two per aircraft. The airline name and base show in the header and on the dashboard. The default airline is the fictional **Demo Airways**; the name list in the form (IndiGo, Air India and others) is only a suggestion list, and **all data is simulated**.

**The problem.** A part that arrives late can ground an aircraft (called AOG, *aircraft on ground*). A part ordered too early ties up money. The app estimates how many flights each engine part has left, how long each supplier will really take, and the day when waiting longer starts to cost more than ordering now. A person reviews each recommendation: approve, delay or decline. Every decision is logged.

**What you can do.** Watch engine health and life forecasts; see when to order; compare suppliers and shipping; browse a **parts catalog** (tyres, brakes, turbine blades, sensors, hydraulics, avionics, landing gear, fuel, electrical, APU, cabin and safety); add your own parts; raise and approve **purchase requests**; keep a **team task list**; check certificates, suspect parts and quality reports; ask questions in plain words.

## 2. The 17 pages

| Group | Page | Address | What it is for |
|---|---|---|---|
| Overview | **Today at a glance** | `/app/command-center` | What needs your attention right now, and which parts to order today. |
| Overview | **Engine health** | `/app/fleet-health` | How each engine is doing, and which ones look unusual. |
| Overview | **Life forecast** | `/app/prognostics-lab` | How much life each engine part has left, with the uncertainty shown. |
| Plan & order | **When to order** | `/app/trigger-engine` | A suggested day to place each order, and what could change it. |
| Plan & order | **Delivery times** | `/app/lead-time` | How long parts really take to arrive, compared with what suppliers promise. |
| Plan & order | **Supplier profiles** | `/app/supplier-360` | Each supplier's delivery record, and which suppliers behave alike. |
| Suppliers & stock | **Supplier network** | `/app/network-graph` | Who supplies whom, and where one failure could spread. |
| Suppliers & stock | **Quality alerts** | `/app/quality` | Defect reports, supplier quality, and which parts a safety notice affects. |
| Suppliers & stock | **Stock & spares** | `/app/inventory` | What is in stock, repairable spares, demand forecasts and swaps. |
| Suppliers & stock | **Parts catalog** | `/app/catalog` | Browse tyres, brakes, blades, sensors and more, add your own parts and request what you need. |
| Money & shipping | **Prices** | `/app/price` | Price trends, what a part should cost, and unusual prices. |
| Money & shipping | **Quotes & tenders** | `/app/tender-rfq` | Read supplier requests, compare quotes and prepare a negotiation. |
| Money & shipping | **Shipping** | `/app/logistics` | Port queues, customs delays and the best way to ship a part. |
| Records & tools | **Paperwork checks** | `/app/compliance` | Check certificates, spot suspicious parts and trace where a part came from. |
| Records & tools | **Model health** | `/app/model-ops` | How trustworthy each prediction is, and when it is not. |
| Records & tools | **Ask & reports** | `/app/copilot` | Ask questions in plain words and read the daily briefing. |
| Records & tools | **Airline & team** | `/app/settings` | Set your airline and fleet, and manage who can sign in. |

Notes: the **dashboard** (Today at a glance) opens with the airline, then colour-coded tiles (to order today, done today, open tasks, overall risk), the items that need the most focus, the team's task list, what is coming up in the next 7 days, what was done today and a "what to look at next" list. Pages use plain words; technical terms have a hover hint and are listed under **What do these words mean?** in the header. Where a screen used to ask for an id number, it now offers a dropdown (the repairable-parts features only list repairable parts).

## 3. How the decisions are made

- **Life forecast.** A neural network reads an engine's sensor history and estimates how many flights are left, with a range. The best of three architectures (LSTM, TCN, transformer) is chosen by testing on engines it has not seen.
- **Delivery time.** A model learns the real distribution of each supplier's delivery times (by road, sea or air) instead of trusting the promised date.
- **The order window ("the Gap").** The recommendation compares *when the part is likely to be needed* with *when a new one could arrive*. It orders when the chance of arriving too late reaches `holding cost / (holding cost + cost of a grounding)`. You can change both costs on the **When to order** page. A second view limits the share of groundings caused by waiting to a level you choose, and checks that limit on real past outcomes.
- **Validation gates.** Every model is compared with a simple baseline. If it is not clearly better, the app **sets it aside, uses the simple method and says so** (see Model health). Results so far: see [docs/MODEL_REPORT.md](docs/MODEL_REPORT.md).
- **Honest evidence.** On the NASA C-MAPSS engine data the life-forecast network reaches an average miss of 15.2 / 14.3 / 14.5 / 15.6 flights (subsets FD001-FD004). In the simulated-world replay of 501 orders the learned trigger avoided most groundings, **but a simple "order much earlier" rule tuned on the same data was cheaper at the default costs**; the learned trigger wins only when holding a part is expensive. Do not read the simulated costs as real savings.

## 4. Architecture and folder map

```
Browser  ->  Next.js website (port 3000)  --/api/* forwarded-->  Flask API (waitress, 127.0.0.1:5000)  ->  SQLite (WAL) + saved models
                 (pages, CSP nonce, login cookie)                    (auth, RBAC, rate limits, audit, ML scoring, live events)
```
- **One writer thread** performs every database write; reads use their own connections. Live updates reach the browser through **server-sent events** (`/api/events/stream`).
- A **simulation clock** generates engine wear, orders, shipments and receipts so the screens have something to show; an admin controls it.
- The website only talks to the API through its own `/api/...` address, so the browser needs one origin and the API can stay private on the machine.

```
maa-procure/
  api/                       Flask backend
    run.py                   one command: environment, data, training, server
    requirements.txt         Python 3.10-3.12 (exact tested pins: requirements-py312-exact.txt)
    app/
      __init__.py            app factory, blueprints, security headers, writer thread
      config.py db.py auth.py rbac.py   settings, SQLite + schemas, passwords/tokens, roles
      obs.py cli.py            request ids and access log; command line (create-admin, bootstrap, backup)
      schema*.sql            tables (see section 5)
      workspace.py           airline/fleet helpers and the demo parts catalog
      gen/                   simulated world generator (engines, suppliers, parts, history)
      ml/                    models, training, scoring, validation gates
      routes/                one file per area (105 endpoints)
    tests/                   pytest (104 tests)
  web/                       Next.js 16 website
    src/app/                 routes: landing, login, /app/[slug], /themes
    src/components/landing/  landing page (full-page glass-tiles background)
    src/components/domain/   page bodies, dashboard, catalog and settings pages, dropdowns
    src/components/ui/       buttons, cards, tables, tabs, inputs, glass-tiles shader
    src/lib/                 API client with zod validation, schemas, providers, permissions
    src/theme/               five zone themes and the page list
    tests/unit/              vitest (61 tests)
  scripts/                   setup, e2e (live API client, Playwright browser specs), benchmarks, backtests
  docs/                      ARCHITECTURE, DATA_ML, MODEL_REPORT, RBAC, SECURITY, DESIGN_SYSTEM, FEATURES, PHASES, SMOKE_TEST
  STATE.json                 machine-readable project state and open items
```
**Stack.** Backend: Flask 3.1, waitress, SQLite, PyTorch, LightGBM, SciPy, NumPy, SentencePiece, Pillow. Frontend: Next.js 16 (App Router, Turbopack), React 19, TypeScript, Tailwind CSS 4, TanStack Query, framer-motion, zod. Tests: pytest, vitest, axe-core, Playwright.

## 5. Data model

SQLite tables (created by `schema*.sql`, safe to re-run):
- **Users and audit:** `users`, `audit_log`, `runtime_state` (small key/value store: costs, airline profile, fleet counts, demo hint).
- **The simulated world:** `engines`, `sensor_readings`, `parts`, `suppliers`, `supplier_parts`, `supplier_links`, `pos` (purchase orders), `shipments`, `receipts`, `inventory_moves`, `price_series`, `fx_series`, `port_series`, `sdr_reports` (defect reports), `rotable_repairs`.
- **Model output and decisions:** `predictions`, `order_recs` (recommendations and their status), `model_registry`, `events` (live feed).
- **Labels and checks:** `engine_tags`, `interchange_labels`, `link_labels`, `cert_checks`, `shortlist`.
- **Workspace (user input and demo reference data, never used for training):** `aircraft`, `engine_aircraft`, `tasks`, `catalog_items`, `part_requests`.

Parts flagged *rotable* are repairable parts that go back to a repair shop and return to stock.

## 6. API reference

All endpoints are under `/api`, return JSON, and need a signed-in session except login, `health` and `auth/demo-info`. Requests that change data must carry the header `X-MAA-Client: web` (a cross-site request protection; the website adds it for you). 105 endpoints:

**Sign-in and accounts** (8)

`GET` `/api/auth/demo-info`  
`POST` `/api/auth/login`  
`POST` `/api/auth/logout`  
`GET` `/api/auth/me`  
`GET` `/api/users`  
`POST` `/api/users`  
`PATCH` `/api/users/<int:uid>`  
`GET` `/api/audit`

**Airline, fleet and dashboard** (12)

`GET` `/api/operator`  
`PUT` `/api/operator`  
`GET` `/api/airline/fleet`  
`PUT` `/api/airline/fleet-types`  
`GET` `/api/dashboard`  
`GET` `/api/dashboard/overview`  
`GET` `/api/fleet`  
`GET` `/api/fleet/<int:eid>`  
`POST` `/api/fleet/<int:eid>/tag`  
`GET` `/api/fleet/fault-modes`  
`GET` `/api/briefing`  
`GET` `/api/brief/<int:sid>`

**Tasks, catalog and purchase requests** (13)

`GET` `/api/tasks`  
`POST` `/api/tasks`  
`PATCH` `/api/tasks/<int:tid>`  
`DELETE` `/api/tasks/<int:tid>`  
`GET` `/api/catalog`  
`POST` `/api/catalog`  
`PATCH` `/api/catalog/<int:iid>`  
`DELETE` `/api/catalog/<int:iid>`  
`GET` `/api/requests`  
`POST` `/api/requests`  
`PATCH` `/api/requests/<int:rid>`  
`GET` `/api/options/parts`  
`GET` `/api/options/suppliers`

**Orders and order timing** (16)

`GET` `/api/orders`  
`POST` `/api/orders/<int:rid>/decide`  
`GET` `/api/orders/costpref`  
`POST` `/api/orders/costpref`  
`GET` `/api/orders/risk-control`  
`GET` `/api/orders/rl-policy`  
`POST` `/api/decision/counterfactual`  
`POST` `/api/decision/joint`  
`GET` `/api/decision/pareto`  
`GET` `/api/lead`  
`GET` `/api/lead/aci`  
`GET` `/api/lead/drift`  
`GET` `/api/lead/expedite/<int:sid>/<int:pid>`  
`GET` `/api/lead/seasonality`  
`GET` `/api/pos`  
`POST` `/api/receipts`

**Suppliers, quality and network** (13)

`GET` `/api/suppliers`  
`GET` `/api/suppliers/<int:sid>`  
`POST` `/api/suppliers/<int:sid>/shortlist`  
`GET` `/api/suppliers/<int:sid>/similar`  
`POST` `/api/quality/ad-match`  
`POST` `/api/quality/classify`  
`GET` `/api/quality/index`  
`GET` `/api/quality/reports`  
`GET` `/api/network`  
`GET` `/api/network/hidden`  
`POST` `/api/network/links/label`  
`GET` `/api/network/spof`  
`GET` `/api/federated/reliability`

**Stock and spares** (11)

`GET` `/api/inventory`  
`GET` `/api/inventory/demand`  
`GET` `/api/inventory/interchange/<int:pid>`  
`POST` `/api/inventory/interchange/label`  
`POST` `/api/inventory/move`  
`GET` `/api/inventory/pooling/<int:pid>`  
`POST` `/api/inventory/repair-vs-buy`  
`GET` `/api/inventory/rotable-transfer`  
`GET` `/api/inventory/rotables`  
`GET` `/api/parts`  
`GET` `/api/parts/<int:pid>/passport`

**Prices, tenders and shipping** (13)

`GET` `/api/price/commodities`  
`GET` `/api/price/decision/<int:pid>`  
`GET` `/api/price/overpay`  
`POST` `/api/price/should-cost`  
`GET` `/api/fx/exposure`  
`POST` `/api/rfq/parse`  
`POST` `/api/rfq/rank`  
`POST` `/api/rfq/win`  
`POST` `/api/negotiation/brief`  
`GET` `/api/logistics/customs`  
`POST` `/api/logistics/mode`  
`GET` `/api/logistics/ports`  
`GET` `/api/ledger`

**Compliance and models** (11)

`POST` `/api/compliance/check`  
`GET` `/api/compliance/checks`  
`GET` `/api/compliance/trace/<int:po_id>`  
`GET` `/api/models`  
`POST` `/api/models/<name>/<int:version>/stage`  
`GET` `/api/models/<name>/explain`  
`GET` `/api/models/benchmark`  
`GET` `/api/models/drift`  
`GET` `/api/models/governance`  
`POST` `/api/models/governance/apply`  
`POST` `/api/models/train`

**Assistant, search and live updates** (8)

`POST` `/api/copilot/ask`  
`GET` `/api/search`  
`GET` `/api/events/history`  
`GET` `/api/events/stream`  
`GET` `/api/replay`  
`POST` `/api/control/start`  
`GET` `/api/control/status`  
`GET` `/api/health`

## 7. Accounts, roles and permissions

Six roles. `Y` means the role holds the permission. Reading dashboards and events is open to every signed-in role.

| Permission | Admin | Procurement manager | Buyer | Planner | Quality lead | Auditor |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| `audit:read` | Y | Y |  |  |  | Y |
| `catalog:write` | Y | Y | Y | Y |  |  |
| `compliance:write` | Y |  |  |  | Y |  |
| `copilot:use` | Y | Y | Y | Y | Y |  |
| `dashboard:read` | Y | Y | Y | Y | Y | Y |
| `events:read` | Y | Y | Y | Y | Y | Y |
| `fleet:write` | Y |  |  | Y |  |  |
| `inventory:write` | Y | Y |  | Y |  |  |
| `models:promote` | Y | Y |  |  |  |  |
| `models:train` | Y |  |  | Y |  |  |
| `orders:decide` | Y | Y | Y |  |  |  |
| `quality:write` | Y |  |  |  | Y |  |
| `requests:write` | Y | Y | Y | Y | Y |  |
| `rfq:write` | Y | Y | Y |  |  |  |
| `settings:write` | Y | Y |  | Y |  |  |
| `shipments:write` | Y | Y | Y | Y |  |  |
| `suppliers:write` | Y | Y | Y |  |  |  |
| `tasks:write` | Y | Y | Y | Y | Y |  |
| user accounts (`users:read`, `users:write`), generator control | Y |  |  |  |  |  |

- Order decisions (`orders:decide`) and request approvals need a decision permission; cancelling a request is allowed to its author or to a decider.
- Passwords need **12+ characters** and are stored as salted scrypt hashes. The login endpoint is rate-limited to 5 attempts per minute per client.
- An admin cannot turn off or demote their own account (no lock-out).

## 8. Security

HttpOnly signed-session cookie (`SameSite=Strict`, `Secure` when `COOKIE_SECURE=1`); per-request **Content-Security-Policy with a nonce** (no inline scripts); rate limiting on login (5 per minute) and on heavy endpoints; role-based permissions on every route; an **audit log** of sign-ins, decisions and changes; the API listens on `127.0.0.1` only; secrets generated on first run into `api/.env` (never commit it). Details: [docs/SECURITY.md](docs/SECURITY.md) and [docs/RBAC.md](docs/RBAC.md).

## 9. Configuration

| Variable | Where | Meaning | Default |
|---|---|---|---|
| `MAA_ADMIN_USER`, `MAA_ADMIN_PASSWORD` | API, first run | Create this admin instead of the demo (password 12+ chars). **Required in production.** | not set |
| `MAA_DEMO_PASSWORD` | API, first run | Password for the local demo account | `Demo-Pass-2026` |
| `MAA_ENV` | API | `production` turns the demo account and login hint off | `development` |
| `COOKIE_SECURE` | API | `1` when the site is served over https | `0` |
| `API_PORT` | API | Port the API listens on | `5000` |
| `LOG_DIR`, `LOG_LEVEL` | API (`api/.env`) | Folder for `maa-api.log`, and how much is logged | `api/logs`, `INFO` |
| `BACKUP_DIR` | API (`api/.env`) | Where `python -m app.cli backup` writes | `api/backups` |
| `API_ORIGIN` | Website | Where the website forwards `/api` | `http://127.0.0.1:5000` |
| `JWT_SECRET` and others | `api/.env` | Generated on first run | random |

## 10. Hosting checklist (private use)

*For keeping a private hosted copy for yourself; not meant for public sharing. This path has not been tested on a real host. Do not post the link publicly; keep it to yourself, and where you can, also restrict access (for example a VPN, an allow-list of your own addresses, or your host's password protection) in addition to the app's own login.*
1. Install Python 3.10-3.12 and Node 22.22+ (or 24.15+, 26+) on the server. Copy the project, then `pip install -r requirements.txt` in a virtual environment and `npm install --legacy-peer-deps` in `web/`.
2. **First API run, with your own admin and production mode** (no demo account is created, and a demo account left over from local use is turned off automatically):
   `MAA_ENV=production MAA_ADMIN_USER=<name> MAA_ADMIN_PASSWORD=<12+ chars> COOKIE_SECURE=1 python run.py` (add `--quick` to train smaller models first).
3. Build and run the website: `npm run build` then `npm run start` (internet needed once for fonts). Set `API_ORIGIN` if the API is not on port 5000.
4. Put an https reverse proxy (Caddy, nginx) in front of the **website port only**. Keep the API on `127.0.0.1`.
5. Run **one** API process (rate limits and the single database writer are per process). Back up `api/data/` (the SQLite database), `api/models_store/` (saved models) and `api/.env`; `python -m app.cli backup` makes a consistent copy of the database while the API is running.
6. Sign in and create real accounts under **Airline & team > Team accounts**; set the airline and fleet there too.
7. Monitor `/api/health` and `api/logs/maa-api.log`. Re-run `python scripts/e2e/browser.py --live --base <your https url> --user <name> --password <pw>` after each deployment.

## 11. Testing and verification

| What | Command | Covers |
|---|---|---|
| Backend | `cd api && python -m pytest -q` | 104 tests: auth, roles, every route group, models, workspace features, first-run accounts, request ids and logging, backups |
| Frontend | `cd web && npm test` | 61 tests including axe accessibility checks |
| Types | `cd web && npm run typecheck` | TypeScript |
| Live API client | `cd api && python ../scripts/e2e/client.py` (with the e2e server) | a manager decision end to end, live events, CSP header |
| Browser specs | `python scripts/e2e/browser.py` (mocked API) or `--live --user <u> --password <p>` | every page at desktop and phone width: heading, no sideways scroll, no script errors, no CSP violations, menu, hints, reduced motion |
| Dependencies | `cd web && npm run audit` | npm audit of shipped dependencies |
| Python dependencies | `python scripts/audit_py.py` (repo root, API venv active) | pip-audit of everything in `api/requirements-dev.txt`; fails on any advisory |

[docs/SMOKE_TEST.md](docs/SMOKE_TEST.md) has a short manual click-through.

## 12. The models

Plain names used in the app (internal id in brackets): Life forecast (`rul`, plus LSTM, TCN, transformer, cost-aware variants), Delivery-time model (`leadtime_mdn`), Order-timing model (`trigger_gap`), Supplier on-time model (`supplier_ontime`), Customs delay model (`customs_model`), Port queue forecast (`port_nn`), Raw-material price forecast (`commodity_nn`), What a part should cost (`should_cost`), Price needed to win a tender (`tender_win`), Quote ranker (`quote_ranker`), Safety-notice matcher (`ad_encoder`), Defect-report sorter (`sdr_classifier`), Quote-request reader (`rfq_tagger`), Certificate reader (`cert_ocr`), Suspect-part detector (`suspect_detector`), Hidden-link finder (`link_sage`), Supplier similarity (`supplier_embedding`), Shared supplier reliability (`federated_reliability`), Engine health suite (`health_suite`), Rarely-used-parts and repairable-parts demand forecasts (`demand_nn`, `rotable_transfer`), Learned ordering rule (`offline_rl`), Assistant fact finder (`copilot_retriever`). Metrics, what passed its checks, what was set aside and why: [docs/MODEL_REPORT.md](docs/MODEL_REPORT.md) and [docs/DATA_ML.md](docs/DATA_ML.md). The data is generated; real public files (for example NASA C-MAPSS in `api/data_public/`) are used for the benchmark when present.

## 13. Design system

One typeface family (Geist, with JetBrains Mono for numbers), one calm palette, plain language. Five **zone themes** (one per page group) share the same tokens; the **landing page** uses one full-page glass-tiles shader as its background with dark glass panels, and the app uses light glass surfaces. Motion (hover lift, press, list animations) is subtle and switched off for people who prefer reduced motion. Details: [docs/DESIGN_SYSTEM.md](docs/DESIGN_SYSTEM.md); the gallery is at `/themes`.

## 14. Known limits and open items

- All data is simulated. Costs from the backtests are **not** real savings.
- Supplier on-time and customs-delay models show no skill on this data and are gated off; the delivery-time range is slightly overconfident; offline RL does not beat a tuned simple rule.
- This project is meant for **private, local development**. The landing photos in `web/public/images/` have no recorded source or licence and show real airline branding; that only matters if you ever share the site publicly, in which case replace them with photos you have the rights to.
- Python 3.10 and a Windows install were not tested here. The latest full test run (round 15) used Python 3.11 on Linux; Python 3.12 (pinned set: `api/requirements-py312-exact.txt`) was not re-run in that round.
- Dependencies were checked on 2026-11-30. `Flask-Limiter` is one major version behind (3.12; 4.x exists) and `torch` one minor behind (2.14.1; 2.15.0 exists). Neither has a known advisory, so both were left alone: upgrading them needs a full model and test run on your machine. The packages that Flask, PyTorch and the others pull in (Werkzeug, Jinja2, ...) are not pinned, so two installs on different days can differ slightly.
- Page timings and the hosting checklist were not measured on a real network or host.
- The open-items list is in [STATE.json](STATE.json) (`open_issues`) and [docs/PHASES.md](docs/PHASES.md).

## 15. Attribution and licences

The landing shader adapts a third-party procedural three.js scene (`agentic-3d-templates`); **check that repository's licence and keep its attribution**. Fonts: Geist and JetBrains Mono (SIL Open Font Licence). NASA C-MAPSS is public data from the NASA Prognostics Data Repository. Part suppliers and airline suggestions in the demo data are fictional or only name suggestions.

## 16. Troubleshooting

- **`pip install` ends with red `ERROR: Could not find a version that satisfies the requirement numpy...`**: your Python is older than the newest numpy supports. Run `python --version` and use 3.10, 3.11 or 3.12; `requirements.txt` then picks versions that fit. Nothing is installed when any line fails, so `python run.py` afterwards says a package (such as `waitress`) is missing. Fix the install, then run it again in the activated environment (the prompt starts with `(venv)`).
- **PowerShell will not run `Activate.ps1`**: run `Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass` in that window, then activate again.
- **`pip install` is large or slow**: PyTorch is several hundred MB. Normal.
- **`EBADENGINE` warnings from `npm install`, or `npm test` fails straight away**: your Node.js is too old. Run `node --version`; you need 22.22 or newer (24.15+ or 26+ also work).
- **`EADDRINUSE ... 127.0.0.1:3000`**: another `npm run dev` is still running. Stop it: `Get-NetTCPConnection -LocalPort 3000 -State Listen | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }` (PowerShell), or use `npx next dev -H 127.0.0.1 -p 3001`.
- **`Turbopack has seen frequent file updates and is waiting for the filesystem to settle`**: harmless but slow; happens in folders that sync or antivirus tools keep scanning (Downloads, OneDrive). Move the project to a plain folder such as `C:\dev\maa-procure`.
- **The website cannot reach the API**: check http://127.0.0.1:5000/api/health. If you started the API on another port, set `API_ORIGIN` before `npm run dev` (`$env:API_ORIGIN="http://127.0.0.1:5001"`).
- **I forgot the demo password, or want a clean start**: stop the API, delete `api/data/` and `api/models_store/`, and run `python run.py --quick` again (this removes all data and accounts).
- **Login says the password does not match**: the demo password is `Demo-Pass-2026` unless you set `MAA_DEMO_PASSWORD` or your own admin before the first run. Only `demo` and `MAA_ADMIN_USER` exist until an admin adds more.
