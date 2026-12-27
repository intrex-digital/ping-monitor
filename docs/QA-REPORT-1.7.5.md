# QA Report — 1.7.5

**Date:** 13 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,683,429 bytes
**SHA-256:** `8286DE470BC97D8BC9A746F5D275D4C3AA1243CD052304F57EE43D7653C10B10`
**Packaged version:** `1.7.5`

## Checks

| Check | Result |
|---|---|
| TTL-expired reply keeps RTT | pass |
| Zero API RTT uses measured time | pass |
| Traceroute/pathping tests | pass |
| Full frontend tests/typecheck/lint/build | pass |
| Installer build | pass |
| Packaged `--version` | `1.7.5` |

## Notes

Live verification requires the installed LocalService; the source process cannot open raw ICMP in
this environment. Installer remains unsigned.
