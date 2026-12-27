# QA Report — 1.5.0

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,377,471 bytes
**SHA-256:** `9942F59ED4E34243BFA6D31979CC0EA0DA1DBFC5C50E1A21AB557FA27392A5F4`
**Packaged version:** `1.5.0`

## Automated checks

| Check | Result |
|---|---|
| Migration 0007 upgrade + `alembic check` | pass |
| Incident dedup/ack/escalation/outbox tests | pass |
| Alert evaluator/profile/path tests | pass |
| API target/incident tests | pass |
| Frontend tests/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.5.0` |

## Not verified

- Notification delivery adapters (none implemented).
- Escalation loop scheduled by the active v1.1.x runtime.
- On-call rotations/shift handovers and group-parent UI view.
- Live page/SMS/chat delivery.
- Full backend suite still has the pre-existing date-dependent `test_writer` partition fixture issue;
  affected modules pass separately.
- Upgrade over an existing installation (UAC), clean VM, 24-hour soak, v2 cutover.
