# Probe Telemetry and Alerting — Technical Design

**Status:** The v2 runtime and host-target compatibility are implemented. PostgreSQL integration,
production shadow validation, legacy retirement and the 24-hour 500-target soak remain release gates.
Migrations `0002`/`0003` define the v2 telemetry schema and migration `0009` adds the explicit
host-to-target mapping. Backfill, scheduler/worker, protocol probes, ingestion/rollups, durable alert
evaluator, v2 API/UI, retention/shadow tooling and load harness are in place.
**Date:** 12 December 2026
**Scope:** Version 2 of PulseMonitor: immutable probe samples, rollups, distributed workers and stateful
alert evaluation.
**Supersedes:** the single `ping_results` + `ping_hourly` model described in `ARCHITECTURE.md` for new
telemetry. The existing tables remain during the migration.

### Implementation status

| Part | Status |
|---|---|
| Design and ADR-019…025 | complete |
| Migration `0002`: tables, partition helpers, seed worker and rules | complete (TASK-063) |
| Backfill from 1.1.x | complete (TASK-064) |
| Scheduler, local worker and leases | complete (TASK-065) |
| ICMP, TCP-connect and bounded UDP probes, DNS timing | complete (TASK-066) |
| Ingestion queue/writer and exact 1m/1h rollups, sealing | complete (TASK-067) |
| Durable evaluator: hysteresis, maintenance/dependency suppression, incidents, flap | complete (TASK-068) |
| v2 target/incident API, targets/alerts UI, Degraded/Unknown and public states | complete (TASK-069) |
| Retention/partition maintenance, shadow comparison, guarded retirement, load harness | complete (TASK-070; 24h soak pending) |

`PulseMonitor.exe --backfill-v2` copies legacy host configuration, raw results, hourly rollups and
outage events through the explicit `targets.legacy_host_id` mapping; IDs are not inferred to match.
By default it holds `SHARE ROW EXCLUSIVE` locks on the legacy tables and ping partitions, so legacy
writes are frozen for the copy and checksum verification, then resume on commit. The command is
idempotent and has `--verify-only` and a deliberate `--no-freeze` escape hatch. Because the copy is one
transaction, plan a maintenance window: on a full 14-day raw table the writer is blocked for the
duration of the copy. Stop the service during backfill and verification so concurrent v2 samples do
not invalidate telemetry parity.

The `ProbeScheduler` gives every target its own interval, spreads new targets deterministically
inside their interval and applies an 8% deterministic jitter per round. `LocalProbeWorker` dispatches
up to a bounded concurrency, takes a per-target lease with a TTL longer than the probe timeout, calls
`ProbeExecutor` in a thread (ICMP, TCP-connect or bounded UDP), hands the result to a callback and
reschedules. `ProbeExecutor` records DNS lookup time for hostnames and enforces the target timeout in
each protocol. `IngestionWriter`/`IngestionService` turn completed probes into immutable samples and
exact rollups. `AlertEvaluator` applies the seeded rules with durable state, suppression and incidents.
These components run in the service. Compatibility/shadow mode keeps the legacy runner available; the
`PINGMONITOR_V2_RUNTIME=1` setting disables it after backfill and parity checks pass.

The `hosts` table remains physical and preserves stable host IDs for the compatibility API and
historical data. Each mapped target records its host through `legacy_host_id`; target IDs may differ.
Legacy telemetry/event tables are eligible for archival only after shadow comparison and readiness
checks pass. `alembic check` reports no difference between the migration and the ORM metadata.

## 1. Goals and non-goals

### Goals

1. Keep every individual probe result for a short, explicit retention window so a spike or a single
   ICMP error can be inspected after the fact.
2. Answer trend questions for 90 days and 2 years without scanning raw rows.
3. Evaluate alert rules over rolling windows with trigger and clear hysteresis, so one lost packet
   never pages anyone.
4. Decouple scheduling, probing, ingestion and evaluation: a slow target must not delay a healthy one,
   and a database stall must not stop probing.
5. Support multiple probe workers (vantage points) without duplicate probes, while keeping a
   single-machine installation working with one local worker.
6. Preserve the current host/console experience during the migration.

### Non-goals for this design

- Email, SMS, chat or webhook **delivery**. The design stores incidents and exposes their lifecycle;
  notification channels are a separate decision.
- IPv6, SNMP, HTTP checks and arbitrary shell commands.
- A remote-worker control protocol over the internet. The schema supports workers; the first
  implementation ships one local worker and the lease model for later workers.
- Replacing PostgreSQL with a dedicated time-series database. Partitioned PostgreSQL is sufficient at
  the stated scale.

## 2. Quality-attribute scenarios

| Scenario | Target |
|---|---|
| 500 targets, 5 s interval, 1 worker | ~8.6 M samples/day; ingestion acknowledged within 2 s of a batch flush |
| Database unavailable for 5 minutes | Probing continues; completed samples buffer in memory and are written when it returns, within the buffer cap |
| Slow target (timeout) among healthy targets | Other targets keep their schedule; no head-of-line blocking |
| A target loses one packet | No Down incident; health may be Degraded only if the window rule is met |
| A target is truly down for 30 s | Down incident fires within 15–20 s of the fifth consecutive timeout |
| A target recovers | Incident resolves only after the clear window, not on the first reply |
| Alert evaluation | Every 15 s; reads only indexed windows; completes in < 5 s for 500 targets |
| Chart query, 7 days | Uses 1-minute rollups; < 300 ms |
| Worker crash | Its lease expires; another worker may take over; duplicate samples are idempotent |
| Clock skew between workers | Samples carry collector time; scheduling uses monotonic local time; skew limit documented |

## 3. Current state and what changes

### Today

| Current object | Present role | Problem for this design |
|---|---|---|
| `hosts` | One row per monitored endpoint, name/address/group/notes/enabled | No protocol, port, per-target interval, tags, site or subnet |
| `ping_results` | Raw ICMP result per host, daily partitions, 7 days | One protocol, no worker, no TTL/ICMP metadata, no append-only key |
| `ping_hourly` | Sent/received/min/sum/max per hour, 1 year | No p95/p99, jitter, loss streak or worker dimension |
| `status_events` | Down/up transitions | Only stores Down, not Degraded/flap/alert lifecycle |
| In-memory `StateTracker` | Up/Suspect/Down, 5-minute loss window | Single process, no worker dimension, not an alert rule engine |
| `settings` | Global interval/timeout/thresholds | Cannot express per-target interval/protocol or per-rule windows |

### Target model

`targets` is the canonical configuration table. The physical `hosts` table remains a stable
compatibility/history identity, linked to a target by `targets.legacy_host_id`; the IDs need not match.
The UI retains the words **Description** and **Host**, while `/api/hosts` preserves its legacy ID
contract and reads/writes the linked target configuration (ADR-052).

## 4. Target architecture

```
                         ┌────────────────────────────────────────────┐
                         │              PostgreSQL                    │
                         │ targets, probe_workers, leases             │
                         │ probe_samples (partitioned, append-only)   │
                         │ probe_rollups_1m / _1h                    │
                         │ target_states, target_health_events        │
                         │ alert_rules, alert_rule_states, incidents  │
                         │ maintenance_windows, dependencies          │
                         └──────────────▲─────────────────────────────┘
                                        │ batches / upserts
┌───────────┐   due jobs   ┌────────────┴──────────┐   batches   ┌──────────────────┐
│ Scheduler │─────────────▶│ Probe workers         │────────────▶│ Ingestion writer │
│ (leases)  │              │ ICMP / TCP / UDP      │             │ samples+rollups  │
└───────────┘              │ bounded concurrency   │             │ target_states    │
                           └───────────────────────┘             └────────┬─────────┘
                                                                        │
┌───────────────┐   incidents/rules   ┌──────────────────────────┐      │
│ Alert engine  │◀────────────────────│ 1m/1h rollup builder    │◀─────┘
│ rolling windows│                    │ (late samples recompute) │
└───────┬───────┘                    └──────────────────────────┘
        │ incidents + state
        ▼
   API / WebSocket / console / public view
```

In the first implementation the scheduler, workers, writer and evaluator run inside the existing
`PulseMonitor` Windows service. The boundaries are interfaces, so a worker can later move to another
machine and poll a lease API.

## 5. Data model

All times are UTC (`TIMESTAMPTZ`). Identifiers are `BIGINT` identity unless stated. Money-style float
rounding is avoided: latency is stored in integer microseconds.

The requested entity list is the core. The following additions are deliberate and explained where they
appear: `probe_samples.sample_id` (partition-safe identity), `target_health_events` (flap counting),
`target_baselines` (reproducible latency comparison), `alert_rule_states` (durable hysteresis),
`probe_leases` (duplicate-probe prevention), and `maintenance_windows`/`target_dependencies` (the
requested noise guardrails need rows).

### 5.1 `targets`

```sql
CREATE TABLE targets (
  id                BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name              VARCHAR(200) NOT NULL,
  host_or_ip        VARCHAR(253) NOT NULL,
  site              VARCHAR(100),
  subnet            VARCHAR(64),
  tags_json         JSONB NOT NULL DEFAULT '{}'::jsonb,
  protocol          VARCHAR(8) NOT NULL DEFAULT 'icmp'
                      CHECK (protocol IN ('icmp','tcp','udp')),
  port              INTEGER CHECK (port BETWEEN 1 AND 65535),
  interval_ms       INTEGER NOT NULL DEFAULT 5000 CHECK (interval_ms >= 1000),
  timeout_ms        INTEGER NOT NULL DEFAULT 1000 CHECK (timeout_ms BETWEEN 50 AND 60000),
  payload_bytes     INTEGER NOT NULL DEFAULT 56 CHECK (payload_bytes BETWEEN 0 AND 65507),
  df_flag           BOOLEAN NOT NULL DEFAULT false,
  dscp              SMALLINT NOT NULL DEFAULT 0 CHECK (dscp BETWEEN 0 AND 63),
  dns_check_enabled BOOLEAN NOT NULL DEFAULT false,
  enabled           BOOLEAN NOT NULL DEFAULT true,
  created_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at        TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_target_port CHECK (
    (protocol = 'icmp' AND port IS NULL) OR
    (protocol IN ('tcp','udp') AND port IS NOT NULL)
  )
);

CREATE INDEX ix_targets_enabled_name ON targets (enabled, name);
CREATE INDEX ix_targets_site ON targets (site) WHERE site IS NOT NULL;
CREATE INDEX ix_targets_tags ON targets USING GIN (tags_json);
-- A unique constraint with a nullable port would allow duplicate ICMP rows, so split it.
CREATE UNIQUE INDEX uq_targets_icmp ON targets (host_or_ip) WHERE protocol = 'icmp';
CREATE UNIQUE INDEX uq_targets_port ON targets (host_or_ip, protocol, port)
  WHERE protocol IN ('tcp','udp');
```

Rules:

- `port` is required for `tcp`/`udp` and must be null for `icmp`. Enforced by a check constraint.
- `interval_ms` is per target, minimum 1 s. The global interval remains the default for new targets.
- `payload_bytes` applies to ICMP echo payload and UDP payload; TCP ignores it (0 allowed).
- `df_flag`, `dscp` and `payload_bytes` are administrator-only fields; the form shows them in an
  advanced section.
- A hostname is allowed; `dns_check_enabled` controls whether DNS lookup time is recorded separately.

### 5.2 `probe_workers`

```sql
CREATE TABLE probe_workers (
  id               INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name             VARCHAR(100) NOT NULL UNIQUE,
  region_or_site   VARCHAR(100),
  source_ip        INET,
  status           VARCHAR(16) NOT NULL DEFAULT 'active'
                     CHECK (status IN ('active','draining','offline')),
  last_heartbeat_at TIMESTAMPTZ,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

The installer seeds `(id=1, name='local', region_or_site='local')`. Existing results are backfilled
with `worker_id=1`. A worker is not trusted just because it appears in this table; a future remote
worker uses a token or mTLS (ADR-024).

### 5.3 `probe_samples` — append-only telemetry

```sql
CREATE TABLE probe_samples (
  sample_id       BIGINT GENERATED ALWAYS AS IDENTITY,
  target_id       BIGINT       NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id       INTEGER      NOT NULL REFERENCES probe_workers(id),
  ts              TIMESTAMPTZ  NOT NULL,
  status          SMALLINT     NOT NULL, -- 0=ok, 1=timeout, 2=icmp_error/net_error
  rtt_us          INTEGER,
  dns_lookup_us   INTEGER,
  ttl             SMALLINT,
  icmp_type       SMALLINT,
  icmp_code       SMALLINT,
  error_detail    VARCHAR(128),
  PRIMARY KEY (sample_id, ts),
  CONSTRAINT ck_sample_status CHECK (status IN (0,1,2)),
  CONSTRAINT ck_sample_ok_has_rtt CHECK (status <> 0 OR rtt_us IS NOT NULL),
  CONSTRAINT uq_sample_natural UNIQUE (target_id, worker_id, ts)
) PARTITION BY RANGE (ts);

CREATE INDEX ix_samples_target_worker_ts
  ON probe_samples (target_id, worker_id, ts DESC);
CREATE INDEX ix_samples_ts_brin
  ON probe_samples USING BRIN (ts) WITH (pages_per_range = 32);
```

Decisions:

- **`sample_id` is added** to the proposed schema because a partitioned table needs the partition key
  in its primary key and ingestion needs a stable row identity. It is not exposed in the UI.
- `ts` is the **completion time** recorded by the collector, not the worker's wall clock and not the
  scheduled time. Ordering and windows use this value. A future `scheduled_at` column can be added for
  schedule-lag analysis without changing the window semantics.
- `UNIQUE (target_id, worker_id, ts)` makes a retried batch idempotent. Ingestion uses
  `ON CONFLICT DO NOTHING`; a genuine second probe at the exact same timestamp is dropped rather than
  double-counted.
- `status=0` requires `rtt_us`. `status=1` has no TTL/type. `status=2` carries the ICMP type/code or a
  bounded error string (never a stack trace, never a shell command line).
- Append-only: no `UPDATE`/`DELETE` except retention. Corrections arrive as new samples.

Partitions are UTC days, created ahead by the maintenance job and by a reusable
`create_probe_samples_partition(day)` function, mirroring the existing ping partition function.

### 5.4 `probe_rollups_1m` and `probe_rollups_1h`

```sql
CREATE TABLE probe_rollups_1m (
  target_id             BIGINT      NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id             INTEGER     NOT NULL REFERENCES probe_workers(id),
  bucket_start          TIMESTAMPTZ NOT NULL,
  sent_count            INTEGER     NOT NULL,
  ok_count              INTEGER     NOT NULL,
  loss_pct              NUMERIC(6,3) NOT NULL,
  rtt_min_us            INTEGER,
  rtt_avg_us            NUMERIC(10,2),
  rtt_p95_us            INTEGER,
  rtt_p99_us            INTEGER,
  rtt_max_us            INTEGER,
  jitter_us             INTEGER,
  consecutive_loss_max  INTEGER     NOT NULL DEFAULT 0,
  PRIMARY KEY (target_id, worker_id, bucket_start)
) PARTITION BY RANGE (bucket_start);
```

`probe_rollups_1h` has the same columns plus `sealed_at TIMESTAMPTZ` (null means the hour is still open)
and is partitioned by month. Buckets are aligned to the UTC epoch (`floor(epoch(ts)/60)*60`).
Definitions:

- `sent_count`: every sample, including timeouts/errors.
- `ok_count`: samples with `status=0`; `loss_pct = (sent - ok) / sent * 100`, rounded to 3 decimals.
- `rtt_*`: over `status=0` samples only; `NULL` when there are none.
- `p95`/`p99`: exact percentile over the bucket's raw samples, computed when the bucket is written or
  recomputed. No approximation in the first implementation; a 1-minute bucket at 5 s holds ~12 rows.
- `jitter_us`: mean absolute difference between consecutive successful RTTs inside the bucket,
  rounded to the nearest microsecond; `NULL` with fewer than two successful samples. This is the
  metric the alert rule uses; it is not RFC 3550 interarrival jitter.
- `consecutive_loss_max`: the longest run of non-ok samples inside the bucket.
- `sealed_at`: only on 1-hour rows; set when the hour is final and never changed afterwards.

The 1-hour rollup is **recomputed from raw samples when the hour closes**, so its p95/p99 are exact and
not an average of 1-minute percentiles. After raw retention drops a day, the hour is already built.
Late samples recompute the affected 1-minute bucket and, while the hour is still open, its 1-hour
bucket.

### 5.5 `target_states` — live snapshot

```sql
CREATE TABLE target_states (
  target_id            BIGINT   NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id            INTEGER  NOT NULL REFERENCES probe_workers(id),
  health_state         VARCHAR(16) NOT NULL
                         CHECK (health_state IN ('up','degraded','down','unknown')),
  state_since          TIMESTAMPTZ NOT NULL,
  last_rtt_us          INTEGER,
  current_loss_streak  INTEGER NOT NULL DEFAULT 0,
  flap_count_1h        INTEGER NOT NULL DEFAULT 0,
  last_sample_at       TIMESTAMPTZ,
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (target_id, worker_id)
);
```

`target_states` is written in the same transaction as the sample batch. It is a cache of the latest
state, not the audit trail; `target_health_events` is the trail.

Health-state semantics:

| State | Meaning |
|---|---|
| `up` | The target is answering within its rules |
| `degraded` | It answers, but at least one quality rule (loss/latency/jitter/flap) is firing and the Down rule is not |
| `down` | The Down rule is firing (no successful reply for the trigger window) |
| `unknown` | No sample yet, worker offline, or target paused |

Precedence is `down > degraded > up`; `unknown` only applies before the first sample or when the worker
is unavailable. A critical **quality** rule (for example loss above 20 %) still means Degraded because
the target is answering; severity is shown on the incident. `state_since` changes only when
`health_state` changes. `current_loss_streak` counts consecutive
non-ok samples. `flap_count_1h` is the count of `up ↔ down|degraded` transitions in the trailing hour;
it is maintained from `target_health_events` and recomputed by the evaluator on restart.

### 5.6 `target_health_events` — extension required by flapping

The proposed entity list did not include this table, but `flap_count_1h` cannot be maintained reliably
from an in-memory counter across restarts without it.

```sql
CREATE TABLE target_health_events (
  id           BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  target_id    BIGINT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id    INTEGER NOT NULL REFERENCES probe_workers(id),
  from_state   VARCHAR(16) NOT NULL,
  to_state     VARCHAR(16) NOT NULL,
  at           TIMESTAMPTZ NOT NULL,
  reason       VARCHAR(64)
);
CREATE INDEX ix_health_events_target_at ON target_health_events (target_id, at DESC);
```

This replaces the role of `status_events` for the new engine. The legacy `status_events` remains the
source for the old Logs page until the UI moves to `target_health_events`; then it is retired.

### 5.7 `alert_rules`

```sql
CREATE TABLE alert_rules (
  id                   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name                 VARCHAR(120) NOT NULL UNIQUE,
  metric               VARCHAR(32) NOT NULL
                         CHECK (metric IN ('consecutive_timeouts','loss_pct','rtt_p95_us',
                                           'jitter_us','flap_count_1h')),
  operator             VARCHAR(8) NOT NULL CHECK (operator IN ('gt','gte','lt','lte')),
  threshold_value      NUMERIC(12,3) NOT NULL,
  baseline_multiplier  NUMERIC(5,2) CHECK (baseline_multiplier > 0),
  window_seconds       INTEGER NOT NULL CHECK (window_seconds BETWEEN 10 AND 604800),
  min_samples          INTEGER NOT NULL DEFAULT 10 CHECK (min_samples >= 1),
  clear_window_seconds INTEGER NOT NULL CHECK (clear_window_seconds BETWEEN 10 AND 604800),
  severity             VARCHAR(8) NOT NULL CHECK (severity IN ('warning','critical')),
  enabled              BOOLEAN NOT NULL DEFAULT true,
  description          TEXT,
  created_at           TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at           TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

Rules are global; per-target overrides are a later extension (`alert_rule_targets`). The seeded rules
are in section 7.

### 5.8 `alert_incidents`

```sql
CREATE TABLE alert_incidents (
  id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  rule_id            BIGINT NOT NULL REFERENCES alert_rules(id),
  target_id          BIGINT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id          INTEGER NOT NULL REFERENCES probe_workers(id),
  state              VARCHAR(12) NOT NULL CHECK (state IN ('firing','resolved')),
  opened_at          TIMESTAMPTZ NOT NULL,
  resolved_at        TIMESTAMPTZ,
  peak_value         NUMERIC(12,3),
  last_value         NUMERIC(12,3),
  sample_count       INTEGER NOT NULL DEFAULT 0,
  suppressed         BOOLEAN NOT NULL DEFAULT false,
  suppressed_by      BIGINT REFERENCES targets(id),
  CONSTRAINT ck_incident_resolved CHECK (
    (state='firing' AND resolved_at IS NULL) OR (state='resolved' AND resolved_at IS NOT NULL)
  )
);
CREATE UNIQUE INDEX uq_incident_open
  ON alert_incidents (rule_id, target_id, worker_id)
  WHERE state = 'firing';
CREATE INDEX ix_incidents_target_opened ON alert_incidents (target_id, opened_at DESC);
```

One firing incident per rule/target/worker; opening is idempotent. Resolving sets `resolved_at` once.
`peak_value` is the most extreme value observed while firing. `suppressed` records that maintenance or
an upstream dependency muted it; a suppressed incident still has a lifecycle but is not shown as an
actionable alert.

### 5.9 `alert_rule_states` — hysteresis persistence

```sql
CREATE TABLE alert_rule_states (
  rule_id          BIGINT NOT NULL REFERENCES alert_rules(id) ON DELETE CASCADE,
  target_id        BIGINT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id        INTEGER NOT NULL REFERENCES probe_workers(id),
  last_value       NUMERIC(12,3),
  condition_since  TIMESTAMPTZ,
  clear_since      TIMESTAMPTZ,
  last_evaluated_at TIMESTAMPTZ,
  PRIMARY KEY (rule_id, target_id, worker_id)
);
```

This is the durable form of the trigger/clear timers. On restart, an evaluator rebuilds the timers
from the persisted value and the rolling window rather than firing on a single sample.

### 5.10 Maintenance and dependencies

```sql
CREATE TABLE maintenance_windows (
  id          BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  name        VARCHAR(120) NOT NULL,
  starts_at   TIMESTAMPTZ NOT NULL,
  ends_at     TIMESTAMPTZ NOT NULL,
  target_id   BIGINT REFERENCES targets(id) ON DELETE CASCADE,
  site        VARCHAR(100),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (ends_at > starts_at)
);

CREATE TABLE target_dependencies (
  target_id           BIGINT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  depends_on_target_id BIGINT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  PRIMARY KEY (target_id, depends_on_target_id),
  CHECK (target_id <> depends_on_target_id)
);
```

`target_id NULL` in a maintenance window means every target at that site (or every target when site is
also null). Dependency cycles are rejected by the service before insert; a database recursive check is
not attempted in the first migration.

### 5.11 `target_baselines` — latency comparison

```sql
CREATE TABLE target_baselines (
  target_id    BIGINT NOT NULL REFERENCES targets(id) ON DELETE CASCADE,
  worker_id    INTEGER NOT NULL REFERENCES probe_workers(id),
  p50_us       INTEGER NOT NULL,
  sample_count INTEGER NOT NULL,
  computed_at  TIMESTAMPTZ NOT NULL,
  PRIMARY KEY (target_id, worker_id)
);
```

The baseline is the median of the 7-day 1-hour `rtt_avg_us` values, refreshed daily and on startup,
with at least 24 hours of history. A target with less history uses the fixed ceiling instead. Keeping
the baseline in a table makes the latency rule reproducible and avoids recomputing a week of rollups
on every evaluation.

### 5.12 `probe_leases` — duplicate-probe prevention

```sql
CREATE TABLE probe_leases (
  target_id   BIGINT PRIMARY KEY REFERENCES targets(id) ON DELETE CASCADE,
  worker_id   INTEGER NOT NULL REFERENCES probe_workers(id),
  lease_until TIMESTAMPTZ NOT NULL,
  owner_token UUID NOT NULL,
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
```

A worker takes a lease with `INSERT ... ON CONFLICT ... DO UPDATE ... WHERE lease_until < now()` or
`SELECT ... FOR UPDATE SKIP LOCKED`, probes, then releases or renews. A crash expires the lease. The
single-process implementation uses an in-memory heap and writes the lease row for restart safety; it
does not need a message broker.

## 6. Polling and ingestion architecture

### 6.1 Scheduler

- Due time per target: `last_scheduled_at + interval_ms ± jitter`, where jitter is
  `uniform(-0.08, +0.08) * interval_ms` (8%, inside the requested 5–10%). Jitter is deterministic per
  target/round using a seeded hash, so a restart does not collapse all targets onto the same instant.
- Per-target `interval_ms` and `timeout_ms` override the global settings.
- A target that is Suspect/retrying uses `min(interval_ms, retry_ms)`; retry backoff caps at the
  target interval.
- A lease prevents two workers probing the same target simultaneously. Missed schedules do not
  produce a burst: at most one overdue probe is run, then the next due time advances.
- A due target is skipped if it is disabled, in maintenance, or its worker is at the concurrency cap.

### 6.2 Probe execution

| Protocol | Mechanism | Timeout | Recorded extra |
|---|---|---|---|
| `icmp` | Windows ICMP API (`IcmpSendEcho`), existing payload/options | `timeout_ms` enforced by the API | TTL/ICMP metadata when available |
| `tcp` | Socket connect, then close immediately | `timeout_ms` as the socket timeout | connect time, OS error |
| `udp` | One bounded datagram to the configured port; **strict reply-expected** | `timeout_ms` | error detail; silence is a timeout |

DNS timing is recorded for hostnames (not IPv4 literals) around the cached resolver call. A DNS
failure is `status=2` with a bounded reason and the lookup time. The raw socket and ICMP calls remain in
`network/`; no shell is used. Per-worker in-flight cap defaults to 256; the pool is bounded
independently of the target count.

### 6.3 Ingestion

- Workers put completed `ProbeSample` values on a bounded queue. The writer flushes every second or
  at 1,000 rows.
- One transaction per batch:
  1. `INSERT ... ON CONFLICT DO NOTHING` into `probe_samples`.
  2. Upsert the affected 1-minute buckets (recompute exact percentiles and jitter for each bucket from
     its raw rows, or maintain incremental sums plus a bounded percentile reservoir; the first
     implementation recomputes the bucket).
  3. Upsert `target_states` and append `target_health_events` for health changes.
- If the database is down, the queue buffers up to a fixed cap (default 50,000 samples) and drops the
  oldest with a counter when full. Dropping is logged with the target/worker and time; the UI shows a
  data-loss indicator. This is the only place data is intentionally lost.
- Batches are idempotent; a retry cannot double-count.

### 6.4 Rollup builder

- 1-minute rollups are written on ingest; late samples recompute the affected bucket.
- 1-hour rollups close at `bucket_start + 1h + 60s`; the builder recomputes from raw once and then
  marks the hour sealed. A sealed hour is not rewritten. A sample that arrives after the seal is still
  stored in raw (if its partition exists) and corrects the 1-minute bucket, but it does not rewrite the
  sealed hour; that is the documented trade-off between exactness and avoiding an unbounded rewrite.
- A sample older than the retained raw partitions is rejected at ingestion rather than resurrecting a
  dropped day.
- Retention drops raw partitions only after their 1-minute and 1-hour rollups are present.
- Rollup build failures are retried; an alert on `target_states.updated_at` staleness is a maintenance
  check, not a target incident.

## 7. Alert evaluation

### 7.1 Evaluation loop

Every 15 seconds (configurable), for every enabled rule and every target/worker with recent samples:

1. Skip if the target is disabled, paused, in an active maintenance window, or has fewer than
   `min_samples` samples in the window (unless the rule is `consecutive_timeouts`, where the count
   itself is the sample count).
2. Compute the metric over the trailing `window_seconds` from **raw samples** (short windows) or
   1-minute rollups (windows longer than 15 minutes), exactly as defined below.
3. If the trigger condition holds, set `condition_since` if unset; clear `clear_since`.
4. For a window metric, open the incident when `condition_since` is at least `window_seconds` old.
   For `consecutive_timeouts`, open as soon as the trailing count reaches the threshold (the window
   only bounds the lookback; requiring 30 s on top of five timeouts would delay a 25-second outage).
5. If the trigger no longer holds, set `clear_since`; when the clear condition has held for
   `clear_window_seconds`, resolve the incident and reset the timers.
6. Persist `alert_rule_states`, the incident and `target_states.health_state` in one transaction.

Evaluation is idempotent: re-running the same window produces the same decision and does not create a
second firing incident (`uq_incident_open`).

### 7.2 Metric definitions

| Metric | Window | Definition |
|---|---|---|
| `consecutive_timeouts` | current | Count of trailing samples with `status != 0`; resets on `status=0` |
| `loss_pct` | `window_seconds` | `(sent - ok) / sent * 100` over raw samples; `min_samples` required |
| `rtt_p95_us` | `window_seconds` | Exact 95th percentile of successful RTTs over raw samples; `min_samples` successful replies required |
| `jitter_us` | `window_seconds` | Mean absolute difference of consecutive successful RTTs over raw samples; at least 2 replies |
| `flap_count_1h` | 3600 s | Count of `up ↔ down|degraded` transitions in `target_health_events` in the trailing hour |

### 7.3 Seeded rules

| Name | Metric | Trigger | Clear | Min samples | Severity |
|---|---|---|---|---|---|
| Host / Link Down | `consecutive_timeouts` | `>= 5` | 5 consecutive ok replies (clear window 30 s) | 5 | critical |
| Link Loss Warning | `loss_pct` | `> 5` over 120 s | `<= 5` for 120 s | 10 | warning |
| Link Loss Critical | `loss_pct` | `> 20` over 120 s | `<= 20` for 120 s | 10 | critical |
| Latency Degradation | `rtt_p95_us` | `> 150000` or `> 2.5 × baseline` over 180 s | below for 180 s | 20 | warning || High Jitter | `jitter_us` | `> 30000` over 120 s | below for 120 s | 10 | warning |
| Route Flapping | `flap_count_1h` | `>= 6` in 3600 s | `< 6` for 3600 s | 1 | warning |

The Down rule's 30-second window and 5 consecutive timeouts implement the requested behavior; the
`>= 10` / `loss_pct >= 95% over 30s` alternative is an OR branch in the same rule:
`consecutive_timeouts >= 5 OR (loss_pct >= 95 AND sent >= 10 over 30s)`. The trigger is the fifth
consecutive timeout; the 30-second window is the lookback and the clear window. Clear requires five
consecutive `ok` samples within that 30 s.

The latency rule uses `threshold_value` as the fixed ceiling (150 000 µs) and `baseline_multiplier`
2.5; the evaluator fires above `max(threshold_value, 2.5 × target_baselines.p50_us)` when a baseline
exists, otherwise above the ceiling alone.

**Baseline latency** is the 7-day median stored in `target_baselines` (section 5.11), refreshed daily.
If fewer than 24 hours of history exists, the fixed ceiling (150 ms) is used. This prevents a new
target from immediately firing on an unearned baseline.

### 7.4 Noise guardrails

- **Minimum samples** is enforced before any window rule can fire; a rule remains unknown rather than
  firing on one sample.
- **Hysteresis:** trigger and clear windows are independent; one good reply never clears a Down.
- **Maintenance windows** suppress opening a new incident and mark an existing one `suppressed`
  during the window. Suppressed incidents are not counted as action items.
- **Dependency suppression:** if any `target_dependencies.depends_on_target_id` currently has a firing
  critical Down incident, downstream incidents are opened as `suppressed` with `suppressed_by` set.
  They still resolve normally. A dependency cycle is rejected at configuration time.
- **Coalescing:** incidents are one per rule/target/worker; repeated evaluations update `last_value`
  and `peak_value`, never create duplicates.
- **Flap dampening:** the flap rule fires only after 6 transitions in an hour; individual transitions
  are visible in health history but do not page.

### 7.5 Incident lifecycle

```
unknown/up ──trigger window elapsed──▶ firing ──clear window elapsed──▶ resolved
                 │                         │
                 └── suppressed (maintenance/dependency) ──┘
```

- `opened_at` is when the trigger window was satisfied, not when the first bad sample arrived.
- `resolved_at` is when the clear window was satisfied.
- Re-firing after resolution creates a new incident.
- `peak_value` is the maximum (or minimum for `lt` metrics) observed while firing.
- The API never rewrites `opened_at`; it is immutable once written.

## 8. Retention, partitioning and capacity

| Data | Retention | Partitioning | Drop policy |
|---|---|---|---|
| `probe_samples` | 14 days | daily UTC range | drop whole day, only after rollups exist |
| `probe_rollups_1m` | 90 days | daily range | drop whole day |
| `probe_rollups_1h` | 2 years | monthly range | drop whole month |
| `target_health_events` | 1 year | monthly (or index only) | drop by month |
| `alert_incidents` | 2 years | none, indexed | archive/delete by month |
| `target_baselines` | current row per target/worker | none | replaced on refresh |
| `probe_leases` | current | none | delete expired rows daily |

Capacity at 500 targets and a 5-second interval:

- 8.64 M samples/day, ~121 M rows in 14 days.
- A sample row plus indexes is roughly 100–140 bytes, so raw storage is ~12–17 GB for 14 days.
- 1-minute rollups: 720 k rows/day, ~65 M rows for 90 days, ~5–8 GB.
- 1-hour rollups: 12 k rows/day, ~8.8 M rows for 2 years, < 2 GB.
- Partition maintenance runs daily at 03:00 UTC; the planner keeps 3 future daily partitions and the
  next two monthly partitions.

At 1-second intervals the raw volume multiplies by five (~43 M/day); 500 targets at 1 s is outside the
default capacity and must be a documented, tested configuration, not an assumption. Per-target
`interval_ms` is the control that keeps this bounded.

## 9. API and UI surface (implemented)

TASK-069 implements the v2 target, state, sample, series, worker, rule and incident reads, plus the
targets/alerts console pages and the public Degraded/Unknown states. The `/api/hosts` management
surface remains a compatibility facade with stable host IDs; it reads and updates linked target
configuration.

New/changed endpoints:

| Method and path | Purpose |
|---|---|
| `GET, POST /api/targets` | List/add canonical targets; `/api/hosts` is the stable-ID compatibility facade |
| `PATCH, DELETE /api/targets/{id}` | Edit/pause/remove |
| `GET /api/targets/{id}/samples` | Recent raw samples, paged by time |
| `GET /api/targets/{id}/series?range=…&step=1m\|1h` | Rollup series |
| `GET /api/targets/{id}/state` | `target_states` snapshot |
| `GET /api/workers` | Worker health/last heartbeat |
| `GET /api/alerts/rules`, `PATCH /api/alerts/rules/{id}` | Rule configuration |
| `GET /api/alerts/incidents`, `POST /api/alerts/incidents/{id}/ack` | Incident list and acknowledgement (ack is a later extension) |
| `GET /api/health/engine` | Scheduler lag, queue depth, drop counter, rollup lag |

UI:

- Health states add **Degraded** and **Unknown**; the grid shows the state and an alert badge with the
  highest firing severity.
- Target detail replaces raw `ping_results` charts with rollup series; a "raw samples" view is
  available for the retained window.
- A new **Alerts** section (page or console dialog) lists firing/resolved incidents, start/end, peak,
  rule and target; filters by severity/state/site.
- Settings gains per-target advanced fields (protocol, port, interval, timeout, payload, DF, DSCP,
  DNS timing) and rule thresholds/maintenance windows, subject to the existing permission model.
- Public view shows `up`, `degraded`, `down`, `unknown`; no alert details are exposed publicly.

## 10. Migration plan

The implementation is staged so the current product keeps working.

| Stage | What ships | Compatibility |
|---|---|---|
| 0 | This design, ADR-019…025, PRD/TEST updates | none |
| 1 | Migration creates `targets`, `probe_workers`, `probe_samples`, rollups, states, rules/incidents, maintenance/dependencies, leases; seeds worker 1 and default rules — **implemented in 0002** | no behavior change; old tables still authoritative |
| 2 | Backfill: map `hosts → targets` via `legacy_host_id`; copy `ping_results → probe_samples`, `ping_hourly → probe_rollups_1h` and `status_events → target_health_events` — **implemented as `--backfill-v2`** | mappings and copied telemetry are verified before cutover |
| 3 | Target runner writes samples, rollups and states; compatibility mode retains the legacy runner for legacy telemetry; `PINGMONITOR_V2_RUNTIME=1` disables it — **runtime implemented** | keep shadow comparison and backfill parity gates |
| 4 | Host APIs/UI and public state use linked targets; `/api/hosts` keeps stable host IDs; target API/UI serve standalone targets — **implemented** | physical `hosts` remains; legacy telemetry archive is separate |
| 5 | Compare target and legacy state/telemetry in shadow mode and complete the 24-hour 500-target soak — **release validation pending** | do not retire legacy telemetry until gates pass |
| 6 | Alert evaluator active; UI alerts page; maintenance/dependencies enabled | incidents begin at activation |
| 7 | Retention jobs for new tables; archive eligible legacy telemetry tables after the documented window — **retirement tooling implemented** | preserve the physical `hosts` identity table; backup first |

Rollback:

- Stages 1–2 are additive; dropping the new tables returns to the current system. The backfill writes
  p95/p99 for 1-minute rollups but cannot derive jitter/loss-streak for legacy rows; 1-hour p95/p99 and
  jitter stay null because `ping_hourly` has no raw samples. Those fields become exact for new data
  written by the ingestion task.
- Stage 3 is reversible only by pointing the writer back to legacy; samples written meanwhile are
  backfilled into legacy or accepted as a gap. This is documented in the release checklist.
- Stage 7 is irreversible; it is gated on a verified backup and a 30-day parallel run.

## 11. Security and trust boundaries

- Targets, rules, maintenance and dependencies are administrator-only; the public view remains
  read-only and shows only description/host/state/latency/loss (ADR-018).
- TCP/UDP probes are restricted to the configured port and bounded payload; no arbitrary packet
  contents, no shell, no file access. ICMP payload/DF/DSCP are bounded and validated.
- A remote worker authenticates with a per-worker token or mTLS (ADR-024) and can only claim leases for
  targets assigned to it; it cannot read alert rules or users.
- `error_detail` is truncated to 128 characters and stripped of control characters before storage. It
  never contains credentials or a command line.
- The raw sample endpoint and incident endpoint require a session.
- Alert incidents may contain hostnames and internal topology; they are not part of `/api/view`.

## 12. Observability and operations

- `/api/health/engine` (session-protected) exposes: scheduler lag p95, due queue depth, in-flight
  probes, ingest queue depth, dropped sample counter, last successful flush, rollup lag, evaluator
  duration and last error.
- Logs keep one line per state transition and one per opened/resolved incident; sample rows are not
  logged individually.
- The maintenance job reports each dropped partition and each failed rollup rebuild.
- A future SLO: 99.9% of expected samples ingested within 10 s during a 24-hour run; evaluator
  completes within 5 s at 500 targets.

## 13. Test strategy

Unit/property tests:

- Status mapping and `rtt_us` conversion; `status=0` requires RTT.
- 1-minute rollup: sent/ok/loss, min/avg/p95/p99/max, jitter, consecutive loss; empty and all-timeout
  buckets.
- Late sample recomputes the bucket; duplicate sample is ignored; sample older than the current
  partition is rejected.
- 1-hour rollup is exact from raw and sealed; sealing is idempotent.
- Alert windows: 4 timeouts do not fire, the 5th does; one reply does not clear; 5 replies over 30 s do;
  loss 95% over 30 s with 10 samples fires; < 10 samples does not.
- Hysteresis: trigger window must elapse; clear window must elapse; re-fire creates a new incident.
- Maintenance/dependency suppression and cycle rejection.
- Flap count over a sliding hour and reset.
- Retention refuses to drop a raw day before its rollups exist.
- Lease contention: two schedulers cannot probe the same target; an expired lease can be taken.

Integration/load:

- 500 targets at 5 s for 24 h; queue depth, DB growth, p95 ingestion latency, no duplicate samples.
- Database stop/start for 5 minutes; buffered samples, drop counter, recovery.
- Worker crash mid-batch; idempotent retry.
- Alert storm: a core dependency down suppresses downstream incidents; no duplicate firing rows.
- Migration replay on a copy of a 1.1.x database: row counts, checksums, backfilled 7-day/1-year data.

Acceptance:

- A one-off packet loss produces no Down incident.
- A 30-second outage produces exactly one Down incident and resolves once after the clear window.
- 5% intermittent loss over 2 minutes produces one Warning, not a page per packet.
- A route that flaps 6 times in an hour produces one Flapping incident.
- Charts over 7 days use rollups and return in < 300 ms.
- Raw samples are immutable except retention.

## 14. Open questions

1. Do remote workers need to be a supported deployment in v2, or only the schema hook? The lease/token
   design assumes yes; the UI for enrolling a worker is not designed.
2. Is the exact-percentile recompute acceptable at 1 s intervals, or should the 1-minute rollup use a
   t-digest/reservoir? Decision deferred to the load test.
3. Should the latency baseline be per target, per site, or a fixed ceiling by default? The design uses
   the 7-day median with a fixed fallback.
4. **Resolved (ADR-025):** UDP probes are strict reply-expected in v2. A per-target send-only mode is
   deferred; it can be added without a schema change.
5. Incident acknowledgement and notification channels are out of scope but affect the incident schema;
   `acknowledged_at`/`acknowledged_by` can be added later without rewriting.
6. Retention durations are defaults; are they policy or per-deployment configuration?

## 15. Decision summary

- Immutable raw samples plus 1-minute and 1-hour rollups, with exact percentile recomputation.
- Canonical target configuration with explicit `targets.legacy_host_id` mapping; retain physical `hosts`
  for stable compatibility IDs.
- UDP is strict reply-expected until a per-target send-only mode is designed (ADR-025).
- Per-target intervals, protocol/port and bounded probe options.
- Lease-based scheduling for one or more workers; one local worker first.
- Durable trigger/clear hysteresis, minimum samples, maintenance and dependency suppression.
- Incident lifecycle with one open incident per rule/target/worker.
- Tiered retention with partition drops and a verified backup before irreversible stages.
