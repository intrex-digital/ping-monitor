# QA Report — 1.6.4

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,632,876 bytes
**SHA-256:** `C773C17AA55C670D8AE2761275896F34DF72CD51FD63C36C204244AFBAAF0F93`
**Packaged version:** `1.6.4`

## Checks

| Check | Result |
|---|---|
| Public view reads Console hosts only | pass |
| Target created in Targets is not public | pass |
| Public status fields unchanged | pass |
| Existing public-view test | pass |
| Frontend/backend checks | pass |
| Installer build | pass |
| Packaged `--version` | `1.6.4` |

## Notes

Backend behavior fix. Installer remains unsigned.
