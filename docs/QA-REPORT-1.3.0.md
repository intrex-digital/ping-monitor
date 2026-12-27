# QA Report — 1.3.0

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,410,981 bytes
**SHA-256:** `9A0411978A60890C45239E2BE1F36B34EADC4271C96261F61EB9D1F964647B27`
**Packaged version:** `1.3.0`

## Automated checks

| Check | Result |
|---|---|
| Migration 0004 upgrade + `alembic check` | pass |
| Backend suite with PostgreSQL | pass |
| Path engine tests | pass |
| Diagnostic persistence/limit tests | pass |
| Frontend tests/typecheck/lint/format | pass |
| Frontend build | pass |
| Installer build | pass |
| Packaged `--version` | `1.3.0` |
| Installer metadata | `1.3.0.0` |

## Not verified

- Live ICMP MTR/PMTUD from the installed LocalService (source process cannot open raw ICMP).
- Installing 1.3.0 over the current installation (UAC).
- UDP/TCP hop discovery, which reports an explicit capability error.
- Auto-capture/route-change annotations (TASK-075).
- Clean-VM install, 24-hour soak, v2 cutover.
