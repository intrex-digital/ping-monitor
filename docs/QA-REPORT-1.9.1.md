# QA Report — 1.9.1

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,266,135 bytes
**SHA-256:** `57B2F92D3CF32358590BE04F98B7238CB0F3F2E0BA65A79B46522DCCF6191B10`
**Packaged version:** `1.9.1`

## Checks

| Check | Result |
|---|---|
| `Wait-DashboardReady` (`install-service.ps1`) against live HTTPS Uvicorn + self-signed cert in PowerShell 5.1 | pass (`PROBE_RESULT: True`) |
| Installer failure rollback (`Stop-Service` before `uninstall`) and log fallback (`install-service.ps1.output.log` -> `PulseMonitorService.err.log`) | pass |
| Installer script PowerShell AST & operator-leading check (`9` scripts in `installer/scripts/`) | pass (`AST_OK: 9`) |
| Backend unit/API tests (`pytest`) | 516 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/`) | pass |
| Frontend checks (`vitest`, `tsc`, `eslint`, `prettier` on changed files, `vite build`) | 21 files / 76 tests passed |
| Application package (`build-app.ps1`) & `--version` | `1.9.1` |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- Fixes the `1.9.0` installer bug where `ServerCertificateValidationCallback = { $true }` ran on a .NET IO thread without a PowerShell runspace, failing every `/healthz` poll.
- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade verification remains manual per `docs/RELEASING.md`. Installer remains unsigned.
