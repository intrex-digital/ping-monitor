# QA Report — 1.4.0

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,359,751 bytes
**SHA-256:** `C260EE9DA7D4AB7D2376243645B35E3163C8E7BE2200581A99FFAC6E42FAD510`
**Packaged version:** `1.4.0`

## Automated checks

| Check | Result |
|---|---|
| Migration 0006 upgrade + `alembic check` | pass |
| Path engine MTU/profile/fallback tests | pass |
| Diagnostic persistence + fallback evidence | pass |
| Alert profile/effective-trigger tests | pass |
| Frontend tests/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.4.0` |

## Suite note

The full backend run reached two pre-existing date-dependent failures: `test_writer` inserts a fixed
`2026-12-11` timestamp into `ping_results`, whose partitions are created around the current date; the
failed cleanup leaves its `writer` host behind, so the subsequent host-list test sees one row. The
affected fallback/tuning/diagnostic modules were run separately and passed. This is a test-fixture
issue, not a 1.4.0 runtime failure.

## Not verified

- Live ICMP filtering/TCP fallback against a firewall.
- Noisy-link and upstream-outage field simulations.
- Live MTR/PMTUD from the installed LocalService.
- Auto-trace callback wired into the active v2 evaluator runner; 1.1.x remains active.
- Upgrade over an existing installation (UAC), clean VM, 24-hour soak, v2 cutover.
