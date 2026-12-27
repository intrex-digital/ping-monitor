# QA Report — 1.5.1

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,374,918 bytes
**SHA-256:** `2BD74FE9D4EB12D3469356E3D0478415955EC233A97FEECE981580FD2F16CEC8`
**Packaged version:** `1.5.1`

## Checks

| Check | Result |
|---|---|
| Non-ASCII scan of `frontend/src` | clean |
| Frontend tests | pass |
| Frontend typecheck/lint/format | pass |
| Frontend production build | pass |
| Installer build | pass |
| Packaged `--version` | `1.5.1` |

## Notes

This patch only fixes corrupted UI punctuation and byte-order marks. No schema or runtime behavior
changed. The unsigned installer and UAC requirement remain.
