# QA Report — 1.3.1

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,358,296 bytes
**SHA-256:** `27939B95A7E29E58D9CD8897980537CF4801C76D9572E22588D791BE0B2369FE`
**Packaged version:** `1.3.1`

## Automated checks

| Check | Result |
|---|---|
| Migration 0005 upgrade + `alembic check` | pass |
| Backend suite with PostgreSQL | pass |
| Bounded MTU tests (clear/found/blackhole/unreachable/IPv6) | pass |
| Auto-trace cooldown/suppression tests | pass |
| Evaluator auto-trace callback test | pass |
| Frontend typecheck/lint/format/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.3.1` |
| Installer metadata | `1.3.1.0` |

## Not verified

- Live ICMP MTR/PMTUD from the installed LocalService.
- Auto-trace callback wired into the active v2 evaluator runner; the 1.1.x engine is still active.
- Route-change annotations and automatic MTU findings (TASK-075).
- UDP/TCP-SYN hop discovery.
- Installing over the current installation (UAC).
- Clean-VM install, 24-hour soak, v2 cutover.
