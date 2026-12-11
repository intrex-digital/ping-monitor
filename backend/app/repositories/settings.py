"""The settings table."""

from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Setting


class SettingRepository:
    """Reads and writes the adjustable settings."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, key: str) -> Any | None:
        """The value stored for `key`, or None when it was never set."""
        setting = await self._session.get(Setting, key)
        return None if setting is None else setting.value

    async def all(self) -> dict[str, Any]:
        """Every setting, so a caller can merge them over its defaults."""
        result = await self._session.execute(select(Setting))
        return {setting.key: setting.value for setting in result.scalars().all()}

    async def set(self, key: str, value: Any) -> None:
        """Store a value, replacing any previous one for the same key."""
        statement = insert(Setting).values(key=key, value=value)
        statement = statement.on_conflict_do_update(
            index_elements=[Setting.key],
            set_={"value": statement.excluded.value, "updated_at": func.now()},
        )
        await self._session.execute(statement)

    async def delete(self, key: str) -> bool:
        """Remove a setting. False means it was not there."""
        result = await self._session.execute(
            delete(Setting).where(Setting.key == key).returning(Setting.key)
        )
        return len(result.scalars().all()) == 1
