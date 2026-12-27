# PulseMonitor 1.2.2

Tools correction: traceroute works, pathping and nslookup are added, and tool output shows the details
needed to read a result.

## What changed

- **Traceroute fixed.** Windows reports an expired-TTL response as an error status with the router in
  the reply address, but the result conversion was dropping that address. Traceroute stopped at the
  first hop with no responder. The responder address and ICMP status are now retained.
- **Pathping added** (`POST /api/tools/pathping`). It sends four probes per hop and streams
  sent/received/loss, min/avg/max RTT, responder address, ICMP statuses and a readable detail line.
- **NSLookup added** (`POST /api/tools/nslookup`). It reports every IPv4 address returned by the
  system resolver, the lookup duration and the error, if any.
- **Detailed output.** Ping lines now include sequence, responder, RTT, ICMP status name, timeout and
  timestamp. Traceroute/pathping lines include hop, responder, status and timing. Finished events
  include sent/received/loss and duration.
- The Tools page has **Ping**, **Traceroute**, **Pathping** and **NSLookup** actions and renders the
  richer messages.

## Verified

- ICMP reply conversion retains the router address for `IP_TTL_EXPIRED_TRANSIT`.
- Traceroute/pathping/nslookup unit tests pass.
- Frontend tests, typecheck, lint and production build pass.
- Installer built and published as 1.2.2.

## Known limitations

- The 1.2.x runtime is still the v2 foundation preview; the 1.1.x engine remains the active monitor.
- Pathping is the app’s bounded ICMP implementation, not Windows’ `pathping.exe`.
- NSLookup uses the system resolver, so it does not query an arbitrary DNS server.
- The installer is not code-signed.
