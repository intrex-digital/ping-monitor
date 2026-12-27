# QA Report — 1.7.0

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,679,520 bytes
**SHA-256:** `BD90535D01D362802D9576BBD896F60AA16496EC279578D64407C8A09220DADC`
**Packaged version:** `1.7.0`

## Checks

| Check | Result |
|---|---|
| Indigo primary/on-primary contrast | pass |
| Light theme screenshot | pass |
| Dark theme screenshot | pass |
| JetBrains Mono bundled and applied | pass |
| Table/helper 13px type | pass |
| Settings two-column layout | pass |
| Existing UI tests/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.7.0` |

## Notes

The theme follows `prefers-color-scheme`; there is no manual theme switch. Installer remains unsigned.
