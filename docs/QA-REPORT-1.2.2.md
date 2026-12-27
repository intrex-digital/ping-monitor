# QA Report — 1.2.2

**Date:** 12 December 2026
**Build:** `installer/output/PulseMonitor-Setup.exe`
**Size:** 78,308,940 bytes
**SHA-256:** `8300B5B730C7F08D463F0BE9909EE425AB02EFFBE34AA74BFD518775EEAD1549`
**Packaged version:** `1.2.2`

## Changes

- Traceroute now keeps the responder address from an expired-TTL ICMP reply, so the first hop is
  visible instead of ending with no responder.
- Added bounded ICMP pathping with four probes per hop and loss/latency statistics.
- Added detailed nslookup with all IPv4 addresses and lookup timing.
- Tool events now include ICMP status names, timestamps, timeouts and finished summaries.

## Automated checks

| Check | Result |
|---|---|
| Backend tool/ICMP tests | pass |
| Frontend tests | pass |
| Frontend lint/typecheck/format | pass |
| Frontend build | pass |
| Installer build | pass |
| Packaged `--version` | `1.2.2` |
| Installer metadata | `1.2.2.0` |

## Not verified

- Live traceroute on the installed service (the source environment denies raw ICMP for this
  unprivileged process; the installed service runs as LocalService).
- Installing 1.2.2 over the current installation (UAC).
- The clean-VM install, 24-hour soak and v2 cutover.
