"""Alert rule and incident read routes."""

from __future__ import annotations

from datetime import UTC, datetime, time
from decimal import Decimal
from typing import Any, Literal, cast

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import BaseModel, Field

from app.api.deps import get_current_user
from app.models import AlertRule, User
from app.schemas.alert_config import (
    AlertRuleUpdate,
    AlertRuleWrite,
    DependencyRead,
    MaintenanceWindowRead,
    MaintenanceWindowUpdate,
    MaintenanceWindowWrite,
    RuleCopy,
    RuleTestRead,
    RuleTestRequest,
)
from app.services.alert_config import (
    AlertConfigConflictError,
    AlertConfigError,
    AlertConfigInvalidError,
    AlertConfigNotFoundError,
    AlertConfigService,
)
from app.services.alert_delivery import AlertDeliveryError, AlertDeliveryService
from app.services.alerts import AlertQueryService
from app.services.incidents import IncidentClosedError, IncidentNotFoundError, IncidentService

router = APIRouter(prefix="/alerts", tags=["alerts"], dependencies=[Depends(get_current_user)])


def get_alert_service(request: Request) -> AlertQueryService:
    service = getattr(request.app.state, "alerts", None)
    if service is None:
        raise RuntimeError("the application was built without an alert service")
    return cast(AlertQueryService, service)


def get_incident_service(request: Request) -> IncidentService:
    service = getattr(request.app.state, "incidents", None)
    if service is None:
        raise RuntimeError("the application was built without an incident service")
    return cast(IncidentService, service)


def get_alert_config_service(request: Request) -> AlertConfigService:
    service = getattr(request.app.state, "alert_config", None)
    if service is None:
        raise RuntimeError("the application was built without an alert configuration service")
    return cast(AlertConfigService, service)


def get_delivery_service(request: Request) -> AlertDeliveryService:
    service = getattr(request.app.state, "alert_delivery", None)
    if service is None:
        raise RuntimeError("the application was built without an alert delivery service")
    return cast(AlertDeliveryService, service)


def _config_problem(error: AlertConfigError) -> HTTPException:
    if isinstance(error, AlertConfigNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, AlertConfigConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, AlertConfigInvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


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


class ChannelWrite(BaseModel):
    name: str
    provider: Literal["smtp", "telegram", "teams", "slack", "webhook", "sms_webhook"]
    config: dict[str, Any]
    enabled: bool = True
    quiet_start: time | None = None
    quiet_end: time | None = None
    timezone: str = "UTC"


class ChannelRead(BaseModel):
    id: int
    name: str
    route: str
    provider: str
    enabled: bool
    configured: bool
    quiet_start: str | None
    quiet_end: str | None
    timezone: str


class ChannelTestRead(BaseModel):
    status: Literal["sent"]


class DeliveryHealthRead(BaseModel):
    counts: dict[str, int]
    latest_sent_at: datetime | None
    oldest_pending_at: datetime | None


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
    dedup_key: str
    group_key: str | None = None
    parent_incident_id: int | None = None
    acknowledged_at: datetime | None = None
    acknowledged_by: str | None = None
    last_seen_at: datetime | None = None
    escalation_tier: int
    next_escalation_at: datetime | None = None
    notification_state: str
    recovery_summary: dict[str, object] | None = None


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


@router.post("/rules", response_model=RuleRead, status_code=status.HTTP_201_CREATED)
async def create_rule(
    payload: AlertRuleWrite,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> RuleRead:
    try:
        rule = await service.create_rule(payload)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return _rule_read(rule)


@router.patch("/rules/{rule_id}", response_model=RuleRead)
async def update_rule(
    rule_id: int,
    payload: AlertRuleUpdate,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> RuleRead:
    try:
        rule = await service.update_rule(rule_id, payload)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return _rule_read(rule)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: int,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> Response:
    try:
        await service.delete_rule(rule_id)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/rules/{rule_id}/copy", response_model=RuleRead, status_code=status.HTTP_201_CREATED)
async def copy_rule(
    rule_id: int,
    payload: RuleCopy,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> RuleRead:
    try:
        rule = await service.copy_rule(rule_id, payload.name)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return _rule_read(rule)


@router.post("/rules/{rule_id}/test", response_model=RuleTestRead)
async def dry_run_rule(
    rule_id: int,
    payload: RuleTestRequest,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> RuleTestRead:
    try:
        return await service.test_rule(rule_id, payload.target_id, now=datetime.now(UTC))
    except AlertConfigError as error:
        raise _config_problem(error) from error


@router.get("/maintenance", response_model=list[MaintenanceWindowRead])
async def list_maintenance(
    service: AlertConfigService = Depends(get_alert_config_service),
) -> list[MaintenanceWindowRead]:
    return [
        MaintenanceWindowRead.model_validate(window)
        for window in await service.maintenance_windows()
    ]


@router.post(
    "/maintenance",
    response_model=MaintenanceWindowRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_maintenance(
    payload: MaintenanceWindowWrite,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> MaintenanceWindowRead:
    try:
        window = await service.create_maintenance(payload)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return MaintenanceWindowRead.model_validate(window)


@router.patch("/maintenance/{window_id}", response_model=MaintenanceWindowRead)
async def update_maintenance(
    window_id: int,
    payload: MaintenanceWindowUpdate,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> MaintenanceWindowRead:
    try:
        window = await service.update_maintenance(window_id, payload)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return MaintenanceWindowRead.model_validate(window)


@router.delete("/maintenance/{window_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_maintenance(
    window_id: int,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> Response:
    try:
        await service.delete_maintenance(window_id)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


class DependencyWrite(BaseModel):
    target_id: int = Field(gt=0)
    depends_on_target_id: int = Field(gt=0)


@router.get("/dependencies", response_model=list[DependencyRead])
async def list_dependencies(
    target_id: int = Query(gt=0),
    service: AlertConfigService = Depends(get_alert_config_service),
) -> list[DependencyRead]:
    try:
        rows = await service.dependencies(target_id)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return [
        DependencyRead(
            target_id=edge.target_id,
            depends_on_target_id=edge.depends_on_target_id,
            depends_on_name=target.name,
            depends_on_host=target.host_or_ip,
        )
        for edge, target in rows
    ]


@router.post("/dependencies", response_model=DependencyRead, status_code=status.HTTP_201_CREATED)
async def add_dependency(
    payload: DependencyWrite,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> DependencyRead:
    try:
        edge = await service.add_dependency(payload.target_id, payload.depends_on_target_id)
        rows = await service.dependencies(edge.target_id)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    target = next(
        item
        for item_edge, item in rows
        if item_edge.depends_on_target_id == edge.depends_on_target_id
    )
    return DependencyRead(
        target_id=edge.target_id,
        depends_on_target_id=edge.depends_on_target_id,
        depends_on_name=target.name,
        depends_on_host=target.host_or_ip,
    )


@router.delete(
    "/dependencies/{target_id}/{depends_on_target_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def remove_dependency(
    target_id: int,
    depends_on_target_id: int,
    service: AlertConfigService = Depends(get_alert_config_service),
) -> Response:
    try:
        await service.remove_dependency(target_id, depends_on_target_id)
    except AlertConfigError as error:
        raise _config_problem(error) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _rule_read(rule: AlertRule) -> RuleRead:
    return RuleRead(
        id=rule.id,
        name=rule.name,
        metric=rule.metric,
        operator=rule.operator,
        threshold_value=float(rule.threshold_value),
        baseline_multiplier=(
            None if rule.baseline_multiplier is None else float(rule.baseline_multiplier)
        ),
        window_seconds=rule.window_seconds,
        min_samples=rule.min_samples,
        clear_window_seconds=rule.clear_window_seconds,
        severity=rule.severity,
        enabled=rule.enabled,
        description=rule.description,
    )


@router.get("/channels", response_model=list[ChannelRead])
async def list_channels(
    service: AlertDeliveryService = Depends(get_delivery_service),
) -> list[ChannelRead]:
    return [ChannelRead.model_validate(item) for item in await service.channels()]


@router.put("/channels/{route}", response_model=ChannelRead)
async def save_channel(
    route: Literal["email", "chat", "page", "recovery"],
    payload: ChannelWrite,
    service: AlertDeliveryService = Depends(get_delivery_service),
) -> ChannelRead:
    try:
        result = await service.save_channel(
            route=route,
            name=payload.name,
            provider=payload.provider,
            config=payload.config,
            enabled=payload.enabled,
            quiet_start=payload.quiet_start,
            quiet_end=payload.quiet_end,
            timezone=payload.timezone,
        )
    except AlertDeliveryError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    return ChannelRead.model_validate(result)


@router.delete("/channels/{route}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_channel(
    route: Literal["email", "chat", "page", "recovery"],
    service: AlertDeliveryService = Depends(get_delivery_service),
) -> Response:
    await service.delete_channel(route)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/channels/{route}/test", response_model=ChannelTestRead)
async def send_channel_test(
    route: Literal["email", "chat", "page", "recovery"],
    service: AlertDeliveryService = Depends(get_delivery_service),
) -> ChannelTestRead:
    try:
        await service.test_channel(route)
    except AlertDeliveryError as error:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error)
        ) from error
    return ChannelTestRead(status="sent")


@router.get("/delivery-health", response_model=DeliveryHealthRead)
async def delivery_health(
    service: AlertDeliveryService = Depends(get_delivery_service),
) -> DeliveryHealthRead:
    return DeliveryHealthRead.model_validate(await service.health())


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
            dedup_key=row.incident.dedup_key,
            group_key=row.incident.group_key,
            parent_incident_id=row.incident.parent_incident_id,
            acknowledged_at=row.incident.acknowledged_at,
            acknowledged_by=row.incident.acknowledged_by,
            last_seen_at=row.incident.last_seen_at,
            escalation_tier=row.incident.escalation_tier,
            next_escalation_at=row.incident.next_escalation_at,
            notification_state=row.incident.notification_state,
            recovery_summary=row.incident.recovery_summary,
        )
        for row in rows
    ]


def _optional_float(value: Decimal | None) -> float | None:
    return None if value is None else float(value)


class AckRead(BaseModel):
    id: int
    acknowledged_at: datetime
    acknowledged_by: str


class NotificationRead(BaseModel):
    id: int
    channel: str
    urgency: str
    status: str
    dedup_key: str
    payload_json: dict[str, object]
    created_at: datetime
    sent_at: datetime | None = None
    error_detail: str | None = None


@router.post("/incidents/{incident_id}/ack", response_model=AckRead)
async def acknowledge_incident(
    incident_id: int,
    user: User = Depends(get_current_user),
    service: IncidentService = Depends(get_incident_service),
) -> AckRead:
    try:
        incident = await service.acknowledge(incident_id, user.username)
    except IncidentNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except IncidentClosedError as error:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    assert incident.acknowledged_at is not None
    return AckRead(
        id=incident.id,
        acknowledged_at=incident.acknowledged_at,
        acknowledged_by=incident.acknowledged_by or user.username,
    )


@router.get(
    "/incidents/{incident_id}/notifications",
    response_model=list[NotificationRead],
)
async def list_incident_notifications(
    incident_id: int,
    service: IncidentService = Depends(get_incident_service),
) -> list[NotificationRead]:
    rows = await service.outbox(incident_id)
    return [
        NotificationRead(
            id=row.id,
            channel=row.channel,
            urgency=row.urgency,
            status=row.status,
            dedup_key=row.dedup_key,
            payload_json=row.payload_json,
            created_at=row.created_at,
            sent_at=row.sent_at,
            error_detail=row.error_detail,
        )
        for row in rows
    ]


__all__ = [
    "get_alert_config_service",
    "get_alert_service",
    "get_delivery_service",
    "router",
]
