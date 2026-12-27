"""Remote probe and topology routes."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status

from app.api.deps import client_key, get_current_user
from app.schemas.phase9 import (
    RemoteProbeEnrollRead,
    RemoteProbeEnrollWrite,
    RemoteProbeHeartbeatWrite,
    RemoteProbeRead,
    RemoteProbeSamplesWrite,
    TopologyEdgeRead,
    TopologyEdgeWrite,
    TopologyNodeRead,
    TopologyNodeWrite,
    TopologyRead,
)
from app.services.phase9 import (
    Phase9ConflictError,
    Phase9Error,
    Phase9InvalidError,
    Phase9NotFoundError,
    Phase9Service,
)

router = APIRouter(
    prefix="/phase9",
    tags=["remote-topology"],
    dependencies=[Depends(get_current_user)],
)
remote_router = APIRouter(prefix="/remote-probes", tags=["remote-probes"])


def get_phase9(request: Request) -> Phase9Service:
    service = getattr(request.app.state, "phase9", None)
    if service is None:
        raise RuntimeError("the application was built without the Phase 9 service")
    return cast(Phase9Service, service)


def _problem(error: Phase9Error) -> HTTPException:
    if isinstance(error, Phase9NotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error))
    if isinstance(error, Phase9ConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error))
    if isinstance(error, Phase9InvalidError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(error))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error))


@router.post("/probes/enroll", response_model=RemoteProbeEnrollRead)
async def enroll_probe(
    payload: RemoteProbeEnrollWrite,
    service: Phase9Service = Depends(get_phase9),
) -> RemoteProbeEnrollRead:
    try:
        worker, token, target_ids = await service.enroll(payload)
    except Phase9Error as error:
        raise _problem(error) from error
    return RemoteProbeEnrollRead(
        id=worker.id,
        name=worker.name,
        status=worker.status,
        transport=worker.transport,
        stale_after_seconds=worker.stale_after_seconds,
        assigned_target_ids=target_ids,
        enrollment_token=token,
    )


@router.get("/probes", response_model=list[RemoteProbeRead])
async def list_probes(
    service: Phase9Service = Depends(get_phase9),
) -> list[RemoteProbeRead]:
    return await service.probes()


@router.get("/probes/{worker_id}/assignments", response_model=list[int])
async def assignments(
    worker_id: int,
    service: Phase9Service = Depends(get_phase9),
) -> list[int]:
    try:
        return await service.assignments(worker_id)
    except Phase9Error as error:
        raise _problem(error) from error


@router.post("/probes/{worker_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_probe(
    worker_id: int,
    service: Phase9Service = Depends(get_phase9),
) -> None:
    try:
        await service.revoke(worker_id)
    except Phase9Error as error:
        raise _problem(error) from error


@router.get("/topology", response_model=TopologyRead)
async def topology(
    service: Phase9Service = Depends(get_phase9),
) -> TopologyRead:
    graph = await service.topology()
    return TopologyRead(
        nodes=[TopologyNodeRead.model_validate(row) for row in graph["nodes"]],
        edges=[TopologyEdgeRead.model_validate(row) for row in graph["edges"]],
    )


@router.post("/topology/nodes", response_model=TopologyNodeRead)
async def save_node(
    payload: TopologyNodeWrite,
    service: Phase9Service = Depends(get_phase9),
) -> TopologyNodeRead:
    try:
        row = await service.save_node(payload)
    except Phase9Error as error:
        raise _problem(error) from error
    state = await service.topology()
    for node in state["nodes"]:
        if node["target_id"] == row.target_id:
            return TopologyNodeRead.model_validate(node)
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="topology node not found")


@router.post("/topology/edges", response_model=TopologyEdgeRead)
async def save_edge(
    payload: TopologyEdgeWrite,
    service: Phase9Service = Depends(get_phase9),
) -> TopologyEdgeRead:
    try:
        row = await service.save_edge(payload)
    except Phase9Error as error:
        raise _problem(error) from error
    return TopologyEdgeRead(
        id=row.id,
        source_target_id=row.source_target_id,
        target_target_id=row.target_target_id,
        kind=row.kind,
    )


@router.delete("/topology/edges/{edge_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_edge(
    edge_id: int,
    service: Phase9Service = Depends(get_phase9),
) -> None:
    try:
        await service.delete_edge(edge_id)
    except Phase9Error as error:
        raise _problem(error) from error


@router.get("/topology/{target_id}/affected", response_model=list[int])
async def affected_subtree(
    target_id: int,
    service: Phase9Service = Depends(get_phase9),
) -> list[int]:
    try:
        return await service.affected_subtree(target_id)
    except Phase9Error as error:
        raise _problem(error) from error


@remote_router.post("/{worker_id}/heartbeat")
async def remote_heartbeat(
    worker_id: int,
    payload: RemoteProbeHeartbeatWrite,
    request: Request,
    service: Phase9Service = Depends(get_phase9),
) -> dict[str, str]:
    try:
        await service.heartbeat(worker_id, payload, client_key(request))
    except Phase9Error as error:
        raise _problem(error) from error
    return {"status": "ok"}


@remote_router.post("/{worker_id}/samples")
async def remote_samples(
    worker_id: int,
    payload: RemoteProbeSamplesWrite,
    request: Request,
    service: Phase9Service = Depends(get_phase9),
) -> dict[str, int]:
    try:
        inserted = await service.ingest(worker_id, payload, client_key(request))
    except Phase9Error as error:
        raise _problem(error) from error
    return {"inserted": inserted}


__all__ = ["get_phase9", "remote_router", "router"]
