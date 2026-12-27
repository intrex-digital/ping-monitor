# Incident Lifecycle, Deduplication, Escalation and Notifications

**Status:** Partially implemented — dedup keys, upstream/group links, acknowledgement, escalation
timers, recovery summaries, notification outbox, encrypted alert-channel configuration, delivery
retries, quiet hours, provider adapters and delivery health are implemented. On-call rotations and
provider-side exactly-once delivery remain future work.
**Date:** 13 December 2026
**Related:** `PROBE-TELEMETRY-AND-ALERTING.md`, `PATH-DIAGNOSTICS.md`, ADR-019…038, TASK-077…080.

## 1. Problem

The current evaluator opens one incident per `(rule, target, worker)` and has no acknowledgement,
grouping, escalation or notification record. A core circuit fault can page every downstream host, two
rules on one link look unrelated, and acknowledge is not part of the lifecycle. Responders need one
canonical incident with a stable key, actionable context and deterministic escalation.

## 2. Canonical lifecycle

States:

- `firing` — condition is active; may be acknowledged.
- `acknowledged` — a specialist accepted ownership; escalation pauses.
- `resolved` — clear criteria passed; immutable history.
- `suppressed` / `linked` are attributes, not lifecycle states, so a suppressed child still resolves.

Fields on `alert_incidents`:

```text
dedup_key            text not null          # stable scope key
group_key            text                   # same-target multi-rule bucket
parent_incident_id   bigint null            # upstream/root incident
acknowledged_at      timestamptz null
acknowledged_by      text null
last_seen_at         timestamptz not null
escalation_tier      smallint not null default 0
next_escalation_at   timestamptz null
notification_state   text not null default 'pending'
recovery_summary     jsonb null
```

Unique open index: `(dedup_key) WHERE resolved_at IS NULL`. A matching evaluation updates
`last_seen_at`, `last_value`, `peak_value`, `sample_count`; it never inserts a second open incident.

Dedup key:

- Worker/path issue: `"{rule_id}:{target_id}:{worker_id}"`.
- Multi-vantage consensus: `"{rule_id}:{target_id}:all"` (when the rule evaluates consensus).
- Auto/MTU finding: `"diagnostic:{target_id}:{kind}"` for a single open finding.

## 3. Grouping and suppression

### Multi-rule grouping

Within a 120-second bucket, incidents on the same target get a `group_key` of
`target:{target_id}:{bucket_start}`. They remain separate canonical incidents (different rules) but
the API returns a parent view with the child incidents. The earliest critical incident (or earliest
incident if none critical) is the group parent; later ones link via `parent_incident_id` only when
the parent is a true upstream incident, not merely a sibling.

Grouping is a read model; it does not merge away rule-specific evidence.

### Upstream suppression

The existing dependency resolver finds the upstream target. If an upstream Down/High Loss incident is
firing, a downstream incident is marked `suppressed=true`, `suppressed_by=upstream_target_id` and
`parent_incident_id=upstream_incident_id`. It still opens so its own history is retained, but its
notification urgency is `info` and no page is emitted. When the upstream resolves, downstream incidents
are re-evaluated on the next cycle; suppression is cleared only if the downstream condition clears.

## 4. Hysteresis and flapping

- Clear requires the rule’s clear criteria (N healthy intervals or loss below threshold across the
  clear window). The existing `AlertRuleState.clear_since` remains the timer.
- A flapping link increments `flap_count_1h`; when it crosses the rule threshold, the incident gets
  severity `critical` and an escalation tier 1 immediately. The same dedup key is reused.
- Auto-resolve records `resolved_at`, final `last_value`, `peak_value`, `sample_count`,
  `recovery_summary` (final rollup snapshot) and keeps the row searchable for two years.
- An incident does not reopen after resolution; a new occurrence creates a new incident with the same
  dedup key only after the old row is resolved (partial unique index).

## 5. Escalation policies

Default policy (per target tag/site overrides are a later stage):

| Tier | Delay after open | Target |
|---|---|---|
| 0 | 0 min | Primary responder/team queue (critical immediate, warning batched) |
| 1 | 10 min critical / 15 min warning | Secondary/senior engineer |
| 2 | 25 min critical / 30 min warning | Management/broadcast lead |

- `escalation_tier` starts at 0; `next_escalation_at` is set by the policy.
- A scheduled `EscalationService` advances tier only while `acknowledged_at IS NULL` and state is
  firing; each advance creates one outbox notification with `urgency` appropriate to the tier.
- **Acknowledge pauses escalation:** `acknowledged_at/by` set, `next_escalation_at=NULL`.
  Re-escalation after an unresolved acknowledgement SLA is a later policy field; stage 1 pauses.
- Maintenance windows suppress notification and escalation; incidents still record evidence.
- On-call rotations/shift handovers are not implemented in this stage; policy resolution points are
  explicit fields so a rotation provider can be added without changing the lifecycle.

## 6. Notifications and payload

`notification_outbox` (migrations `0007` and `0008`):

```text
id, incident_id, channel, urgency, status, dedup_key, payload_json,
created_at, sent_at, error_detail, attempt_count, next_attempt_at, lease_expires_at
```

Channels/urgency:

- Critical: `page`/`sms` + `chat` + `email` high urgency, 24/7.
- Warning: `chat` (batched) + `email` low urgency; off-hours optional.
- Info/recovery: `chat` thread update only; no page.

Payload fields:

```json
{
  "incident": {"id": 42, "dedup_key": "...", "state": "firing", "acknowledged": false},
  "target": {"id": 7, "name": "edge-1", "host": "203.0.113.7", "site": "dhaka",
             "subnet": "203.0.113.0/24", "protocol": "icmp", "port": null},
  "vantage": {"worker_id": 1},
  "trigger": {"rule": "High Loss", "severity": "critical", "metric": "loss_pct",
              "operator": "gt", "threshold": 20, "value": 24, "window_seconds": 120,
              "state_since": "..."},
  "links": {"target": "/targets/7", "trace": "/api/targets/7/traces",
            "upstream_incident": null},
  "actions": ["acknowledge", "run_trace", "mute"]
}
```

The builder is independent of transport. A bounded worker pool claims rows with leases, retries
failures with exponential backoff, and records final delivery state. Channel configuration is
encrypted at rest and supports SMTP, Telegram, Teams, Slack, generic webhooks and SMS gateway
webhooks. Warning/recovery notifications can be delayed during configured quiet hours; critical
notifications bypass those hours. Delivery is at-least-once: a process crash after a provider accepts
a message but before the database records success can cause a duplicate for providers without
idempotency support.

## 7. API and UI

- `POST /api/alerts/incidents/{id}/ack` — authenticated; sets acknowledged fields, pauses escalation.
- `GET /api/alerts/incidents` — adds dedup/group/ack/escalation fields and group parent.
- `GET /api/alerts/incidents/{id}` — detail with children/upstream and notification outbox.
- `GET /api/alerts/channels` and `PUT|DELETE /api/alerts/channels/{route}` — configure encrypted routes.
- `POST /api/alerts/channels/{route}/test` — send a test message through an enabled route.
- `GET /api/alerts/delivery-health` — queue counts and last successful delivery time.
- `POST /api/alerts/incidents/{id}/mute` — future; maintenance windows are the current mute surface.
- UI: incident row shows ack state and an **Acknowledge** action; channel configuration and delivery
  health are in **Settings**.

## 8. Implementation stages

1. Docs/ADRs and task/test updates.
2. Migration `0007`: incident fields, groups, notification outbox, dedup unique index.
3. Evaluator dedup/update, parent linking, grouping keys.
4. Escalation service + acknowledgement API.
5. Notification builder/outbox and UI acknowledge.
6. SMTP/chat/SMS delivery adapters, retry worker, quiet hours and channel settings.
7. On-call rotations and re-escalation SLA (later).

## 9. Acceptance cases

- Two evaluations with the same dedup key produce one open incident and update `last_seen_at`/peak.
- A resolved incident followed by a new fault creates a new row with the same dedup key.
- Two rules on one target in 120 s share a group view but keep separate evidence.
- An upstream firing incident suppresses a child notification but keeps the child record.
- Acknowledgement pauses escalation; unacknowledged critical advances 0→1→2 at 10/25 min.
- Clear criteria resolve and record recovery metrics; flapping escalates without incident churn.
- Critical payload contains target, vantage, trigger values, links and actions.
- Notification outbox is deduplicated per incident/tier/channel; warning/recovery do not page.
- No transport adapter failure can change incident state or block evaluation.
