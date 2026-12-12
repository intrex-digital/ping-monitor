"""The probe lease table.

A lease is a per-target row with an owner token and an expiry. A worker may probe only after it
acquires or renews the lease; another worker skips the target until the lease expires. The
repository takes a session and never commits, matching the rest of `repositories/`.
"""

from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession


class ProbeLeaseRepository:
    """Acquire, renew and release leases."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def acquire(
        self,
        target_id: int,
        *,
        worker_id: int,
        token: uuid.UUID,
        ttl_seconds: float,
    ) -> bool:
        """Take the lease if it is free/expired, or already owned by `token`.

        Returns True only when the row now carries `token`; an unexpired lease owned by someone else
        returns False and the caller should skip this round.
        """
        if ttl_seconds <= 0:
            raise ValueError("the lease time-to-live must be positive")

        result = await self._session.scalar(
            text(
                """
                INSERT INTO probe_leases
                    (target_id, worker_id, lease_until, owner_token, updated_at)
                VALUES (
                    :target_id, :worker_id,
                    now() + (CAST(:ttl AS double precision) * interval '1 second'),
                    :token, now()
                )
                ON CONFLICT (target_id) DO UPDATE SET
                    worker_id = EXCLUDED.worker_id,
                    lease_until = EXCLUDED.lease_until,
                    owner_token = EXCLUDED.owner_token,
                    updated_at = now()
                WHERE probe_leases.lease_until < now()
                   OR probe_leases.owner_token = EXCLUDED.owner_token
                RETURNING owner_token
                """
            ),
            {
                "target_id": target_id,
                "worker_id": worker_id,
                "ttl": float(ttl_seconds),
                "token": token,
            },
        )
        return bool(result == token)

    async def renew(self, target_id: int, *, token: uuid.UUID, ttl_seconds: float) -> bool:
        """Extend a lease this token still owns."""
        if ttl_seconds <= 0:
            raise ValueError("the lease time-to-live must be positive")
        result = await self._session.execute(
            text(
                """
                UPDATE probe_leases
                SET lease_until = now()
                        + (CAST(:ttl AS double precision) * interval '1 second'),
                    updated_at = now()
                WHERE target_id = :target_id AND owner_token = :token
                """
            ),
            {"target_id": target_id, "token": token, "ttl": float(ttl_seconds)},
        )
        rowcount = getattr(result, "rowcount", 0)
        return isinstance(rowcount, int) and rowcount > 0

    async def release(self, target_id: int, *, token: uuid.UUID) -> bool:
        """Delete the lease when this worker still owns it."""
        result = await self._session.execute(
            text("DELETE FROM probe_leases WHERE target_id = :target_id AND owner_token = :token"),
            {"target_id": target_id, "token": token},
        )
        rowcount = getattr(result, "rowcount", 0)
        return isinstance(rowcount, int) and rowcount > 0

    async def expires_at(self, target_id: int) -> datetime | None:
        """When the current lease expires, for diagnostics and tests."""
        value = await self._session.scalar(
            text("SELECT lease_until FROM probe_leases WHERE target_id = :id"),
            {"id": target_id},
        )
        return value if isinstance(value, datetime) else None


__all__ = ["ProbeLeaseRepository"]
