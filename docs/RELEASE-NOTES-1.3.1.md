# PulseMonitor 1.3.1

Auto-trace triggers and a bounded MTU search.

## What changed

- **Auto-trace service:** `PathDiagnosticsService.maybe_auto_trace` enqueues a short MTR for an
  anomaly only when the target is not in maintenance, an upstream is not down, no run is active, and
  no `auto_rule` job exists in the last 10 minutes. Cooldown is persisted in `diagnostic_jobs`, so a
  restart cannot create a trace storm.
- **Incident linkage:** migration `0005` adds `triggered_by` and `incident_id` to `diagnostic_jobs`,
  plus an auto-rule lookup index. The v2 evaluator accepts an auto-trace callback when a new incident
  opens.
- **Bounded MTU search:** probes the max DF endpoint first, then binary/step search with a 1-byte
  default tolerance, at most 10 DF packets, a final low-bound verification and a 10 s hard deadline.
- **Classification:** `clear`, `path-mtu-found`, `mtu-blackhole` (silent timeout without PTB) and
  `unreachable`; every size/result and wire MTU is stored. IPv4 uses 28-byte overhead; IPv6 PMTUD is
  rejected explicitly until an IPv6 probe exists.

## Limitations

- The auto-trace callback still needs to be wired by the v2 evaluator runner (the 1.1.x engine remains
  active). Route-change annotations and automatic MTU findings are still TASK-075.
- UDP/TCP-SYN hop discovery remains an explicit capability error.
- Installing/upgrading requires UAC; the installer is unsigned.

## Verification

- Bounded MTU tests: clear, found, blackhole, unreachable, IPv6 rejection and ≤10 probes.
- Auto-trace tests: cooldown deduplication, active-target and upstream suppression.
- Evaluator callback test.
- Full backend suite with PostgreSQL and `alembic check` pass.
