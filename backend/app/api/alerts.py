"""Alert rule and incident read routes."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal, cast

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel

from app.api.deps import get_current_user
from app.services.alerts import AlertQueryService

router = APIRouter(prefix="/alerts", tags=["alerts"], dependencies=[Depends(get_current_user)])


def get_alert_service(request: Request) -> AlertQueryService:
    service = getattr(request.app.state, "alerts", None)
    if service is None:
        raise RuntimeError("the application was built without an alert service")
    return cast(AlertQueryService, service)


class RuleRead(BaseModel):
    id: int
    name: str
    metric: str
    operator: str
    threshold_value: float
    baseline_multiplier: float | None = None
    window_seconds: int
    min_samples: int
    clear_window_seconds: int
    severity: str
    enabled: bool
    description: str | None = None


class IncidentRead(BaseModel):
    id: int
    rule_id: int
    rule_name: str
    target_id: int
    target_name: str
    target_host: str
    worker_id: int
    severity: str
    state: Literal["firing", "resolved"]
    opened_at: datetime
    resolved_at: datetime | None = None
    peak_value: float | None = None
    last_value: float | None = None
    sample_count: int
    suppressed: bool
    suppressed_by: int | None = None


@router.get("/rules", response_model=list[RuleRead])
async def list_rules(
    service: AlertQueryService = Depends(get_alert_service),
) -> list[RuleRead]:
    rules = await service.rules()
    return [
        RuleRead(
            id=rule.id,
            name=rule.name,
            metric=rule.metric,
            operator=rule.operator,
            threshold_value=float(rule.threshold_value),
            baseline_multiplier=None
            if rule.baseline_multiplier is None
            else float(rule.baseline_multiplier),
            window_seconds=rule.window_seconds,
            min_samples=rule.min_samples,
            clear_window_seconds=rule.clear_window_seconds,
            severity=rule.severity,
            enabled=rule.enabled,
            description=rule.description,
        )
        for rule in rules
    ]


@router.get("/incidents", response_model=list[IncidentRead])
async def list_incidents(
    state: Literal["firing", "resolved"] | None = None,
    severity: Literal["warning", "critical"] | None = None,
    target_id: int | None = None,
    site: str | None = None,
    limit: int = Query(default=200, ge=1, le=1000),
    service: AlertQueryService = Depends(get_alert_service),
) -> list[IncidentRead]:
    rows = await service.incidents(
        state=state,
        severity=severity,
        target_id=target_id,
        site=site,
        limit=limit,
    )
    return [
        IncidentRead(
            id=row.incident.id,
            rule_id=row.rule.id,
            rule_name=row.rule.name,
            target_id=row.target.id,
            target_name=row.target.name,
            target_host=row.target.host_or_ip,
            worker_id=row.incident.worker_id,
            severity=row.rule.severity,
            state=row.incident.state,
            opened_at=row.incident.opened_at,
            resolved_at=row.incident.resolved_at,
            peak_value=_optional_float(row.incident.peak_value),
            last_value=_optional_float(row.incident.last_value),
            sample_count=row.incident.sample_count,
            suppressed=row.incident.suppressed,
            suppressed_by=row.incident.suppressed_by,
        )
        for row in rows
    ]


def _optional_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


__all__ = ["get_alert_service", "router"]
