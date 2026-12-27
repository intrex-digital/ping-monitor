# PulseMonitor 1.2.3

More informative network-tool output, with complete per-packet and per-hop detail.

## What changed

- **Ping** now reports a summary with sent/received, loss, min/avg/max RTT, jitter and total duration.
  Each packet line shows sequence, outcome, RTT, responder, ICMP status name, timeout and timestamp.
- **Traceroute** reports each hop’s responder, RTT, ICMP status, error and timestamp, plus a finished
  summary with hops, responses, loss and RTT range.
- **Pathping** streams per-hop sent/received, loss, min/avg/max RTT, ICMP statuses and a readable
  detail line, with an aggregate finished summary.
- **NSLookup** shows the query, every IPv4 address, resolver, lookup time and error, both as a result
  card and a finished summary.
- The live channel keeps up to 256 messages instead of one, so a fast pathping/traceroute burst does
  not lose lines before the browser reads them.

## Verified

- Backend tool tests cover ping, traceroute, pathping partial loss and nslookup success/failure.
- ICMP reply conversion retains the router address for `IP_TTL_EXPIRED_TRANSIT`.
- Frontend typecheck/lint/tests/build pass.
- Installer built as 1.2.3.

## Known limitations

- The 1.2.x runtime remains the v2 foundation preview; the 1.1.x engine is still the active monitor.
- Pathping is the app’s bounded ICMP implementation, not Windows `pathping.exe`.
- NSLookup uses the system resolver, not an arbitrary DNS server.
- The installer is not code-signed.
