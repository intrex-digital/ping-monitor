# QA Report — 1.7.6

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,682,147 bytes
**SHA-256:** `C2CEDD662634C28ABF7CC58CCF2EE820975F70E4FBDAF87CAA0EBE80AE3C1868`
**Packaged version:** `1.7.6`

## Checks

| Check | Result |
|---|---|
| Raw `IP_TTL_EXPIRED_TRANSIT` hidden from UI | pass |
| TTL expiry labelled normal router response | pass |
| Ping table | pass |
| Traceroute table | pass |
| Pathping table | pass |
| NSLookup table | pass |
| MTR table + status | pass |
| PMTUD table | pass |
| TCP timing table | pass |
| Search/filter | pass |
| Frontend tests/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.7.6` |

## Notes

Live ICMP verification requires the installed LocalService. The source process cannot open raw ICMP
in this environment. Installer remains unsigned.
