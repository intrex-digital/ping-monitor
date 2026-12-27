# QA Report — 1.9.4

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,272,779 bytes
**SHA-256:** `AC0BF0F677B49D81E6B65F9569BDCDE23324785EEABC5717A0106E57755CEE0E`
**Packaged version:** `1.9.4`

## Checks

| Check | Result |
|---|---|
| IPinfo.io Lite + Free JSON enrichment (`app/network/lookup/ipinfo.py`, `IpLookupRunner`, `ToolResults.tsx`) | pass (`test_ipinfo.py`, `test_lookup_runners.py`, `ToolResults.test.tsx`, live `lookup_ipinfo('8.8.8.8')` probe) |
| DPAPI token storage (`%ProgramData%\PulseMonitor\config\ipinfo.json`) & `/api/settings` token handling (`ADR-051`) | pass (`test_credentials.py`, `test_settings_validation.py`, `SettingsPage.test.tsx`) |
| Installer script PowerShell AST & operator-leading check (`9` scripts in `installer/scripts/`) | pass (`AST_OK: 9`) |
| Backend unit/API tests (`pytest`) | 522 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/`) | pass |
| Frontend checks (`vitest`, `tsc`, `eslint`, `prettier` on changed files, `vite build`) | 21 files / 78 tests passed |
| Application package (`build-app.ps1`) & `--version` | `1.9.4` |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade verification remains manual per `docs/RELEASING.md`. Installer remains unsigned.
