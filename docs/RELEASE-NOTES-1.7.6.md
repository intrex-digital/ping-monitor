# PulseMonitor 1.7.6

Tool audit: readable status labels and table results for every diagnostic.

## Report

The network/system audit is in `docs/TOOLS-DIAGNOSTIC-REPORT.md`. Key finding: `IP_TTL_EXPIRED_TRANSIT`
is a normal intermediate router response, not a fault. The 1.7.5 ICMP change fixed missing
intermediate RTT; 1.7.6 fixes the presentation and result tables.

## What changed

- Added a shared ICMP status translator; raw `IP_*` constants are no longer shown as errors.
  - `IP_TTL_EXPIRED_TRANSIT` -> **TTL expired (router)**, informational.
  - `IP_REQ_TIMED_OUT` -> **No reply**.
  - Unreachable/prohibited/packet-too-big statuses get readable labels.
- Replaced free-form tool output with tables:
  - **Ping**: per-packet result, responder, RTT, status, time.
  - **Traceroute**: hop, responder, RTT, status, detail.
  - **Pathping**: MTR-style sent/received, loss, min/avg/max, jitter, status.
  - **NSLookup**: one row per address, query, resolver, lookup time, error.
  - **MTR**: existing table plus translated status column.
  - **PMTUD**: probe-size table plus path MTU/classification summary.
  - **TCP timing**: port, outcome, SYN-to-SYN-ACK, error.
- Run failures appear as a clear alert; finished summaries distinguish reached vs. not reached.
- Search and the All/Replies/Failures filters continue to work over the result rows.

## Verification

- 19 test files / 66 tests pass, including new table/status tests.
- Typecheck, lint and production build pass.
- Packaged version is `1.7.6`.
