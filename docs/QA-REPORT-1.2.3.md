# QA Report — 1.2.3

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,310,040 bytes
**SHA-256:** `DFB0D9767DCB16AFA1CB2C8EACC7CDB5E8CFD0FAC6796E7DF21614EE4782B8E1`
**Packaged version:** `1.2.3`

## Changes

Detailed ping/traceroute/pathping/nslookup output and a 256-message live buffer so tool bursts are not
lost. Finished events include sent/received/loss, RTT min/avg/max, jitter and duration.

## Automated checks

| Check | Result |
|---|---|
| Backend tool tests (23) | pass |
| ICMP TTL/router address test | pass |
| Frontend tests | pass |
| Frontend lint/typecheck/format | pass |
| Frontend build | pass |
| Installer build | pass |
| Packaged `--version` | `1.2.3` |
| Installer metadata | `1.2.3.0` |

## Not verified

- Live traceroute/pathping from the installed LocalService on this machine.
- Installing 1.2.3 over 1.2.2 (UAC).
- Clean-VM install, 24-hour soak, v2 cutover.

The source process cannot open raw ICMP in this environment (`Access is denied`); the installed service
runs as `LocalService`, which is the supported path for those tools.
