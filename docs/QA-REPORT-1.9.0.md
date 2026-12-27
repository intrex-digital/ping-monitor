# QA Report — 1.9.0

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,264,425 bytes
**SHA-256:** `69DFE554E225762672FB73FBCCAB07DA12844ACE2E074EF332E6A739D445688F`
**Packaged version:** `1.9.0`

## Checks

| Check | Result |
|---|---|
| Topbar service toggle UI (`AdminTopBar` `Live` / `Service Off` / `Starting` / `Offline` + `aria-pressed`) | pass (`TopBar.test.tsx`) |
| Runtime engine control API (`GET /api/monitoring/status`, `POST /api/monitoring/start`, `POST /api/monitoring/stop`, `dispose_db=False`, audit events) | pass (`test_monitoring_control.py`, `test_unauthorised.py`) |
| Default HTTPS TLS provisioning & validation (`PINGMONITOR_TLS=1`, Windows `.NET` 2048-bit RSA `cert.pem` + `key.pem`, custom cert/key validation) | pass (`test_tls.py`) |
| HTTPS transport headers & cookies (`Strict-Transport-Security`, `Secure` session cookie on HTTPS, `https://` Origin matching) | pass (`test_tls.py`, `test_http_guard.py`) |
| Backend unit/API tests (`pytest`) | 516 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/` & updated tests) | pass |
| Frontend tests/typecheck/lint/build (`vitest`, `tsc`, `eslint`, `vite build`) | 21 files / 76 tests passed |
| Installer script PowerShell AST check (all 9 `.ps1` scripts under `installer/scripts/`) | pass |
| Application package (`build-app.ps1`) & `--version` | `1.9.0` (43.4 MB) |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade verification remains manual per `docs/RELEASING.md`. Installer remains unsigned, and browsers will prompt once to accept the auto-generated self-signed TLS certificate unless custom CA-signed PEM files are configured.
