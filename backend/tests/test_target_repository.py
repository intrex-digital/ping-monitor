"""Integration tests for the target repository used by the v2 scheduler loader."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Target
from app.repositories import TargetRepository

pytestmark = pytest.mark.integration


async def test_lists_targets_and_can_filter_disabled(session: AsyncSession) -> None:
    session.add_all(
        [
            Target(name="beta", host_or_ip="10.0.0.2", enabled=True),
            Target(name="alpha", host_or_ip="10.0.0.1", enabled=True),
            Target(name="paused", host_or_ip="10.0.0.3", enabled=False),
        ]
    )
    await session.flush()

    repository = TargetRepository(session)
    assert [target.name for target in await repository.list_all()] == [
        "alpha",
        "beta",
        "paused",
    ]
    assert [target.name for target in await repository.list_all(enabled_only=True)] == [
        "alpha",
        "beta",
    ]
