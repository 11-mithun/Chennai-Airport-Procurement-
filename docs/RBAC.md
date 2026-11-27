# RBAC
| Permission | admin | proc. manager | buyer | planner | quality lead | auditor |
|---|:-:|:-:|:-:|:-:|:-:|:-:|
| users:read/write, control:start | Y | | | | | |
| dashboard:read, events:read | Y | Y | Y | Y | Y | Y |
| orders:decide | Y | Y | Y | | | |
| suppliers:write, rfq:write | Y | Y | Y | | | |
| shipments:write | Y | Y | Y | Y | | |
| inventory:write | Y | Y | | Y | | |
| fleet:write, models:train | Y | | | Y | | |
| models:promote | Y | Y | | | | |
| quality:write, compliance:write | Y | | | | Y | |
| copilot:use | Y | Y | Y | Y | Y | |
| audit:read | Y | Y | | | | Y |
Rules: deny by default; role is read from the DB each request (deactivation takes effect immediately); every privileged action writes `audit_log`; new routes must declare `@require_perm` and add a test in `tests/test_api.py` RBAC matrix.


## Workspace permissions (added with the airline, catalog and task features)
- `tasks:write` and `requests:write`: every role except the auditor (task list, purchase requests).
- `catalog:write`: procurement manager, buyer, planner (add parts, edit stock). Built-in demo catalog items can be edited but not deleted; items a team added can be removed.
- `settings:write`: procurement manager and planner (airline profile, fleet by aircraft type). The admin holds everything.
- Request decisions (approve, reject, mark ordered, mark received) use the existing `orders:decide`; cancelling is allowed to the requester or a decider.
- `PATCH /api/users/<id>` (turn off, change role, reset password) needs `users:write` (admin). An admin cannot turn off or demote their own account.
The full generated matrix is in [RBAC_MATRIX.md](RBAC_MATRIX.md).
