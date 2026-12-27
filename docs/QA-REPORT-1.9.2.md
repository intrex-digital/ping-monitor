# QA Report — 1.9.2

**Date:** 18 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 79,262,680 bytes
**SHA-256:** `67B9EF3911585F8A09E3CFE335BDA7CFC0D98CCA677CAE446127C8F225131F19`
**Packaged version:** `1.9.2`

## Checks

| Check | Result |
|---|---|
| Organized & interactive Settings UI (`/settings`: section tabs, presets, live Time-to-Down, `role="switch"` toggles, Monitoring Service card, password confirm & visibility) | pass (`SettingsPage.test.tsx`) |
| Installer script PowerShell AST & operator-leading check (`9` scripts in `installer/scripts/`) | pass (`AST_OK: 9`) |
| Backend unit/API tests (`pytest`) | 516 passed (112 integration skipped, 3 live deselected) |
| Backend lint/types (`ruff` + `mypy` on `app/`) | pass |
| Frontend checks (`vitest`, `tsc`, `eslint`, `prettier` on changed files, `vite build`) | 21 files / 78 tests passed |
| Application package (`build-app.ps1`) & `--version` | `1.9.2` |
| Installer build (`ISCC.exe installer/pulsemonitor.iss`) | pass |

## Notes

- PostgreSQL integration tests (`112`) skipped because no local PostgreSQL instance was running during the unit test run; CI runs them against PostgreSQL 17.
- Live-network tests (`3`) deselected (`-m "not live"`).
- Clean Windows VM install/upgrade verification remains manual per `docs/RELEASING.md`. Installer remains unsigned.
