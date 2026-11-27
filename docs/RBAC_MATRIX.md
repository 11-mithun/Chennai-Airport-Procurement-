# Permission matrix (generated from api/app/rbac.py)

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
