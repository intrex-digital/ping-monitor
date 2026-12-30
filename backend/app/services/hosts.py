"""Console-compatible host management backed by canonical version 2 targets."""

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from sqlalchemy import delete, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.models import AlertIncident, Host, Target, TargetState
from app.network.addresses import parse_ipv4
from app.repositories import HostRepository
from app.schemas.hosts import HostCreate, HostUpdate

logger = logging.getLogger(__name__)

INVALID_ADDRESS = "Enter a valid IPv4 address or hostname"
_LABEL = r"[a-zA-Z0-9]([a-zA-Z0-9-]{0,61}[a-zA-Z0-9])?"
_HOSTNAME = re.compile(rf"^{_LABEL}(\.{_LABEL})*\.?$")
_LOOKS_LIKE_IPV4 = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
MAX_HOSTNAME_LENGTH = 253


class HostError(Exception):
    """A reason a host change cannot be made."""


class HostNotFoundError(HostError):
    """No host with that id."""


class DuplicateAddressError(HostError):
    """Another monitored device already uses that address."""


class InvalidHostError(HostError):
    """A field does not pass validation."""


class MonitorReloader(Protocol):
    async def reload(self) -> int: ...


@dataclass(frozen=True, slots=True)
class HostView:
    """A stable `/api/hosts` record whose configuration comes from its Target."""

    id: int
    name: str
    address: str
    group_name: str | None
    notes: str | None
    enabled: bool
    created_at: datetime
    updated_at: datetime
    target_id: int | None
    subnet: str | None
    tags_json: dict[str, object]
    protocol: str
    port: int | None
    interval_ms: int
    timeout_ms: int
    payload_bytes: int
    df_flag: bool
    dscp: int
    dns_check_enabled: bool
    auto_trace_profile: str
    alert_overrides_json: dict[str, object]
    state: TargetState | None
    loss_10m: float | None = None


def validate_address(value: str) -> str:
    """Return the canonical address or raise `InvalidHostError`."""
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
    """Keep legacy host IDs stable while all monitoring configuration lives on Target rows."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        monitor: MonitorReloader | None = None,
        target_monitor: MonitorReloader | None = None,
        dual_write_legacy: bool = True,
        now: datetime | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._monitor = monitor
        self._target_monitor = target_monitor
        self._dual_write_legacy = dual_write_legacy
        self._now = now

    async def list_hosts(self) -> Sequence[HostView]:
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(Host, Target, TargetState)
                    .outerjoin(Target, Target.legacy_host_id == Host.id)
                    .outerjoin(
                        TargetState,
                        (TargetState.target_id == Target.id) & (TargetState.worker_id == 1),
                    )
                    .order_by(Target.name.nulls_last(), Host.name, Host.id)
                )
            ).all()
            return [_view(host, target, state) for host, target, state in rows]

    async def get(self, host_id: int) -> HostView:
        async with session_scope(self._session_factory) as session:
            row = (
                await session.execute(
                    select(Host, Target, TargetState)
                    .outerjoin(Target, Target.legacy_host_id == Host.id)
                    .outerjoin(
                        TargetState,
                        (TargetState.target_id == Target.id) & (TargetState.worker_id == 1),
                    )
                    .where(Host.id == host_id)
                )
            ).one_or_none()
            if row is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")
            return _view(*row)

    async def create(self, payload: HostCreate) -> HostView:
        address = validate_address(payload.address)
        name = payload.name.strip()
        if not name:
            raise InvalidHostError("Enter a name for the host")

        async with session_scope(self._session_factory) as session:
            hosts = HostRepository(session)
            await self._refuse_duplicate(session, address)
            host = await hosts.add(
                name=name,
                address=address,
                group_name=_clean(payload.group_name),
                notes=_clean(payload.notes),
                enabled=payload.enabled,
            )
            target = await self._matching_target(session, payload, address)
            if target is None:
                target = Target(
                    name=name,
                    host_or_ip=address,
                    site=_clean(payload.group_name),
                    notes=_clean(payload.notes),
                    protocol=payload.protocol,
                    port=payload.port,
                    interval_ms=payload.interval_ms,
                    timeout_ms=payload.timeout_ms,
                    payload_bytes=payload.payload_bytes,
                    df_flag=payload.df_flag,
                    dscp=payload.dscp,
                    dns_check_enabled=payload.dns_check_enabled,
                    auto_trace_profile=payload.auto_trace_profile,
                    alert_overrides_json=payload.alert_overrides_json,
                    enabled=payload.enabled,
                    show_in_target_list=False,
                    legacy_host_id=host.id,
                )
                session.add(target)
            else:
                _apply_host_metadata(target, name, address, payload)
                target.legacy_host_id = host.id
                _apply_probe_options(target, payload)
            try:
                await session.flush()
            except IntegrityError as error:
                raise DuplicateAddressError(
                    "a target already uses this protocol and address"
                ) from error
            await session.refresh(host)
            await session.refresh(target)
            result = _view(host, target, None)

        await self._notify()
        logger.info("host added: %s (%s)", name, address)
        return result

    async def update(self, host_id: int, payload: HostUpdate) -> HostView:
        async with session_scope(self._session_factory) as session:
            hosts = HostRepository(session)
            host = await hosts.get(host_id)
            if host is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")
            target = await session.scalar(
                select(Target).where(Target.legacy_host_id == host_id).with_for_update()
            )
            if target is None:
                raise HostError(f"host {host_id} has no linked target; run the target backfill")

            address = target.host_or_ip
            if payload.address is not None:
                address = validate_address(payload.address)
                if address != target.host_or_ip:
                    await self._refuse_duplicate(session, address, excluding_host_id=host_id)

            name = target.name
            if payload.name is not None:
                name = payload.name.strip()
                if not name:
                    raise InvalidHostError("Enter a name for the host")

            changes = payload.model_dump(exclude_unset=True)
            protocol = changes.get("protocol", target.protocol)
            port = changes.get("port", target.port)
            _validate_protocol_port(protocol, port)

            target.name = name
            target.host_or_ip = address
            if "group_name" in changes:
                target.site = _clean(changes["group_name"])
            if "notes" in changes:
                target.notes = _clean(changes["notes"])
            if "enabled" in changes and changes["enabled"] is not None:
                target.enabled = changes["enabled"]
            for key in (
                "protocol",
                "port",
                "interval_ms",
                "timeout_ms",
                "payload_bytes",
                "df_flag",
                "dscp",
                "dns_check_enabled",
                "subnet",
                "tags_json",
                "auto_trace_profile",
                "alert_overrides_json",
            ):
                if key in changes:
                    value = changes[key]
                    if key in {"tags_json", "alert_overrides_json"} and value is None:
                        value = {}
                    setattr(target, key, value)
            target.updated_at = self._now or datetime.now(UTC)

            if self._dual_write_legacy:
                host.name = target.name
                host.address = target.host_or_ip
                host.group_name = target.site
                host.notes = target.notes
                host.enabled = target.enabled

            try:
                await session.flush()
            except IntegrityError as error:
                raise DuplicateAddressError(
                    "a target already uses this protocol and address"
                ) from error
            await session.refresh(target)
            await session.refresh(host)
            result = _view(host, target, None)

        await self._notify()
        logger.info("host updated: %s", host_id)
        return result

    async def delete(self, host_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            hosts = HostRepository(session)
            host = await hosts.get(host_id)
            if host is None:
                raise HostNotFoundError(f"there is no host with id {host_id}")
            target = await session.scalar(
                select(Target).where(Target.legacy_host_id == host_id).with_for_update()
            )
            if target is not None:
                await session.execute(
                    delete(AlertIncident).where(AlertIncident.target_id == target.id)
                )
                await session.execute(
                    update(AlertIncident)
                    .where(AlertIncident.suppressed_by == target.id)
                    .values(suppressed_by=None)
                )
                await session.delete(target)
                await session.flush()
            await hosts.delete(host_id)

        await self._notify()
        logger.info("host removed: %s", host_id)

    async def reload_monitor(self) -> int:
        return await self._notify()

    async def _notify(self) -> int:
        counts: list[int] = []
        for monitor in (self._monitor, self._target_monitor):
            if monitor is not None:
                counts.append(await monitor.reload())
        if counts:
            logger.info("monitoring runners reloaded")
        return counts[-1] if counts else 0

    @staticmethod
    async def _matching_target(
        session: AsyncSession, payload: HostCreate, address: str
    ) -> Target | None:
        return await session.scalar(
            select(Target)
            .where(
                Target.host_or_ip == address,
                Target.protocol == payload.protocol,
                Target.port == payload.port,
                Target.legacy_host_id.is_(None),
            )
            .with_for_update()
        )

    @staticmethod
    async def _refuse_duplicate(
        session: AsyncSession,
        address: str,
        *,
        excluding_host_id: int | None = None,
    ) -> None:
        statement = select(Target).where(
            Target.host_or_ip == address,
            Target.legacy_host_id.is_not(None),
        )
        if excluding_host_id is not None:
            statement = statement.where(
                or_(
                    Target.legacy_host_id != excluding_host_id,
                    Target.legacy_host_id.is_(None),
                )
            )
        existing_target = await session.scalar(statement.limit(1))
        if existing_target is not None:
            raise DuplicateAddressError(f"{address} is already monitored as {existing_target.name}")

        existing_hosts = (
            await session.execute(select(Host).where(Host.address == address))
        ).scalars()
        for existing_host in existing_hosts:
            if existing_host.id == excluding_host_id:
                continue
            linked_target = await session.scalar(
                select(Target).where(Target.legacy_host_id == existing_host.id)
            )
            if linked_target is None or linked_target.host_or_ip == address:
                raise DuplicateAddressError(
                    f"{address} is already monitored as {existing_host.name}"
                )


def _view(host: Host, target: Target | None, state: TargetState | None) -> HostView:
    return HostView(
        id=host.id,
        name=target.name if target is not None else host.name,
        address=target.host_or_ip if target is not None else host.address,
        group_name=target.site if target is not None else host.group_name,
        notes=target.notes if target is not None else host.notes,
        enabled=target.enabled if target is not None else host.enabled,
        created_at=host.created_at,
        updated_at=target.updated_at if target is not None else host.updated_at,
        target_id=None if target is None else target.id,
        subnet=None if target is None else target.subnet,
        tags_json={} if target is None else target.tags_json,
        protocol="icmp" if target is None else target.protocol,
        port=None if target is None else target.port,
        interval_ms=5000 if target is None else target.interval_ms,
        timeout_ms=1000 if target is None else target.timeout_ms,
        payload_bytes=56 if target is None else target.payload_bytes,
        df_flag=False if target is None else target.df_flag,
        dscp=0 if target is None else target.dscp,
        dns_check_enabled=False if target is None else target.dns_check_enabled,
        auto_trace_profile="default" if target is None else target.auto_trace_profile,
        alert_overrides_json={} if target is None else target.alert_overrides_json,
        state=state,
    )


def _apply_host_metadata(target: Target, name: str, address: str, payload: HostCreate) -> None:
    target.name = name
    target.host_or_ip = address
    target.site = _clean(payload.group_name)
    target.notes = _clean(payload.notes)
    target.enabled = payload.enabled


def _apply_probe_options(target: Target, payload: HostCreate) -> None:
    target.protocol = payload.protocol
    target.port = payload.port
    target.interval_ms = payload.interval_ms
    target.timeout_ms = payload.timeout_ms
    target.payload_bytes = payload.payload_bytes
    target.df_flag = payload.df_flag
    target.dscp = payload.dscp
    target.dns_check_enabled = payload.dns_check_enabled
    target.subnet = payload.subnet
    target.tags_json = payload.tags_json
    target.auto_trace_profile = payload.auto_trace_profile
    target.alert_overrides_json = payload.alert_overrides_json


def _validate_protocol_port(protocol: str, port: int | None) -> None:
    if protocol == "icmp" and port is not None:
        raise InvalidHostError("icmp targets must not have a port")
    if protocol in {"tcp", "udp"} and port is None:
        raise InvalidHostError("tcp and udp targets need a port")


def _clean(value: str | None) -> str | None:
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
    "HostView",
    "InvalidHostError",
    "MonitorReloader",
    "validate_address",
]
