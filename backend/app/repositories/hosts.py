"""The hosts table.

Repositories take a session and never commit: the caller owns the transaction, which keeps a
service able to group several writes into one unit of work.
"""

from collections.abc import Sequence

from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Host


class HostRepository:
    """Reads and writes the `hosts` table."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(
        self,
        *,
        name: str,
        address: str,
        group_name: str | None = None,
        notes: str | None = None,
        enabled: bool = True,
    ) -> Host:
        """Insert one host and return it with its generated id."""
        host = Host(name=name, address=address, group_name=group_name, notes=notes, enabled=enabled)
        self._session.add(host)
        await self._session.flush()
        return host

    async def get(self, host_id: int) -> Host | None:
        """One host, or None."""
        return await self._session.get(Host, host_id)

    async def get_by_address(self, address: str) -> Host | None:
        """One legacy identity row by address."""
        result = await self._session.execute(
            select(Host).where(Host.address == address).order_by(Host.id).limit(1)
        )
        return result.scalar_one_or_none()

    async def list_all(self, *, enabled_only: bool = False) -> Sequence[Host]:
        """Every host, ordered by name so the interface is stable between requests."""
        statement = select(Host).order_by(Host.name, Host.id)
        if enabled_only:
            statement = statement.where(Host.enabled.is_(True))
        result = await self._session.execute(statement)
        return result.scalars().all()

    async def set_enabled(self, host_id: int, *, enabled: bool) -> bool:
        """Pause or resume monitoring. False means the host does not exist."""
        result = await self._session.execute(
            update(Host).where(Host.id == host_id).values(enabled=enabled).returning(Host.id)
        )
        return len(result.scalars().all()) == 1

    async def update(
        self,
        host_id: int,
        *,
        name: str | None = None,
        address: str | None = None,
        group_name: str | None = None,
        notes: str | None = None,
    ) -> Host | None:
        """Change the editable fields that were given, and return the host."""
        host = await self.get(host_id)
        if host is None:
            return None

        if name is not None:
            host.name = name
        if address is not None:
            host.address = address
        if group_name is not None:
            host.group_name = group_name
        if notes is not None:
            host.notes = notes

        await self._session.flush()
        return host

    async def delete(self, host_id: int) -> bool:
        """Remove a host. Its results and events go with it, by the foreign key cascade."""
        result = await self._session.execute(
            delete(Host).where(Host.id == host_id).returning(Host.id)
        )
        return len(result.scalars().all()) == 1
