# PulseMonitor 1.2.0

Published: https://github.com/intrex-digital/ping-monitor/releases/tag/v1.2.0

The version 2 foundation: immutable probe telemetry, rollups, alert evaluation, the target/incident API
and the new Targets and Alerts pages.

**Important:** this release keeps the 1.1.x monitoring engine as the active writer. The v2 schema,
services, APIs and pages are installed and usable, but the v2 worker/evaluator is not started until the
cutover. Adding a target on the new Targets page does not begin monitoring it yet; manage the actively
monitored hosts from the existing Console until the cutover.

## What changed

### Version 2 schema and data migration

- Migration `0002` adds `targets`, `probe_workers`, partitioned `probe_samples`, 1-minute/1-hour
  rollups, `target_states`, health events, alert rules/incidents, baselines, maintenance windows,
  dependencies and leases. It seeds worker 1 and the six starter rules.
- Migration `0003` adds `probe_rollups_1h.sealed_at`.
- `PulseMonitor.exe --backfill-v2` copies legacy hosts, results, hourly rollups and outage events with a
  write-freeze window and count/checksum verification.
- The upgrade is additive: existing hosts, history and settings are preserved.

### New runtime components (built, not yet activated)

- Per-target scheduler with intervals, deterministic jitter, bounded concurrency and leases.
- ICMP, TCP-connect and bounded strict-reply UDP probes with DNS timing.
- Ingestion writer with exact 1-minute/1-hour p95/p99, jitter and loss-streak rollups.
- Durable alert evaluator with trigger/clear hysteresis, minimum samples, maintenance and dependency
  suppression, incidents and flap counting.
- Target and alert APIs plus the **Targets** and **Alerts** console pages, advanced target fields and
  raw/rollup detail.
- Public status now understands **Degraded** and **Unknown**.
- Maintenance, shadow-comparison and guarded legacy-retirement commands, plus a synthetic
  500-target load harness.

### Commands

```text
PulseMonitor.exe --migrate
PulseMonitor.exe --backfill-v2
PulseMonitor.exe --maintenance-v2 [--dry-run]
PulseMonitor.exe --shadow-compare [--days N]
PulseMonitor.exe --retire-legacy [--confirm]
```

## Verified

- Migration `alembic upgrade head` and `alembic check` clean.
- Full backend suite with PostgreSQL passes; frontend tests, typecheck, lint and production build pass.
- Load smoke: 20 targets, one simulated minute, 240 samples; ingest p95 ≈ 0.13 s, evaluator p95 ≈ 0.75 s.
- Existing 1.1.6 public/console behaviour remains the active path.

## Known limitations

- The 24-hour 500-target soak has not been run; it is the remaining capacity gate.
- The v2 worker/evaluator/writer cutover is not enabled in this release.
- Targets and Alerts are preview pages backed by the new tables; new targets are not monitored by the
  legacy engine.
- No email/SMS/chat/webhook notifications.
- The installer is not code-signed; Windows SmartScreen warns on first run.
- HTTP on the local network, one administrator account, IPv4 only.
- The public page reveals host names and state to anyone who can reach the port (ADR-018).
