"""Configuration backup and server-agent API routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import get_current_user
from app.schemas.phase8 import (
    AgentHeartbeatWrite,
    AgentSampleRead,
    ConfigBackupProfileRead,
    ConfigBackupProfileWrite,
    ConfigSnapshotRead,
    ServerAgentEnrollRead,
    ServerAgentEnrollWrite,
    ServerAgentRead,
)
from app.services.phase8 import (
    Phase8ConflictError,
    Phase8Error,
    Phase8InvalidError,
    Phase8NotFoundError,
    Phase8Service,
)

router = APIRouter(
    prefix="/phase8",
    tags=["configuration-agents"],
    dependencies=[Depends(get_current_user)],
)
agent_router = APIRouter(prefix="/agents", tags=["agents"])


def get_phase8(request: Request) -> Phase8Service:
    service = getattr(request.app.state, "phase8", None)
    if service is None:
        raise RuntimeError("the application was built without the Phase 8 service")
    return cast(Phase8Service, service)


def _problem(error: Phase8Error) -> HTTPException:
    if isinstance(error, Phase8NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, Phase8ConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, Phase8InvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.get("/backups", response_model=list[ConfigBackupProfileRead])
async def backup_profiles(
    service: Phase8Service = Depends(get_phase8),
) -> list[ConfigBackupProfileRead]:
    rows = await service.backup_profiles()
    return [
        ConfigBackupProfileRead(
            id=row.id,
            target_id=row.target_id,
            name=row.name,
            protocol=row.protocol,
            vendor=row.vendor,
            port=row.port,
            host_key=row.host_key,
            interval_seconds=row.interval_seconds,
            enabled=row.enabled,
            next_run_at=row.next_run_at,
            last_run_at=row.last_run_at,
            last_error=row.last_error,
            configured=True,
        )
        for row in rows
    ]


@router.post(
    "/backups",
    response_model=ConfigBackupProfileRead,
    status_code=status.HTTP_201_CREATED,
)
async def save_backup_profile(
    payload: ConfigBackupProfileWrite,
    service: Phase8Service = Depends(get_phase8),
) -> ConfigBackupProfileRead:
    try:
        row = await service.save_backup_profile(payload)
    except Phase8Error as error:
        raise _problem(error) from error
    return ConfigBackupProfileRead(
        id=row.id,
        target_id=row.target_id,
        name=row.name,
        protocol=row.protocol,
        vendor=row.vendor,
        port=row.port,
        host_key=row.host_key,
        interval_seconds=row.interval_seconds,
        enabled=row.enabled,
        next_run_at=row.next_run_at,
        last_run_at=row.last_run_at,
        last_error=row.last_error,
    )


@router.delete("/backups/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_backup_profile(
    profile_id: int,
    service: Phase8Service = Depends(get_phase8),
) -> None:
    try:
        await service.delete_backup_profile(profile_id)
    except Phase8Error as error:
        raise _problem(error) from error


@router.post("/backups/{profile_id}/run", response_model=ConfigSnapshotRead)
async def run_backup(
    profile_id: int,
    service: Phase8Service = Depends(get_phase8),
) -> ConfigSnapshotRead:
    try:
        row = await service.run_backup(profile_id)
    except Phase8Error as error:
        raise _problem(error) from error
    return _snapshot(row)


@router.get("/snapshots", response_model=list[ConfigSnapshotRead])
async def snapshots(
    target_id: int | None = None,
    service: Phase8Service = Depends(get_phase8),
) -> list[ConfigSnapshotRead]:
    return [_snapshot(row) for row in await service.snapshots(target_id)]


@router.post("/agents/enroll", response_model=ServerAgentEnrollRead)
async def enroll_agent(
    payload: ServerAgentEnrollWrite,
    service: Phase8Service = Depends(get_phase8),
) -> ServerAgentEnrollRead:
    try:
        row, token = await service.enroll_agent(payload)
    except Phase8Error as error:
        raise _problem(error) from error
    return ServerAgentEnrollRead(
        id=row.id,
        target_id=row.target_id,
        name=row.name,
        platform=row.platform,
        agent_version=row.agent_version,
        status=row.status,
        enrollment_token=token,
    )


@router.get("/agents", response_model=list[ServerAgentRead])
async def agents(
    service: Phase8Service = Depends(get_phase8),
) -> list[ServerAgentRead]:
    rows = await service.agents()
    return [
        ServerAgentRead(
            id=row.id,
            target_id=row.target_id,
            name=row.name,
            platform=row.platform,
            agent_version=row.agent_version,
            status=row.status,
            last_heartbeat_at=row.last_heartbeat_at,
            last_error=row.last_error,
        )
        for row in rows
    ]


@router.post("/agents/{agent_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_agent(
    agent_id: int,
    service: Phase8Service = Depends(get_phase8),
) -> None:
    try:
        await service.revoke_agent(agent_id)
    except Phase8Error as error:
        raise _problem(error) from error


@router.get("/agents/{agent_id}/samples", response_model=list[AgentSampleRead])
async def agent_samples(
    agent_id: int,
    service: Phase8Service = Depends(get_phase8),
) -> list[AgentSampleRead]:
    rows = await service.agent_samples(agent_id)
    return [
        AgentSampleRead(
            id=row.id,
            agent_id=row.agent_id,
            target_id=row.target_id,
            sampled_at=row.sampled_at,
            cpu_pct=row.cpu_pct,
            memory_pct=row.memory_pct,
            disk_pct=row.disk_pct,
            os_name=row.os_name,
            process_json=row.process_json,
            service_json=row.service_json,
        )
        for row in rows
    ]


@agent_router.post("/{agent_id}/heartbeat", response_model=AgentSampleRead)
async def agent_heartbeat(
    agent_id: int,
    payload: AgentHeartbeatWrite,
    service: Phase8Service = Depends(get_phase8),
) -> AgentSampleRead:
    try:
        row = await service.heartbeat(agent_id, payload)
    except Phase8Error as error:
        raise _problem(error) from error
    return AgentSampleRead(
        id=row.id,
        agent_id=row.agent_id,
        target_id=row.target_id,
        sampled_at=row.sampled_at,
        cpu_pct=row.cpu_pct,
        memory_pct=row.memory_pct,
        disk_pct=row.disk_pct,
        os_name=row.os_name,
        process_json=row.process_json,
        service_json=row.service_json,
    )


def _snapshot(row: object) -> ConfigSnapshotRead:
    return ConfigSnapshotRead.model_validate(row)


__all__ = ["agent_router", "get_phase8", "router"]
