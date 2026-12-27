# PulseMonitor 1.3.0

Path diagnostics: ICMP MTR, PMTUD, TCP timing and persistent trace evidence.

## What changed

- **Migration `0004`** adds `trace_runs`, `trace_hops` and `diagnostic_jobs`; trace history is retained
  90 days and kept out of `probe_samples`.
- **ICMP MTR** sends repeated probes per hop and records sent/received, loss, min/avg/max/last RTT,
  jitter, responder addresses, ICMP statuses and a path hash.
- **Probable rate-limit detection** flags a lossy hop followed by a clean hop/destination while keeping
  the raw loss visible.
- **ECMP evidence** retains alternate responder addresses per hop and a path hash for run-to-run
  comparison.
- **PMTUD** sends DF probes at 576/1200/1400/1472/1500 bytes and reports fragmentation-needed versus
  timeout, path MTU and a possible MTU blackhole.
- **TCP timing** measures SYN-to-SYN-ACK separately from ICMP on a chosen port.
- **Reverse DNS/ASN** enrichment is best effort, cached, and can be disabled with
  `PINGMONITOR_ASN_LOOKUP=0`.
- **Diagnostic queue/API/UI** with per-target and per-worker limits, 15 s MTR/30 s PMTUD deadlines,
  audit fields and cancellation; Tools now has a Path diagnostics panel and hop table.
- Diagnostic rows older than 90 days are removed by `--maintenance-v2`.

## Limitations

- UDP and TCP-SYN **hop discovery** require a raw-socket TTL/error capability; the local ICMP worker
  reports an explicit capability error for those modes. TCP destination timing and ICMP MTR work.
- Evaluator auto-capture on incidents, route-change annotation and automatic MTU findings are TASK-075
  and are not enabled yet.
- The 1.2.x v2 runtime/cutover status is unchanged: the 1.1.x engine remains the active monitor.
- Installer is unsigned.

## Verification

- Path-engine tests cover MTR hops, rate-limit flag, PMTUD blackhole, capability errors and TCP timing.
- Diagnostic persistence tests cover job/run/hop storage and per-target limits.
- Full backend suite with PostgreSQL, frontend tests/typecheck/lint/build and `alembic check` pass.
