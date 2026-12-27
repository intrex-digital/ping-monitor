"""SNMP, trap, syslog and pattern-rule routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user
from app.schemas.observability import (
    PatternRuleRead,
    PatternRuleWrite,
    SnmpProfileRead,
    SnmpProfileWrite,
    SnmpSampleRead,
    SyslogEventRead,
    TrapRead,
)
from app.services.observability import (
    ObservabilityConflictError,
    ObservabilityError,
    ObservabilityInvalidError,
    ObservabilityNotFoundError,
    ObservabilityService,
)

router = APIRouter(
    prefix="/observability",
    tags=["observability"],
    dependencies=[Depends(get_current_user)],
)


def get_observability(request: Request) -> ObservabilityService:
    service = getattr(request.app.state, "observability", None)
    if service is None:
        raise RuntimeError("the application was built without an observability service")
    return cast(ObservabilityService, service)


def _problem(error: ObservabilityError) -> HTTPException:
    if isinstance(error, ObservabilityNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, ObservabilityConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, ObservabilityInvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/snmp/profiles", response_model=list[SnmpProfileRead])
async def profiles(
    service: ObservabilityService = Depends(get_observability),
) -> list[SnmpProfileRead]:
    rows = await service.profiles()
    return [
        SnmpProfileRead(
            id=row.id,
            target_id=row.target_id,
            version=row.version,
            port=row.port,
            interval_seconds=row.interval_seconds,
            enabled=row.enabled,
            next_poll_at=row.next_poll_at,
            last_poll_at=row.last_poll_at,
            last_error=row.last_error,
            configured=True,
        )
        for row in rows
    ]


@router.post("/snmp/profiles", response_model=SnmpProfileRead)
async def save_profile(
    payload: SnmpProfileWrite,
    service: ObservabilityService = Depends(get_observability),
) -> SnmpProfileRead:
    try:
        row = await service.save_profile(payload)
    except ObservabilityError as error:
        raise _problem(error) from error
    return SnmpProfileRead(
        id=row.id,
        target_id=row.target_id,
        version=row.version,
        port=row.port,
        interval_seconds=row.interval_seconds,
        enabled=row.enabled,
        next_poll_at=row.next_poll_at,
        last_poll_at=row.last_poll_at,
        last_error=row.last_error,
        configured=True,
    )


@router.delete("/snmp/profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_profile(
    profile_id: int,
    service: ObservabilityService = Depends(get_observability),
) -> None:
    try:
        await service.delete_profile(profile_id)
    except ObservabilityError as error:
        raise _problem(error) from error


@router.get("/snmp/samples/{target_id}", response_model=list[SnmpSampleRead])
async def samples(
    target_id: int,
    service: ObservabilityService = Depends(get_observability),
) -> list[SnmpSampleRead]:
    rows = await service.samples(target_id)
    return [
        SnmpSampleRead(
            id=row.id,
            target_id=row.target_id,
            sampled_at=row.sampled_at,
            uptime_ticks=row.uptime_ticks,
            cpu_pct=row.cpu_pct,
            memory_pct=row.memory_pct,
            temperature_c=row.temperature_c,
            ups_status=row.ups_status,
            battery_pct=row.battery_pct,
            interfaces_json=row.interfaces_json,
            unknown_oids_json=row.unknown_oids_json,
        )
        for row in rows
    ]


@router.get("/traps", response_model=list[TrapRead])
async def traps(
    service: ObservabilityService = Depends(get_observability),
) -> list[TrapRead]:
    rows = await service.traps()
    return [
        TrapRead(
            id=row.id,
            target_id=row.target_id,
            source_ip=row.source_ip,
            normalized_oid=row.normalized_oid,
            values_json=row.values_json,
            recognized=row.recognized,
            received_at=row.received_at,
        )
        for row in rows
    ]


@router.get("/syslog", response_model=list[SyslogEventRead])
async def syslog_events(
    target_id: int | None = None,
    severity: int | None = None,
    source_ip: str | None = None,
    service: ObservabilityService = Depends(get_observability),
) -> list[SyslogEventRead]:
    rows = await service.syslog_events(
        target_id=target_id,
        severity=severity,
        source_ip=source_ip,
    )
    return [
        SyslogEventRead(
            id=row.id,
            target_id=row.target_id,
            source_ip=row.source_ip,
            hostname=row.hostname,
            facility=row.facility,
            severity=row.severity,
            program=row.program,
            message=row.message,
            raw_hash=row.raw_hash,
            received_at=row.received_at,
        )
        for row in rows
    ]


@router.get("/patterns", response_model=list[PatternRuleRead])
async def pattern_rules(
    service: ObservabilityService = Depends(get_observability),
) -> list[PatternRuleRead]:
    rows = await service.pattern_rules()
    return [
        PatternRuleRead(
            id=row.id,
            name=row.name,
            source_kind=row.source_kind,
            pattern=row.pattern,
            severity=row.severity,
            target_id=row.target_id,
            enabled=row.enabled,
        )
        for row in rows
    ]


@router.post("/patterns", response_model=PatternRuleRead)
async def create_pattern_rule(
    payload: PatternRuleWrite,
    service: ObservabilityService = Depends(get_observability),
) -> PatternRuleRead:
    try:
        row = await service.create_pattern_rule(payload)
    except ObservabilityError as error:
        raise _problem(error) from error
    return PatternRuleRead(
        id=row.id,
        name=row.name,
        source_kind=row.source_kind,
        pattern=row.pattern,
        severity=row.severity,
        target_id=row.target_id,
        enabled=row.enabled,
    )


@router.delete("/patterns/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_pattern_rule(
    rule_id: int,
    service: ObservabilityService = Depends(get_observability),
) -> None:
    try:
        await service.delete_pattern_rule(rule_id)
    except ObservabilityError as error:
        raise _problem(error) from error


__all__ = ["get_observability", "router"]
