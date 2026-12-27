# QA Report — 1.7.2

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,685,598 bytes
**SHA-256:** `87504447265A60D0AE738E7598FB0529A3F908A9A48EEF981A1527CCA9596522`
**Packaged version:** `1.7.2`

## Checks

| Check | Result |
|---|---|
| Username removed from top bar | pass |
| Live button toggles live updates | pass |
| Paused state label and styling | pass |
| Resume reconnects | pass |
| Live store tests | pass (9) |
| Full frontend suite/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.7.2` |

## Notes

Pausing only stops the browser live socket; monitoring continues on the server. Installer remains unsigned.
