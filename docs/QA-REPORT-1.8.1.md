# QA Report — 1.8.1

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,252,199 bytes
**SHA-256:** `827BDF8A8B08CF492311DBA63AADA142193C76BDEA881117BA39411882C56D96`
**Packaged version:** `1.8.1`

## Checks

| Check | Result |
|---|---|
| Settings UI controls for lookup tools (`/settings`) | pass |
| `PUT /api/settings` validation, persistence, live `ToolService.apply_lookup_settings()` & audit | pass |
| `GET /api/tools/status` reflects live Settings changes without restart | pass |
| Tools UI "Enable in Settings" link when external lookups are disabled | pass |
| Backend unit/API tests (`pytest`) | 510 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/` & updated tests) | pass |
| Frontend tests/typecheck/lint/build (`vitest`, `tsc`, `eslint`, `vite build`) | 20 files / 74 tests passed |
| Application package (`build-app.ps1`) & `--version` | `1.8.1` (43.4 MB) |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade verification remains manual per `docs/RELEASING.md`. Installer remains unsigned.
