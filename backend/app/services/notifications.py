"""Build notification outbox rows from incident context.

The outbox is transport-neutral: delivery adapters can be added later without coupling alert
evaluation to SMTP/chat/SMS failures.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AlertIncident, AlertRule, NotificationOutbox, Target


def incident_payload(
    incident: AlertIncident,
    rule: AlertRule,
    target: Target,
    *,
    value: float | None,
    threshold: float,
) -> dict[str, Any]:
    rule_name = rule.name
    if rule.metric == "service_check_failure":
        name_parts = rule.name.split(":", maxsplit=2)
        if len(name_parts) == 3 and name_parts[2]:
            rule_name = name_parts[2]
    message = (
        f"{target.host_or_ip}: {rule.description or rule.name}"
        if rule.metric == "service_check_failure"
        else (
            f"{target.host_or_ip}: {rule.metric} is {value!s}; "
            f"threshold {rule.operator} {threshold:g}."
        )
    )
    return {
        "title": f"[{rule.severity}] {incident.state}: {target.name} - {rule_name}",
        "message": message,
        "incident": {
            "id": incident.id,
            "dedup_key": incident.dedup_key,
            "state": incident.state,
            "acknowledged": incident.acknowledged_at is not None,
            "opened_at": incident.opened_at.isoformat(),
        },
        "target": {
            "id": target.id,
            "name": target.name,
            "host": target.host_or_ip,
            "site": target.site,
            "subnet": target.subnet,
            "protocol": target.protocol,
            "port": target.port,
        },
        "vantage": {"worker_id": incident.worker_id},
        "trigger": {
            "rule": rule.name,
            "severity": rule.severity,
            "metric": rule.metric,
            "operator": rule.operator,
            "threshold": threshold,
            "value": value,
            "window_seconds": rule.window_seconds,
            "state_since": incident.opened_at.isoformat(),
        },
        "links": {
            "target": f"/targets/{target.id}",
            "trace": f"/api/targets/{target.id}/traces",
            "upstream_incident": (
                f"/api/alerts/incidents/{incident.parent_incident_id}"
                if incident.parent_incident_id is not None
                else None
            ),
        },
        "actions": ["acknowledge", "run_trace", "mute"],
    }


def enqueue_initial_notifications(
    session: AsyncSession,
    incident: AlertIncident,
    rule: AlertRule,
    target: Target,
    *,
    value: float | None,
    threshold: float,
) -> None:
    """Create one row per channel, deduplicated by incident/tier/channel."""
    payload = incident_payload(incident, rule, target, value=value, threshold=threshold)
    if incident.suppressed:
        rows = [("chat", "info")]
    elif rule.severity == "critical":
        rows = [("page", "critical"), ("chat", "critical"), ("email", "warning")]
    else:
        rows = [("chat", "warning"), ("email", "warning")]
    for channel, urgency in rows:
        session.add(
            NotificationOutbox(
                incident_id=incident.id,
                channel=channel,
                urgency=urgency,
                status="pending",
                dedup_key=f"incident:{incident.id}:tier:{incident.escalation_tier}:{channel}",
                payload_json=payload,
            )
        )


def enqueue_recovery_notification(
    session: AsyncSession,
    incident: AlertIncident,
    rule: AlertRule,
    target: Target,
) -> None:
    payload = incident_payload(incident, rule, target, value=None, threshold=0)
    session.add(
        NotificationOutbox(
            incident_id=incident.id,
            channel="recovery",
            urgency="recovery",
            status="pending",
            dedup_key=f"incident:{incident.id}:recovery",
            payload_json=payload,
        )
    )


__all__ = [
    "enqueue_initial_notifications",
    "enqueue_recovery_notification",
    "incident_payload",
]
