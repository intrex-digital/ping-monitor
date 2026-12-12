"""Acquire and release probe leases through a session factory.

Each acquire/release is its own short transaction. The lease is persisted, so a worker crash leaves
a row that expires instead of a lock that never clears.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.repositories import ProbeLeaseRepository

LOCAL_WORKER_ID = 1


@dataclass(frozen=True, slots=True)
class LeaseHandle:
    """The token held for one target while a probe is in flight."""

    target_id: int
    token: uuid.UUID


class LeaseManager:
    """A small async wrapper around `ProbeLeaseRepository`.

    Each acquire/release is its own short transaction. The lease is persisted, so a worker crash
    leaves a row that expires instead of a lock that never clears.
    """

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        worker_id: int = LOCAL_WORKER_ID,
        ttl_seconds: float = 10.0,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("the lease time-to-live must be positive")
        self._session_factory = session_factory
        self._worker_id = worker_id
        self._ttl_seconds = ttl_seconds

    async def acquire(
        self, target_id: int, *, ttl_seconds: float | None = None
    ) -> LeaseHandle | None:
        ttl = self._ttl_seconds if ttl_seconds is None else ttl_seconds
        token = uuid.uuid4()
        async with session_scope(self._session_factory) as session:
            acquired = await ProbeLeaseRepository(session).acquire(
                target_id,
                worker_id=self._worker_id,
                token=token,
                ttl_seconds=ttl,
            )
        return LeaseHandle(target_id, token) if acquired else None

    async def release(self, lease: LeaseHandle) -> None:
        async with session_scope(self._session_factory) as session:
            await ProbeLeaseRepository(session).release(lease.target_id, token=lease.token)


__all__ = ["LOCAL_WORKER_ID", "LeaseHandle", "LeaseManager"]
