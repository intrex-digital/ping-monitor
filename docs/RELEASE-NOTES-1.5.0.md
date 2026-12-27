# PulseMonitor 1.5.0

Canonical incident lifecycle with deduplication, acknowledgement, escalation and a notification outbox.

## What changed

- **Deterministic deduplication:** `alert_incidents.dedup_key` plus a partial unique open index means
  matching evaluations update `last_seen_at`, `last_value`, `peak_value` and sample counts instead of
  opening duplicates.
- **Grouping and parent links:** incidents get a 120-second `group_key`; suppressed downstream
  incidents link to the upstream incident that caused the suppression.
- **Acknowledgement:** `POST /api/alerts/incidents/{id}/ack` records the specialist and clears the
  escalation timer. The Alerts page has an Acknowledge action.
- **Escalation:** durable tier/next-timer fields; `IncidentService.process_escalations()` advances
  unacknowledged critical/warning incidents and writes outbox rows. Default critical tiers are
  0/10/25 minutes; warning 0/15/30.
- **Recovery:** resolution stores a recovery summary and enqueues a low-noise recovery thread update.
- **Notification outbox:** migration `0007` adds `notification_outbox` with channel, urgency, dedup
  key and a payload containing target, vantage, trigger values, links and quick actions.
- **UI:** incident list shows ack state and an Acknowledge button; API returns lifecycle fields.

## Verification

- Incident tests: acknowledgement pauses escalation; unacknowledged escalation advances and writes
  page/chat outbox rows.
- Alert evaluator/profile/path tests pass.
- Migration `0007` upgrade and `alembic check` pass.
- Frontend typecheck/lint/tests/build pass.

## Limitations

- Notification **delivery adapters** (SMTP/SMS/chat/page) are not implemented; outbox rows are pending
  and inspectable.
- The escalation loop is a service method, not yet scheduled by the active v1.1.x runtime.
- On-call rotations/shift handovers and the group-parent UI view remain later stages.
- The full backend suite still has the pre-existing date-dependent `ping_results` partition fixture
  failure in `test_writer`; affected incident modules pass separately.
- Installer is unsigned; upgrade requires UAC.
