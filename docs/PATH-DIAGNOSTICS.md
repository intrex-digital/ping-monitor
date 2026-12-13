# Path Diagnostics: MTR, PMTUD, TCP and Route Evidence

**Status:** Partially implemented — migration `0004`, ICMP MTR, PMTUD, TCP timing, reverse DNS/ASN
enrichment, the persisted job queue, API and Tools panel are in place. UDP/TCP hop discovery returns an
explicit capability error on this worker, and evaluator auto-capture/route annotation is still pending.
**Date:** 12 December 2026
**Related:** `PROBE-TELEMETRY-AND-ALERTING.md`, ADR-019…029, TASK-071…075.

### Implementation status

| Part | Status |
|---|---|
| Design and ADR-026…029 | complete |
| Migration `0004` (`trace_runs`, `trace_hops`, `diagnostic_jobs`) | complete |
| ICMP MTR, per-hop statistics, rate-limit heuristic, path hash | complete |
| PMTUD and TCP timing | complete |
| Reverse DNS/ASN enrichment | complete (best effort) |
| Diagnostic queue/API/UI and retention | complete |
| UDP/TCP hop discovery | explicit capability error on the local ICMP worker |
| Auto-trace cooldown/dedup/suppression service and job trigger fields | complete |
| Bounded binary/step PMTUD and IPv6 rejection | complete |
| ICMP-filtering protocol escalation and filtered MTU comparison | in progress |
| Profile presets and per-target alert overrides | in progress |
| Auto-capture wired to the live evaluator, route-change annotation, MTU finding | pending (TASK-075) |

## 1. Problem

ICMP ping tells whether a target answers, but not why it does not. When a target degrades, support
needs path evidence from the same moment: which hop changed, whether loss is real or ICMP
rate-limiting, whether a firewall blocks ICMP/UDP but permits TCP, whether an MTU blackhole exists,
and what the reverse DNS/ASN of the path is.

The existing traceroute tool is one-shot ICMP with one probe per hop and stores nothing. It cannot
compare runs, see ECMP, or distinguish a congested hop from a router that rate-limits TTL-expired
messages.

## 2. Goals and non-goals

Goals:

- ICMP, UDP high-port and TCP-SYN path probes, with per-hop statistics over repeated probes.
- MTR-style runs: per-hop sent/received/loss, last/avg/best/worst RTT and jitter.
- A heuristic that labels apparent loss at hop *k* as probable control-plane rate-limiting when hop
  *k+1* or the destination is healthy.
- ECMP/path-change evidence from next-hop IPs and a path hash.
- PMTUD with DF and increasing payload sizes; flag an MTU blackhole / fragmentation-needed path.
- TCP handshake timing separated from ICMP RTT.
- Reverse DNS and ASN/org enrichment for public hops, cached and bounded.
- Persistent `trace_runs`/`trace_hops` plus `diagnostic_jobs` for on-demand and scheduled runs.
- Rate-limited interactive execution that cannot block the high-frequency monitor.

Non-goals:

- A full packet-capture/SPAN product, BGP looking-glass integration or continuous per-hop telemetry.
- Running as a privileged root/Administrator web process. Raw-socket capability stays in the probe
  worker; the API only queues work.
- Guaranteed ASN accuracy. ASN data is enrichment, not an alerting input.
- IPv6 in this stage (the probe layer is IPv4).

## 3. Protocol modes

| Mode | Probe | Port | Use |
|---|---|---|---|
| `icmp` | ICMP echo with rising TTL | — | Default path; matches the ping engine |
| `udp` | UDP datagram to a high port (default 33434+hop) with rising TTL | configurable | Classic traceroute when ICMP echo is filtered |
| `tcp` | TCP SYN to a target port (default 80/443) with rising TTL | required | Firewalls that permit only service ports; also gives SYN/SYN-ACK timing |

TCP mode needs a raw socket capable of reading the SYN-ACK/ICMP error and matching them to the
attempt. The Windows probe worker may use a raw socket or a bounded connect-per-hop fallback; the
fallback reports only the destination handshake time, not intermediate TTL hop identities. The run
records which implementation was used (`probe_impl`).

All modes share:

- a maximum of 30 hops, a per-probe timeout and a total run deadline (15 s interactive, 60 s
  scheduled);
- bounded payload (default 32 bytes, maximum 1400 bytes) and DF option where the platform allows it;
- source address/interface selection recorded in the run metadata;
- no external shell process.

## 4. ICMP filtering and protocol fallback

ICMP echo and ICMP Time Exceeded/Fragmentation Needed messages are commonly filtered. The engine must
never equate “ICMP silent” with “host dead”.

### Automatic protocol escalation

After an ICMP trace:

1. If any hop or the destination answered, keep the ICMP result.
2. If every probe timed out or returned only capability errors, check for service evidence:
   - use the target’s configured TCP port when it has one;
   - otherwise try TCP 443, 80 and 22 in that order, with a short per-attempt timeout;
   - run a DNS lookup for the target name when it is a hostname.
3. Record `reachability_fallback` in the diagnostic job summary:
   `tcp` with the successful port and SYN-to-SYN-ACK time, `dns` with resolved addresses, or `none`.
4. Never replace the raw ICMP result. The fallback is evidence attached to it.
5. At most **3 TCP attempts** and one DNS lookup per job; all bounded by the 15 s job deadline.

The simple Ping/Traceroute tools remain explicitly ICMP tools. The fallback is reported in the
advanced path diagnostics/auto-trace result so a specialist sees why a target can be reachable when
ICMP is filtered.

### Silent hops and rate limiting

- A TTL probe with no response is a `timeout` hop: IP `*`, sent/received counters retained; the trace
  continues to higher TTLs. It must not abort a trace.
- A lossy hop followed by a clean downstream hop/destination is `probable_rate_limit` (control-plane
  policing/non-forwarding), not proof of packet loss.
- The UI labels these separately and always shows raw counters.

### Filtered PMTU evidence

PMTUD compares DF and non-DF probes:

- large DF timeout + small DF success + non-DF success → **mtu-blackhole** (ICMP errors stripped);
- small DF failure but non-DF success → **icmp-filtered** (PMTUD not conclusive);
- all DF and non-DF probes fail → **unreachable**;
- max DF success → **clear**.

The final result keeps every DF/non-DF point. Silent large-DF timeout is never classified as a dead
host by itself.

## 5. Trigger profiles and overrides

Alert rules remain the source of truth, but defaults and per-target overrides can tune them without
editing every rule.

| Profile | Auto-trace/Warning | Critical |
|---|---|---|
| `clean` | loss >3% / 1m, ≥20 samples; 3 consecutive timeouts; p95 >2× baseline | loss >15% / 2m; 5 consecutive timeouts |
| `noisy` | loss >10% / 2m, ≥30 samples; 5 consecutive timeouts; p95 >3× baseline **and** >100 ms | loss >25% / 3m; ≥10 consecutive timeouts |
| `default` | existing rule thresholds | existing rule thresholds |

Per-target overrides are stored in `targets.alert_overrides_json` (migration `0006`) as a map keyed by
metric, for example:

```json
{
  "loss_pct": {"threshold": 8, "window_seconds": 120, "min_samples": 30},
  "rtt_p95_us": {"threshold": 120000, "baseline_multiplier": 3.2},
  "auto_trace_cooldown_s": 900
}
```

The evaluator applies valid overrides after loading a target; invalid/unknown values are ignored. The
profile only supplies defaults when a field is absent; an explicit override wins. Specialists can set
these through the target API/UI. A noisy cellular link can raise loss tolerance; a mission-critical
circuit can lower it.

### Noise guardrails

- Minimum sample floor is enforced before loss/percentile evaluation (default 15; profile values
  above).
- Auto-trace cooldown is 10 minutes by default, configurable per target from 300–900 s.
- One active diagnostic per target; global queue cap 50.
- Upstream-down/maintenance suppression is applied before enqueueing.
- Trigger evaluation uses rolling windows, not single packets; a 2–5% random-loss simulation must not
  open repeated incidents or auto-traces.

### MTR computation

For each hop, send `probes_per_hop` (default 3, maximum 10) attempts spaced by `probe_interval_ms`.
Aggregate from the *received* responses:

- `sent_count`, `recv_count`, `loss_pct = (sent-recv)/sent*100`;
- `rtt_min_us`, `rtt_avg_us`, `rtt_max_us`, `jitter_us` (mean absolute consecutive difference);
- `last_rtt_us`;
- `hop_ip` (first/most frequent responder), `hop_hostname`, `asn`, `as_org`;
- `statuses` (ICMP status names/TCP result);
- `loss_is_probable_rate_limit`: true when hop *k* has loss > 0 while the next responding hop or the
  destination has loss == 0 (and its RTT did not rise proportionally); this is a **flag**, not a
  factual assertion.

True/false loss is a heuristic. The UI shows “apparent loss (possible control-plane rate limit)” and
never suppresses the raw values.

ECMP: collect distinct responding `hop_ip` values across attempts. A run with more than one responder
at a hop records a sorted tuple. `path_hash` is SHA-256 of the ordered `(hop_index, sorted(responders))`
tuples. Comparing `path_hash` across runs shows a route change. A path change alone is not an alert;
the rules in section 7 decide whether it matters.

## 5. PMTUD, TCP and enrichment

### PMTUD

- Send DF probes at sizes `[576, 1200, 1400, 1472, 1500]` (configurable), from smaller to larger,
  until failure.
- A success at size *n* and failure at *m>n* is an MTU ceiling between them.
- `ICMP Type 3 Code 4` (fragmentation needed) is recorded explicitly; a timeout without an ICMP error
  is a **possible blackhole** and is labelled differently.
- `mtu_blackhole` = a small size (≤1200) succeeds while the required/large size (≥1472) times out or
  reports fragmentation needed, with DF set.
- The run records every size/result. The UI shows the table and the suggested path MTU.

### TCP handshake timing

The `tcp` path mode and the TCP probe report:

- SYN-to-SYN-ACK latency, measured separately from ICMP;
- connection refused versus timeout versus no route;
- the resolved destination address and port.

### Reverse DNS and ASN

- Reverse DNS uses the system resolver (`PTR`), cached for 1 hour, timeout 2 s.
- ASN uses Team Cymru DNS (`origin.asn.cymru.com`/`asn.cymru.com`) for public addresses; private/
  loopback/link-local addresses are labelled `private`, `loopback`, `link-local` locally with no
  external lookup.
- Both are best effort: a failure leaves the field null and never fails the trace.
- ASN lookup is disabled by default on an air-gapped deployment and can be disabled by setting
  `PINGMONITOR_ASN_LOOKUP=0`.

## 6. Data model

New migration `0004` adds:

```sql
CREATE TABLE trace_runs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  target_id BIGINT REFERENCES targets(id) ON DELETE CASCADE,
  worker_id INT NOT NULL REFERENCES probe_workers(id),
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ,
  mode TEXT NOT NULL CHECK (mode IN ('icmp','udp','tcp')),
  probe_impl TEXT NOT NULL DEFAULT 'icmp-api',
  dest_port INT,
  max_hops INT NOT NULL,
  packet_size INT NOT NULL,
  df_flag BOOLEAN NOT NULL DEFAULT false,
  probes_per_hop INT NOT NULL,
  path_hash CHAR(64),
  status TEXT NOT NULL CHECK (status IN ('running','completed','failed','cancelled')),
  error_detail TEXT,
  initiated_by TEXT,
  diagnostic_job_id BIGINT
);
CREATE INDEX ix_trace_runs_target_started ON trace_runs(target_id, started_at DESC);

CREATE TABLE trace_hops (
  run_id BIGINT NOT NULL REFERENCES trace_runs(id) ON DELETE CASCADE,
  hop_num INT NOT NULL,
  hop_ip INET,
  hop_ip_alt INET[],
  hop_hostname TEXT,
  asn INT,
  as_org TEXT,
  sent_count INT NOT NULL,
  recv_count INT NOT NULL,
  loss_pct NUMERIC(6,3) NOT NULL,
  rtt_min_us INT,
  rtt_avg_us INT,
  rtt_max_us INT,
  jitter_us INT,
  last_rtt_us INT,
  probable_rate_limit BOOLEAN NOT NULL DEFAULT false,
  statuses TEXT[],
  PRIMARY KEY (run_id, hop_num)
);

CREATE TABLE diagnostic_jobs (
  id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  requested_by TEXT NOT NULL,
  target_id BIGINT REFERENCES targets(id) ON DELETE CASCADE,
  worker_id INT NOT NULL REFERENCES probe_workers(id),
  tool_type TEXT NOT NULL CHECK (tool_type IN ('mtr','pmtud','tcp_probe','dns_trace')),
  params_json JSONB NOT NULL DEFAULT '{}'::jsonb,
  status TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed','cancelled')),
  triggered_by TEXT NOT NULL DEFAULT 'manual',
  incident_id BIGINT REFERENCES alert_incidents(id) ON DELETE SET NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  started_at TIMESTAMPTZ,
  finished_at TIMESTAMPTZ,
  output_summary JSONB,
  error_detail TEXT
);
CREATE INDEX ix_diagnostic_jobs_status_created ON diagnostic_jobs(status, created_at);
CREATE INDEX ix_diagnostic_jobs_target_auto ON diagnostic_jobs(target_id, created_at)
  WHERE triggered_by = 'auto_rule';
```

Migration `0005` adds `triggered_by` and `incident_id`; it also indexes the auto-rule lookup used for
the cooldown.

Optional `trace_hops.asn`/`as_org` enrich; no separate ASN table in stage 1.

`trace_runs`/`trace_hops` are diagnostic history, not a replacement for `probe_samples`. They are
retained for 90 days; `diagnostic_jobs` for 90 days. A retention task deletes older rows by
`started_at`/`created_at`.

Migration `0006` adds per-target tuning:

```sql
ALTER TABLE targets
  ADD COLUMN auto_trace_profile TEXT NOT NULL DEFAULT 'default'
    CHECK (auto_trace_profile IN ('default','clean','noisy')),
  ADD COLUMN alert_overrides_json JSONB NOT NULL DEFAULT '{}'::jsonb;
```

`alert_overrides_json` is keyed by rule metric (`loss_pct`, `consecutive_timeouts`, `rtt_p95_us`,
`jitter_us`) and may contain `threshold`, `window_seconds`, `min_samples`, `baseline_multiplier` and
`auto_trace_cooldown_s`. Unknown keys are ignored.

## 7. Execution architecture and safety

### Auto-trace trigger flow

The evaluator owns anomaly detection; the diagnostic service owns the bounded queue.

1. **Detect** when `AlertEvaluator` opens a Down or quality incident (consecutive timeouts ≥3,
   loss above the quality threshold, or p95 RTT above the ceiling/baseline).
2. **Cooldown/deduplicate** using `last_auto_trace_at` for `(target_id, worker_id)`:
   default 10 minutes. Skip if a diagnostic job for the target is queued/running.
3. **Suppress leaves** when an upstream dependency is already down/maintenance, or when the target
   is in a maintenance window. The evaluator already computes both conditions; pass them into the
   trigger rather than re-querying ambiguously.
4. **Enqueue** `diagnostic_jobs(tool_type='mtr', requested_by='auto_rule',
   triggered_by='auto_rule', incident_id=…)` with `max_hops=30`, `probes_per_hop=3`, a 10 s
   deadline and the anomaly timestamp/kind in `params_json`.
5. **Correlate** the resulting `trace_runs`/`trace_hops` back through
   `trace_runs.diagnostic_job_id → diagnostic_jobs.incident_id`. The incident detail can show the
   pre-spike previous run, the spike run, and the post-recovery run.

The cooldown is persisted by querying the latest `auto_rule` job for the target, not only an
in-process map, so a service restart cannot create a trace storm. A global cap and the interactive
queue cap still apply.

### MTU probe algorithm

The probe payload is the ICMP payload; wire MTU is payload + headers. IPv4 ICMP overhead is
**28 bytes** (20 IPv4 + 8 ICMP). IPv6 ICMPv6 overhead is **48 bytes** (40 IPv6 + 8 ICMPv6); IPv6 is
not enabled in this stage but the API records the family/header overhead and rejects IPv6 rather than
reporting a wrong MTU.

Bounded search:

1. `low = min_payload` (IPv4 default 548 → 576 wire) and `high = max_payload` (IPv4 default 1472 →
   1500 wire), `step_tolerance = 1` (or 8–16 for fast scanning).
2. Probe `high` with DF=1.
   - success → path MTU = high + 28, done;
   - failure/PTB → continue.
3. At most 8 iterations while `high - low > step_tolerance`:
   - `mid = low + (high-low)//2`;
   - success → `low = mid`;
   - fragmentation-needed/PTB → `high = mid`, using the reported `next_mtu - 28` when valid;
   - silent timeout → `high = mid` and mark that a timeout was observed.
4. Verify `low` with a final DF=1 probe; if it fails, report `unreachable/filtered` rather than
   claiming an MTU.
5. Probe budget ≤10 DF packets; hard timeout 10 s.
6. Classification:
   - **path-mtu-found** — `low + 28` succeeds and larger probes fail/PTB;
   - **mtu-blackhole** — large DF probes time out without PTB, while a smaller DF/non-DF probe
     succeeds;
   - **unreachable/filtered** — even `min_payload` fails;
   - **clear** — `max_payload` succeeds.

The result stores every size/result and the classification; no binary-search state is persisted.

### Pools and limits

- **Scheduled path watchers:** low frequency (default 5 min, minimum 60 s), one MTR run per critical
  target, queued through the scheduled pool. Never starts a run if one is active for the target.
- **Interactive specialist runs:** separate queue/worker with a 15 s MTR deadline and a 10 s PMTUD
  hard cap. Results are returned by polling the job; progress is emitted on the live channel.
- `max_active_per_target = 1` across both pools; `max_active_per_worker = 4` interactive + 2
  scheduled; queue cap 50. A full queue returns 429, never silently drops.
- Rate limit per session: 1 run per 5 s and 10 runs per 5 min; per target: 1 per 30 s.
- Each run is wrapped in `asyncio.wait_for`; cancellation closes sockets and marks the job/run
  `cancelled`.

### Privilege and audit

The API process never opens raw sockets. The probe worker owns raw/TTL capability; a future Windows
service split can run only that worker with the required privilege. The current local worker runs as
`LocalService`; the API only enqueues and reads results.

Every request records `requested_by`, target, tool, protocol/port and a sanitized parameter set.
Auto jobs record `triggered_by='auto_rule'` and `incident_id`. Output is bounded: no command lines,
arbitrary payload contents or raw packet dumps.

## 8. Rules and automatic capture

### Auto-trace on ping anomaly

When the v2 evaluator opens a Down or latency/loss quality incident for a target, it enqueues one
scheduled snapshot MTR (3 probes/hop) if no trace is active. The snapshot is linked to the incident
(`diagnostic_job_id`) and is visible in its detail. Rate: one capture per target per 5 minutes.

### Route-change evidence

Compare `path_hash` of the latest run with the previous completed run. If it changes while a firing
incident exists, add a `route_change` health event detail/incident annotation. This is evidence, not
an alert by itself.

### MTU blackhole flag

A PMTUD job with `mtu_blackhole=true` opens/annotates a warning diagnostic finding. It does not page by
default; operators can promote it to a rule in a later phase.

## 9. API and UI

- `POST /api/diagnostics/traces` — start MTR/path/PMTUD/TCP run; returns job/run id.
- `GET /api/diagnostics/jobs/{id}` — status, params, summary, run id.
- `GET /api/targets/{id}/traces?limit=…` — recent runs and hops.
- `GET /api/targets/{id}/traces/{run_id}` — one run with hop table.
- Existing `/api/tools/traceroute` remains the simple one-shot interactive tool; it can delegate to
  the path engine after the cutover.

UI:

- Tools → **Path diagnostics** panel: target, mode (ICMP/UDP/TCP), port, hops, probes/hop, payload/DF,
  PMTUD sizes.
- Result: hop table with loss, RTT min/avg/max/last/jitter, reverse DNS/ASN, probable-rate-limit flag,
  ECMP responders, path hash.
- PMTUD table with size/DF/result and blackhole banner.
- Target detail → recent path runs with route-change markers.

## 10. Implementation stages

1. Docs/ADRs and task/test cases (this document).
2. Migration `0004` + models + retention.
3. Path probe engine: ICMP MTR, UDP, TCP-SYN, PMTUD, reverse DNS/ASN, path hash and loss heuristic.
4. Diagnostic job queue, limits, audit, API.
5. UI Tools path panel and target trace history.
6. Evaluator auto-capture and route-change annotation.
7. Load/soak validation and rollout.

Each stage is additive; the existing ping engine and `/api/tools/*` stay working.

## 11. Acceptance cases

- ICMP MTR over a known path returns hops with sent/recv/loss/RTT/jitter and a stable path hash.
- A hop with apparent loss followed by a clean hop is flagged probable rate-limit, not silently
  treated as congestion.
- UDP and TCP modes return either hop data or an explicit “raw socket/TTL capability unavailable”
  error; the API never hangs.
- PMTUD reports fragmentation-needed versus blackhole distinctly and flags a 1200-ok/1500-fail path.
- TCP timing reports SYN-to-SYN-ACK separately from ICMP and distinguishes refused/timeout.
- Reverse DNS/ASN failures leave fields null and do not fail a run.
- A second interactive run for the same target is rejected/queued per the limits; a 50-job queue
  returns 429.
- Killing a run marks it cancelled and closes its sockets.
- Auto-capture creates exactly one MTR per target/incident window and links it to the incident.
- Existing ping/Tools behaviour is unchanged when path diagnostics are disabled.
- ICMP 100% loss falls back to TCP/DNS within the 15 s budget and records the fallback.
- A silent TTL hop is retained as `*` and the trace continues to the destination.
- Filtered PMTU (large DF timeout, small DF and non-DF success) is classified blackhole; small DF
  failure with non-DF success is `icmp-filtered`, not unreachable.
- Clean/noisy profile defaults and per-target overrides are applied; 2–5% random loss does not produce
  repeated auto-traces inside the cooldown.
