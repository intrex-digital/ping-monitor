"""Reads and writes the targets table."""

from collections.abc import Sequence

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Target


class TargetRepository:
    """The target list the version 2 scheduler reads."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_all(self, *, enabled_only: bool = False) -> Sequence[Target]:
        """Every target, ordered by name then id for a stable initial order."""
        statement = select(Target).order_by(Target.name, Target.id)
        if enabled_only:
            statement = statement.where(Target.enabled.is_(True))
        return (await self._session.execute(statement)).scalars().all()

    async def get(self, target_id: int) -> Target | None:
        return await self._session.get(Target, target_id)


__all__ = ["TargetRepository"]
