"""Adding, editing, pausing and removing hosts.

The rules PRD.md sets live here: an address must be a valid IPv4 address or a hostname, duplicates
are refused, and a change takes effect in the running engine without a restart.
"""

import logging
import re
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import Host
from app.network.addresses import parse_ipv4
from app.repositories import HostRepository
from app.schemas.hosts import HostCreate, HostUpdate

logger = logging.getLogger(__name__)

#: The message the form shows, taken from DESIGN.md.
INVALID_ADDRESS = "Enter a valid IPv4 address or hostname"

_LABEL = r"[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
_HOSTNAME = re.compile(rf"^{_LABEL}(\.{_LABEL})*\.?$")
#: Something that is four dotted numbers is meant to be an IPv4 address, so a typo like 10.0.0.256
#: is refused rather than silently accepted as a hostname with numeric labels.
_LOOKS_LIKE_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
MAX_HOSTNAME_LENGTH = 253


class HostError(Exception):
    """A reason a host change cannot be made."""


class HostNotFoundError(HostError):
    """No host with that id."""


class DuplicateAddressError(HostError):
    """Another host already uses that address."""


class InvalidHostError(HostError):
    """A field does not pass validation."""


class MonitorReloader(Protocol):
    """What the host service needs from the running monitor."""

    async def reload(self) -> int:
        """Re-read the host list. Returns how many hosts are monitored."""
        ...


def validate_address(value: str) -> str:
    """Return the address to store, or raise `InvalidHostError`.

    An IPv4 address is normalised, so 010.0.0.1 or trailing spaces cannot create a second host for
    the same address. A hostname is lowercased for the same reason.
    """
    candidate = value.strip()

    if not candidate:
        raise InvalidHostError(INVALID_ADDRESS)

    try:
        return str(parse_ipv4(candidate))
    except ValueError:
        pass

    if _LOOKS_LIKE_IPV4.match(candidate):
        raise InvalidHostError(INVALID_ADDRESS)

    if len(candidate) > MAX_HOSTNAME_LENGTH or not _HOSTNAME.match(candidate):
        raise InvalidHostError(INVALID_ADDRESS)

    return candidate.lower()


class HostService:
    """The rules for managing hosts."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        monitor: MonitorReloader | None = None,
        now: datetime | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._monitor = monitor
        self._now = now

    async def list_hosts(self) -> Sequence[Host]:
        """Every host, ordered by name.

        There is no paging and no server-side filtering: the PRD caps the list at 500 hosts, and the
        screen filters and sorts in the browser, which keeps it instant as the user types.
        """
        async with session_scope(self._session_factory) as session:
            return await HostRepository(session).list_all()

    async def get(self, host_id: int) -> Host:
        """One host, or `HostNotFoundError`."""
        async with session_scope(self._session_factory) as session:
            host = await HostRepository(session).get(host_id)
            if host is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")
            return host

    async def create(self, payload: HostCreate) -> Host:
        """Add a host and tell the engine about it."""
        address = validate_address(payload.address)
        name = payload.name.strip()
        if not name:
            raise InvalidHostError("Enter a name for the host")

        async with session_scope(self._session_factory) as session:
            hosts = HostRepository(session)
            await self._refuse_duplicate(hosts, address)

            host = await hosts.add(
                name=name,
                address=address,
                group_name=_clean(payload.group_name),
                notes=_clean(payload.notes),
                enabled=payload.enabled,
            )
            # Load the columns the database filled in, so the caller gets a complete host.
            await session.refresh(host)

        await self._notify()
        logger.info("host added: %s (%s)", name, address)
        return host

    async def update(self, host_id: int, payload: HostUpdate) -> Host:
        """Change a host, or pause it, and tell the engine."""
        async with session_scope(self._session_factory) as session:
            hosts = HostRepository(session)
            host = await hosts.get(host_id)
            if host is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")

            if payload.address is not None:
                address = validate_address(payload.address)
                if address != host.address:
                    await self._refuse_duplicate(hosts, address)
                host.address = address

            if payload.name is not None:
                name = payload.name.strip()
                if not name:
                    raise InvalidHostError("Enter a name for the host")
                host.name = name

            if payload.group_name is not None:
                host.group_name = _clean(payload.group_name)
            if payload.notes is not None:
                host.notes = _clean(payload.notes)
            if payload.enabled is not None:
                host.enabled = payload.enabled

            await session.flush()
            await session.refresh(host)

        await self._notify()
        logger.info("host updated: %s", host_id)
        return host

    async def delete(self, host_id: int) -> None:
        """Remove a host, with its results and events, and tell the engine."""
        async with session_scope(self._session_factory) as session:
            hosts = HostRepository(session)
            if not await hosts.delete(host_id):
                raise HostNotFoundError(f"there is no host with id {host_id}")

        await self._notify()
        logger.info("host removed: %s", host_id)

    async def reload_monitor(self) -> int:
        """Apply a change made outside this service, such as an import."""
        return await self._notify()

    async def _notify(self) -> int:
        if self._monitor is None:
            return 0
        monitored = await self._monitor.reload()
        logger.info("the engine is now monitoring %d host(s)", monitored)
        return monitored

    @staticmethod
    async def _refuse_duplicate(hosts: HostRepository, address: str) -> None:
        existing = await hosts.get_by_address(address)
        if existing is not None:
            raise DuplicateAddressError(f"{address} is already monitored as {existing.name}")


def _clean(value: str | None) -> str | None:
    """Trim an optional field, treating blank as absent."""
    if value is None:
        return None
    trimmed = value.strip()
    return trimmed or None


__all__ = [
    "INVALID_ADDRESS",
    "DuplicateAddressError",
    "HostError",
    "HostNotFoundError",
    "HostService",
    "InvalidHostError",
    "MonitorReloader",
    "validate_address",
]
