"""Remote probe enrollment, bounded result ingestion and topology graph."""

from __future__ import annotations

import hashlib
import ipaddress
import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.database import session_scope
from app.models import (
    ProbeWorker,
    RemoteProbeAssignment,
    Target,
    TargetDependency,
    TargetState,
    TopologyEdge,
    TopologyNode,
)
from app.monitor.ingest import IngestedSample, IngestionService
from app.schemas.phase9 import (
    RemoteProbeEnrollWrite,
    RemoteProbeHeartbeatWrite,
    RemoteProbeRead,
    RemoteProbeSamplesWrite,
    TopologyEdgeWrite,
    TopologyNodeWrite,
)

MAX_REMOTE_PROBE_TARGETS = 500
MAX_REMOTE_SAMPLES = 1000


class Phase9Error(Exception):
    pass


class Phase9NotFoundError(Phase9Error):
    pass


class Phase9ConflictError(Phase9Error):
    pass


class Phase9InvalidError(Phase9Error):
    pass


class Phase9Service:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory
        self._ingestion = IngestionService()

    async def enroll(
        self, payload: RemoteProbeEnrollWrite
    ) -> tuple[ProbeWorker, str, list[int]]:
        if len(payload.target_ids) > MAX_REMOTE_PROBE_TARGETS:
            raise Phase9InvalidError(
                f"a remote probe cannot receive more than {MAX_REMOTE_PROBE_TARGETS} targets"
            )
        if payload.source_ip:
            try:
                ipaddress.ip_address(payload.source_ip)
            except ValueError as error:
                raise Phase9InvalidError("source IP policy must be a valid IP address") from error
        now = datetime.now(UTC)
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode("ascii")).hexdigest()
        async with session_scope(self._session_factory) as session:
            existing = await session.scalar(
                select(ProbeWorker.id).where(
                    ProbeWorker.name == payload.name,
                )
            )
            if existing is not None:
                raise Phase9ConflictError("a probe worker with that name already exists")
            target_ids = list(dict.fromkeys(payload.target_ids))
            if target_ids:
                found = set(
                    (
                        await session.execute(
                            select(Target.id).where(Target.id.in_(target_ids))
                        )
                    ).scalars()
                )
                missing = set(target_ids) - found
                if missing:
                    raise Phase9NotFoundError(
                        f"targets do not exist: {', '.join(map(str, sorted(missing)))}"
                    )
            worker = ProbeWorker(
                name=payload.name,
                region_or_site=payload.region_or_site,
                source_ip=payload.source_ip,
                remote_token_hash=token_hash,
                transport="remote",
                stale_after_seconds=payload.stale_after_seconds,
                status="active",
                last_heartbeat_at=None,
                created_at=now,
            )
            session.add(worker)
            await session.flush()
            session.add_all(
                RemoteProbeAssignment(worker_id=worker.id, target_id=target_id)
                for target_id in target_ids
            )
            await session.flush()
            audit(
                "remote_probe.enrolled",
                probe_id=worker.id,
                name=worker.name,
                assigned_targets=len(target_ids),
            )
            return worker, token, target_ids

    async def probes(self, now: datetime | None = None) -> list[RemoteProbeRead]:
        moment = (now or datetime.now(UTC)).astimezone(UTC)
        async with session_scope(self._session_factory) as session:
            workers = list(
                (
                    await session.execute(
                        select(ProbeWorker)
                        .where(ProbeWorker.transport == "remote")
                        .order_by(ProbeWorker.name, ProbeWorker.id)
                    )
                ).scalars()
            )
            output: list[RemoteProbeRead] = []
            for worker in workers:
                target_ids = list(
                    (
                        await session.execute(
                            select(RemoteProbeAssignment.target_id)
                            .where(RemoteProbeAssignment.worker_id == worker.id)
                            .order_by(RemoteProbeAssignment.target_id)
                        )
                    ).scalars()
                )
                stale = worker.last_heartbeat_at is None or (
                    moment - worker.last_heartbeat_at
                ) > timedelta(seconds=worker.stale_after_seconds)
                output.append(
                    RemoteProbeRead(
                        id=worker.id,
                        name=worker.name,
                        region_or_site=worker.region_or_site,
                        source_ip=worker.source_ip,
                        status=worker.status,
                        transport=worker.transport,
                        stale_after_seconds=worker.stale_after_seconds,
                        last_heartbeat_at=worker.last_heartbeat_at,
                        assigned_target_ids=target_ids,
                        stale=stale,
                    )
                )
            return output

    async def revoke(self, worker_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            worker = await session.get(ProbeWorker, worker_id)
            if worker is None or worker.transport != "remote":
                raise Phase9NotFoundError("remote probe does not exist")
            worker.status = "draining"
            worker.remote_token_hash = None
            worker.last_heartbeat_at = None
            audit("remote_probe.revoked", probe_id=worker.id)

    async def heartbeat(
        self,
        worker_id: int,
        payload: RemoteProbeHeartbeatWrite,
        request_source_ip: str,
    ) -> ProbeWorker:
        async with session_scope(self._session_factory) as session:
            worker = await session.get(ProbeWorker, worker_id)
            if worker is None or worker.transport != "remote":
                raise Phase9NotFoundError("remote probe does not exist")
            if worker.status not in {"active", "draining"}:
                raise Phase9InvalidError("remote probe is not enabled")
            if worker.status == "draining" or worker.remote_token_hash is None:
                raise Phase9InvalidError("remote probe is revoked")
            if not _valid_token(worker.remote_token_hash, payload.token):
                raise Phase9InvalidError("invalid remote probe token")
            policy_ip = payload.source_ip or request_source_ip
            if worker.source_ip is not None and str(worker.source_ip) != policy_ip:
                raise Phase9InvalidError("remote probe source IP is not allowed")
            worker.last_heartbeat_at = datetime.now(UTC)
            worker.status = "active"
            return worker

    async def assignments(
        self, worker_id: int
    ) -> list[int]:
        async with session_scope(self._session_factory) as session:
            worker = await session.get(ProbeWorker, worker_id)
            if worker is None or worker.transport != "remote":
                raise Phase9NotFoundError("remote probe does not exist")
            return list(
                (
                    await session.execute(
                        select(RemoteProbeAssignment.target_id)
                        .where(RemoteProbeAssignment.worker_id == worker_id)
                        .order_by(RemoteProbeAssignment.target_id)
                    )
                ).scalars()
            )

    async def ingest(
        self,
        worker_id: int,
        payload: RemoteProbeSamplesWrite,
        request_source_ip: str,
    ) -> int:
        if len(payload.samples) > MAX_REMOTE_SAMPLES:
            raise Phase9InvalidError(
                f"a remote probe cannot submit more than {MAX_REMOTE_SAMPLES} samples"
            )
        async with session_scope(self._session_factory) as session:
            worker = await session.get(ProbeWorker, worker_id)
            if worker is None or worker.transport != "remote":
                raise Phase9NotFoundError("remote probe does not exist")
            if worker.status != "active" or worker.remote_token_hash is None:
                raise Phase9InvalidError("remote probe is revoked or disabled")
            if not _valid_token(worker.remote_token_hash, payload.token):
                raise Phase9InvalidError("invalid remote probe token")
            if worker.source_ip is not None and str(worker.source_ip) != request_source_ip:
                raise Phase9InvalidError("remote probe source IP is not allowed")
            assigned = set(
                (
                    await session.execute(
                        select(RemoteProbeAssignment.target_id).where(
                            RemoteProbeAssignment.worker_id == worker_id
                        )
                    )
                ).scalars()
            )
            samples: list[IngestedSample] = []
            now = datetime.now(UTC)
            worker.last_heartbeat_at = now
            for row in payload.samples:
                if row.target_id not in assigned:
                    raise Phase9InvalidError(
                        f"target {row.target_id} is not assigned to this remote probe"
                    )
                ts = row.ts.astimezone(UTC)
                if abs((now - ts).total_seconds()) > 300:
                    raise Phase9InvalidError(
                        "remote probe sample timestamp is more than five minutes from server time"
                    )
                status = {
                    "up": 0,
                    "down": 1,
                    "degraded": 2,
                    "unknown": 2,
                }[row.status]
                samples.append(
                    IngestedSample(
                        target_id=row.target_id,
                        worker_id=worker_id,
                        ts=ts,
                        status=status,
                        rtt_us=row.rtt_us,
                        dns_lookup_us=None,
                        ttl=None,
                        icmp_type=None,
                        icmp_code=None,
                        error_detail=None if row.status in {"up", "degraded"} else row.status,
                    )
                )
            ingested = await self._ingestion.ingest(session, samples, now=now)
            await session.flush()
            return ingested.inserted

    async def topology(self) -> dict[str, object]:
        async with session_scope(self._session_factory) as session:
            targets = list(
                (await session.execute(select(Target).order_by(Target.name, Target.id))).scalars()
            )
            if len(targets) > 500:
                targets = targets[:500]
            nodes = list(
                (
                    await session.execute(
                        select(TopologyNode)
                        .where(
                            TopologyNode.target_id.in_([target.id for target in targets])
                        )
                        .order_by(TopologyNode.id)
                    )
                ).scalars()
            )
            states = {
                state.target_id: state
                for state in (
                    await session.execute(
                        select(TargetState).where(
                            TargetState.target_id.in_([target.id for target in targets])
                        )
                    )
                ).scalars()
            }
            nodes_by_target = {node.target_id: node for node in nodes}
            layout_nodes: list[dict[str, object]] = []
            for index, target in enumerate(targets):
                node = nodes_by_target.get(target.id)
                layout_x = node.layout_x if node is not None else float((index % 20) * 160)
                layout_y = node.layout_y if node is not None else float((index // 20) * 120)
                state = states.get(target.id)
                layout_nodes.append(
                    {
                        "id": node.id if node is not None else target.id,
                        "target_id": target.id,
                        "label": node.label if node is not None else target.name,
                        "layout_x": layout_x,
                        "layout_y": layout_y,
                        "health_state": (
                            "unknown"
                            if state is None
                            else state.health_state
                        ),
                        "last_seen_at": (
                            None if state is None else state.last_sample_at
                        ),
                    }
                )
            edges = list(
                (
                    await session.execute(
                        select(TopologyEdge)
                        .where(
                            TopologyEdge.source_target_id.in_(
                                [target.id for target in targets]
                            ),
                            TopologyEdge.target_target_id.in_(
                                [target.id for target in targets]
                            ),
                        )
                        .limit(1000)
                    )
                ).scalars()
            )
            return {
                "nodes": layout_nodes,
                "edges": [
                    {
                        "id": edge.id,
                        "source_target_id": edge.source_target_id,
                        "target_target_id": edge.target_target_id,
                        "kind": edge.kind,
                    }
                    for edge in edges
                ],
            }

    async def save_node(self, payload: TopologyNodeWrite) -> TopologyNode:
        async with session_scope(self._session_factory) as session:
            target = await session.get(Target, payload.target_id)
            if target is None:
                raise Phase9NotFoundError("target does not exist")
            row = await session.scalar(
                select(TopologyNode).where(TopologyNode.target_id == payload.target_id)
            )
            if row is None:
                row = TopologyNode(
                    target_id=payload.target_id,
                    label=payload.label,
                    layout_x=payload.layout_x,
                    layout_y=payload.layout_y,
                    updated_at=datetime.now(UTC),
                )
                session.add(row)
            else:
                row.label = payload.label
                row.layout_x = payload.layout_x
                row.layout_y = payload.layout_y
                row.updated_at = datetime.now(UTC)
            await session.flush()
            await session.refresh(row)
            audit(
                "topology.node_updated",
                target_id=payload.target_id,
                label=payload.label,
            )
            return row

    async def save_edge(self, payload: TopologyEdgeWrite) -> TopologyEdge:
        if payload.source_target_id == payload.target_target_id:
            raise Phase9InvalidError("a topology edge cannot connect a target to itself")
        async with session_scope(self._session_factory) as session:
            if await session.get(Target, payload.source_target_id) is None:
                raise Phase9NotFoundError("source target does not exist")
            if await session.get(Target, payload.target_target_id) is None:
                raise Phase9NotFoundError("target target does not exist")
            if await self._would_cycle(
                session,
                payload.source_target_id,
                payload.target_target_id,
            ):
                raise Phase9ConflictError("this topology edge would create a dependency cycle")
            row = TopologyEdge(
                source_target_id=payload.source_target_id,
                target_target_id=payload.target_target_id,
                kind=payload.kind,
                updated_at=datetime.now(UTC),
            )
            session.add(row)
            try:
                await session.flush()
            except IntegrityError as error:
                raise Phase9ConflictError("that topology edge already exists") from error
            await session.refresh(row)
            audit(
                "topology.edge_added",
                source_target_id=row.source_target_id,
                target_target_id=row.target_target_id,
                kind=row.kind,
            )
            return row

    async def delete_edge(self, edge_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            row = await session.get(TopologyEdge, edge_id)
            if row is None:
                raise Phase9NotFoundError("topology edge does not exist")
            await session.delete(row)
            audit("topology.edge_deleted", edge_id=edge_id)

    async def affected_subtree(self, target_id: int) -> list[int]:
        async with session_scope(self._session_factory) as session:
            if await session.get(Target, target_id) is None:
                raise Phase9NotFoundError("target does not exist")
            edges = list(
                (
                    await session.execute(
                        select(
                            TopologyEdge.source_target_id,
                            TopologyEdge.target_target_id,
                        )
                    )
                ).all()
            )
            adjacency: dict[int, list[int]] = {}
            for source, target in edges:
                adjacency.setdefault(source, []).append(target)
            visited: set[int] = set()
            pending = [target_id]
            while pending:
                current = pending.pop()
                if current in visited:
                    continue
                visited.add(current)
                pending.extend(adjacency.get(current, []))
            return sorted(visited)

    @staticmethod
    async def _would_cycle(
        session: AsyncSession,
        source_target_id: int,
        target_target_id: int,
    ) -> bool:
        dependency_edges = list(
            (
                await session.execute(
                    select(
                        TargetDependency.target_id,
                        TargetDependency.depends_on_target_id,
                    )
                )
            ).all()
        )
        topology_edges = list(
            (
                await session.execute(
                    select(
                        TopologyEdge.source_target_id,
                        TopologyEdge.target_target_id,
                    )
                )
            ).all()
        )
        adjacency: dict[int, list[int]] = {}
        for source, target in [*dependency_edges, *topology_edges]:
            adjacency.setdefault(source, []).append(target)
        adjacency.setdefault(source_target_id, []).append(target_target_id)
        pending = [target_target_id]
        visited: set[int] = set()
        while pending:
            current = pending.pop()
            if current == source_target_id:
                return True
            if current in visited:
                continue
            visited.add(current)
            pending.extend(adjacency.get(current, []))
        return False


def _valid_token(token_hash: str, supplied: str) -> bool:
    supplied_hash = hashlib.sha256(supplied.encode("ascii")).hexdigest()
    return secrets.compare_digest(token_hash, supplied_hash)


__all__ = [
    "Phase9ConflictError",
    "Phase9Error",
    "Phase9InvalidError",
    "Phase9NotFoundError",
    "Phase9Service",
]
