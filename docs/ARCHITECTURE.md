# Architecture
## Data flow
1. App start: admin calls `/api/control/start` once; the generator process begins emitting rows.
2. Every write (generator, model output, user action) goes through ONE writer thread (`BEGIN IMMEDIATE`), so SQLite never sees concurrent writers.
3. Each write appends an immutable row to `events` (UPDATE/DELETE blocked by triggers) and publishes to the SSE hub.
4. Scoring workers consume events, run local models, write predictions back (as `source='model'` events).
5. The browser holds one `EventSource` (`/api/events/stream`); a Zustand store applies events so all pages update live.
6. The Time Scrubber replays `events` (recorded history, not hypothetical scenarios).

## Components
- `api/app/db.py` WAL + Writer. `events.py` append + Hub. `rbac.py` permissions. `auth.py` JWT/scrypt. `routes/*` blueprints.
- `web/src/theme/zones.ts` is the design source of truth. `ZoneShell` applies palette/fonts per zone.
- Browser only talks to Next (`/api/*` proxied to Flask), so there is no CORS surface.

## API contract (Phase 1)
| Method | Path | Permission |
|---|---|---|
| GET | /api/health | none |
| POST | /api/auth/login | none (5/min) |
| POST | /api/auth/logout | any |
| GET | /api/auth/me | session |
| GET/POST | /api/users | users:read / users:write |
| GET | /api/control/status | dashboard:read |
| POST | /api/control/start | control:start (one-time) |
| GET | /api/events/stream | events:read (SSE) |
All POST/PUT/PATCH/DELETE require header `X-MAA-Client: web`.

## Schema (Phase 1)
`users`, `events` (append-only), `audit_log`, `runtime_state`. Phase 2 adds domain tables (engines, parts, suppliers, pos, receipts, shipments, quotes, reports, predictions, model_registry).

## Phase 4 additions
Rescorer (`ml/rescore.py`) subscribes to the hub; on sim.tick / order.decided / receipt.logged / costpref.set / model.* it re-runs production RUL + lead-time MDN + trigger net, upserts `order_recs` (never overwrites decided rows), appends `predictions`, and emits `model.rescored` (source=model). Web `lib/live.ts` maps each event type to the react-query keys it invalidates.
Domain API: reads in `routes/domain_routes.py`, actions in `routes/action_routes.py` (`act()` = write + audit_log + event). Hidden truth columns are never selected; `tests/test_domain.py` scans every GET for them.
