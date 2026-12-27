# QA Report — 1.9.3

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,264,454 bytes
**SHA-256:** `20FD4639780ACBC3E6EAB1DC9A57D7BD3709AC2ADF3C9D2ECE38EB2315994744`
**Packaged version:** `1.9.3`

## Checks

| Check | Result |
|---|---|
| Windows Firewall rule profile (`install-service.ps1`, `ADR-050`: `profile=any` for non-loopback; omitted for `127.0.0.1`) | pass (`netsh advfirewall firewall add rule ?` syntax & script inspection) |
| Installer script PowerShell AST & operator-leading check (`9` scripts in `installer/scripts/`) | pass (`AST_OK: 9`) |
| Backend unit/API tests (`pytest`) | 516 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/`) | pass |
| Frontend checks (`vitest`, `tsc`, `eslint`, `prettier` on changed files, `vite build`) | 21 files / 78 tests passed |
| Application package (`build-app.ps1`) & `--version` | `1.9.3` |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade and same-network access test through Windows Firewall remain manual per `docs/RELEASING.md`. Installer remains unsigned.
