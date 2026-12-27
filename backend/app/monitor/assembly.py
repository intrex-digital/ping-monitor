"""Assembling the engine for a running application.

This is the seam between the database and the monitor engine: it loads the hosts to ping and the
outages that were still open, so a restart continues an outage instead of starting a second one.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import Target
from app.monitor.engine import EngineConfig, MonitorEngine
from app.monitor.events import (
    EventRecorder,
    load_open_hosts,
    repository_event_persister,
)
from app.monitor.live import LiveHub
from app.monitor.targets import HostTarget
from app.monitor.writer import BatchWriter, repository_persister
from app.network.base import Pinger
from app.network.dns import DnsCache
from app.network.icmp import IcmpPinger
from app.repositories import HostRepository


async def load_targets(
    session_factory: async_sessionmaker[AsyncSession],
) -> list[HostTarget]:
    """The hosts to monitor, as the engine wants them."""
    async with session_scope(session_factory) as session:
        hosts = await HostRepository(session).list_all()
        non_icmp_host_ids = set(
            (
                await session.execute(
                    select(Target.legacy_host_id).where(
                        Target.legacy_host_id.is_not(None),
                        Target.protocol != "icmp",
                    )
                )
            ).scalars()
        )

    return [
        HostTarget(id=host.id, name=host.name, address=host.address, enabled=host.enabled)
        for host in hosts
        if host.id not in non_icmp_host_ids
    ]


async def build_engine(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    pinger: Pinger | None = None,
    resolver: DnsCache | None = None,
    hub: LiveHub | None = None,
    config: EngineConfig | None = None,
) -> MonitorEngine:
    """Build an engine that writes to `session_factory`, resuming any outage left open.

    The recorder is given the hosts that already have an outage in progress, which is what makes a
    restart safe: a host that is still down is closed by its next reply rather than opening a second
    event.
    """
    open_hosts = await load_open_hosts(session_factory)

    engine = MonitorEngine(
        pinger=pinger if pinger is not None else IcmpPinger(),
        writer=BatchWriter(repository_persister(session_factory)),
        recorder=EventRecorder(
            repository_event_persister(session_factory),
            open_hosts=open_hosts,
        ),
        resolver=resolver if resolver is not None else DnsCache(),
        hub=hub,
        config=config,
    )

    engine.set_targets(await load_targets(session_factory))
    return engine


__all__ = ["build_engine", "load_targets"]
