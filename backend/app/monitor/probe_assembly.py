"""Load the v2 target list for the scheduler."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.monitor.probe_scheduler import ProbeTarget
from app.repositories import TargetRepository


async def load_probe_targets(
    session_factory: async_sessionmaker[AsyncSession],
) -> list[ProbeTarget]:
    """Every enabled target, mapped to the scheduler's small dataclass."""
    async with session_scope(session_factory) as session:
        targets = await TargetRepository(session).list_all(enabled_only=True)

    return [
        ProbeTarget(
            id=target.id,
            name=target.name,
            address=target.host_or_ip,
            interval_ms=target.interval_ms,
            timeout_ms=target.timeout_ms,
            protocol=target.protocol,
            port=target.port,
            payload_bytes=target.payload_bytes,
            enabled=target.enabled,
        )
        for target in targets
    ]


__all__ = ["load_probe_targets"]
