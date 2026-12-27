# QA Report — 1.2.0

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,310,101 bytes
**SHA-256:** `63AA2B40E0A11C01E41A1F73D431580A4C854ACC53F1BAA77EDEA41951B44B96`
**Packaged version:** `1.2.0`

## Automated checks

| Check | Command | Result |
|---|---|---|
| Backend suite | `pytest -m "not live"` with PostgreSQL | pass |
| Backend lint | `ruff check .` | pass |
| Backend format | `ruff format --check .` | pass |
| Backend types | `mypy app` | pass |
| Frontend tests | `npm.cmd test` | 60 passed |
| Frontend types | `npm.cmd run typecheck` | pass |
| Frontend lint | `npm.cmd run lint` | pass |
| Frontend format | `prettier --check src` | pass |
| Frontend build | `npm.cmd run build` | pass (large-bundle warning only) |
| Installer build | `build-installer.ps1` | pass |
| Packaged version | `PulseMonitor.exe --version` | `1.2.0` |

## Installer

- Built with Inno Setup 6.7.4.
- Bundled PostgreSQL 17 and Visual C++ redistributable.
- Upgrade is additive and preserves hosts/history/settings.
- Published at https://github.com/intrex-digital/ping-monitor/releases/tag/v1.2.0 with the installer
  asset (78,310,101 bytes).
- Silent upgrade on this machine was attempted but blocked on the interactive UAC consent; the
  installed product remains 1.1.6.

## Not verified

- Clean Windows VM install/upgrade/uninstall.
- Installer upgrade on the working machine.
- 24-hour 500-target soak.
- Live v2 writer/worker/evaluator cutover.

These remain release gates even though the artifact is built.
