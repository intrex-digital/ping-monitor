"""Integration tests for probe lease acquisition and expiry."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Target
from app.repositories import ProbeLeaseRepository

pytestmark = pytest.mark.integration


async def _target(session: AsyncSession) -> Target:
    target = Target(name="lease-target", host_or_ip="10.50.0.1")
    session.add(target)
    await session.flush()
    return target


async def test_a_lease_is_exclusive_and_released(session: AsyncSession) -> None:
    target = await _target(session)
    leases = ProbeLeaseRepository(session)
    first = uuid.uuid4()
    second = uuid.uuid4()

    assert await leases.acquire(target.id, worker_id=1, token=first, ttl_seconds=30)
    assert not await leases.acquire(target.id, worker_id=1, token=second, ttl_seconds=30)
    assert not await leases.release(target.id, token=second)
    assert await leases.release(target.id, token=first)
    assert await leases.acquire(target.id, worker_id=1, token=second, ttl_seconds=30)


async def test_an_expired_lease_can_be_taken_over(session: AsyncSession) -> None:
    target = await _target(session)
    leases = ProbeLeaseRepository(session)
    first = uuid.uuid4()
    second = uuid.uuid4()
    assert await leases.acquire(target.id, worker_id=1, token=first, ttl_seconds=30)

    # Move the lease into the past rather than sleeping.
    from sqlalchemy import text

    await session.execute(
        text("UPDATE probe_leases SET lease_until = :past WHERE target_id = :target_id"),
        {
            "past": datetime.now(UTC) - timedelta(seconds=1),
            "target_id": target.id,
        },
    )

    assert await leases.acquire(target.id, worker_id=1, token=second, ttl_seconds=30)
    assert await leases.expires_at(target.id) is not None
