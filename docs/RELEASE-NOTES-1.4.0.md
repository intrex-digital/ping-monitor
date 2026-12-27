# PulseMonitor 1.4.0

ICMP-filtering fallbacks and per-target trigger tuning.

## What changed

- **Protocol escalation:** when an ICMP MTR reaches nothing, the diagnostic job attaches bounded
  evidence:
  - TCP handshakes on the target port or 443/80/22, up to three attempts;
  - DNS resolution of the target name;
  - `reachability_fallback` in the job summary, never replacing the raw ICMP counters.
- **Silent hops:** a TTL with no response is recorded as a timeout hop (`*`) and the trace continues;
  it no longer aborts the path.
- **Filtered PMTU:** PMTUD compares DF and non-DF probes. If small DF fails while non-DF succeeds the
  result is `icmp-filtered`; large-DF silent timeouts with small success remain `mtu-blackhole`.
  Every DF/non-DF point is retained.
- **Profiles:** `clean`, `noisy` and `default` profiles tune loss/timeouts/RTT thresholds and minimum
  samples; per-target overrides win over profile defaults.
- **Per-target overrides:** migration `0006` adds `targets.auto_trace_profile` and
  `targets.alert_overrides_json`, including `auto_trace_cooldown_s` (300–900 s).
- **Target form** exposes the profile and override JSON.

## Verification

- Fallback test: a silent ICMP trace attaches TCP 443 evidence.
- Silent-hop test continues to the destination.
- MTU tests cover clear/found/blackhole/unreachable/filtered and IPv6 rejection.
- Profile/override and evaluator tests pass.
- Full backend suite with PostgreSQL, migration 0006, `alembic check`, frontend tests/typecheck/lint/
  build pass.

## Limitations

- The simple Ping/Traceroute tools remain explicitly ICMP; advanced fallback evidence is in path
  diagnostics.
- Auto-trace callback is present but the active v2 evaluator runner is still not enabled; the 1.1.x
  engine remains authoritative.
- UDP/TCP-SYN hop discovery remains a capability error.
- Noisy-link/upstream-outage field simulation is still a manual check.
- Installer is unsigned; upgrade requires UAC.
