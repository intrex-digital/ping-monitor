# QA Report — 1.7.1

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,680,034 bytes
**SHA-256:** `9D87977689BBE5BBA516CCCD5CAE03AEAC846C290591C568441AE58A91D13E1D`
**Packaged version:** `1.7.1`

## Checks

| Check | Result |
|---|---|
| Light / Dark / System controls | pass |
| Preference persisted | pass |
| Pre-paint theme application | pass |
| ThemeToggle tests | pass (2) |
| Full frontend test suite | pass |
| Typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.7.1` |

## Notes

The system choice follows the OS; the light and dark choices override it per browser profile.
Installer remains unsigned.
