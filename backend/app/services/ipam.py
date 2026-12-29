"""Prefix hierarchy, address inventory, and IANA special-purpose registry operations."""

from __future__ import annotations

import asyncio
import csv
import io
import ipaddress
import urllib.error
import urllib.request
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.database import session_scope
from app.models import (
    IanaSpecialPrefix,
    IpamAuditEvent,
    IpamPrefix,
    IpReservation,
    Setting,
    Site,
    Target,
)
from app.network.lookup.validation import validate_mac
from app.schemas.ipam import (
    IanaSpecialPrefixRead,
    IanaSyncRead,
    IpamAddressPageRead,
    IpamAddressRead,
    IpamAuditEventRead,
    IpamMonitoringAlertRead,
    IpamMonitoringRead,
    IpamMonitoringSettings,
    IpamPrefixRead,
    IpamPrefixWrite,
    IpamReservationWrite,
    IpamSubnetWrite,
    IpamUtilizationRead,
)

IANA_REGISTRIES: tuple[tuple[int, str], ...] = (
    (
        4,
        "https://www.iana.org/assignments/iana-ipv4-special-registry/iana-ipv4-special-registry-1.csv",
    ),
    (
        6,
        "https://www.iana.org/assignments/iana-ipv6-special-registry/iana-ipv6-special-registry-1.csv",
    ),
)
IANA_TIMEOUT_SECONDS = 15
IANA_MAX_BYTES = 2_000_000
MAX_PREFIX_PAGE_SIZE = 500
MAX_ADDRESS_PAGE_SIZE = 500
MAX_IPAM_AUDIT_PAGE_SIZE = 200
IPAM_MONITORING_SETTINGS_KEY = "ipam_monitoring"
DEFAULT_IPAM_MONITORING_SETTINGS = IpamMonitoringSettings()


class IpamError(Exception):
    """Base error for IPAM operations."""


class IpamNotFoundError(IpamError):
    pass


class IpamConflictError(IpamError):
    pass


class IpamInvalidError(IpamError):
    pass


class IpamService:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def prefixes(
        self,
        *,
        query: str | None = None,
        family: int | None = None,
        vrf: str | None = None,
        limit: int = 200,
    ) -> list[IpamPrefixRead]:
        if not 1 <= limit <= MAX_PREFIX_PAGE_SIZE:
            raise IpamInvalidError(f"Limit must be between 1 and {MAX_PREFIX_PAGE_SIZE}")
        async with session_scope(self._session_factory) as session:
            statement = select(IpamPrefix).order_by(IpamPrefix.vrf, IpamPrefix.cidr).limit(limit)
            if vrf:
                statement = statement.where(IpamPrefix.vrf == vrf.strip())
            if query:
                match = f"%{query.strip()}%"
                statement = statement.where(
                    or_(
                        IpamPrefix.cidr.ilike(match),
                        IpamPrefix.name.ilike(match),
                        IpamPrefix.vrf.ilike(match),
                    )
                )
            rows = list((await session.execute(statement)).scalars())
            if family is not None:
                rows = [row for row in rows if ipaddress.ip_network(row.cidr).version == family]
            return [_prefix_read(row) for row in rows]

    async def create_prefix(
        self, payload: IpamPrefixWrite, *, actor: str = "system"
    ) -> IpamPrefixRead:
        network = _network(payload.cidr)
        async with session_scope(self._session_factory) as session:
            await _lock_vrf(session, payload.vrf)
            parent = await self._validate_hierarchy(
                session,
                network,
                payload.parent_id,
                payload.vrf,
            )
            if payload.site_id is not None and await session.get(Site, payload.site_id) is None:
                raise IpamNotFoundError("site does not exist")
            now = datetime.now(UTC)
            row = IpamPrefix(
                cidr=str(network),
                name=payload.name,
                status=payload.status,
                source=payload.source,
                source_reference=payload.source_reference,
                allocation_date=payload.allocation_date,
                expiry_date=payload.expiry_date,
                customer_name=payload.customer_name,
                parent_id=parent.id if parent is not None else None,
                site_id=payload.site_id,
                vrf=payload.vrf,
                vlan=payload.vlan,
                description=payload.description,
                tags=payload.tags,
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await _flush(session, "A prefix with this CIDR and VRF already exists")
            await session.refresh(row)
            if row.vrf == "default":
                await session.execute(
                    update(IpReservation)
                    .where(
                        IpReservation.subnet == row.cidr,
                        IpReservation.prefix_id.is_(None),
                        IpReservation.vrf == row.vrf,
                    )
                    .values(prefix_id=row.id)
                )
            _record_audit_event(
                session,
                action="prefix.created",
                object_type="prefix",
                object_id=row.id,
                prefix_id=row.id,
                cidr=row.cidr,
                actor=actor,
                after=_prefix_snapshot(row),
            )
            audit("ipam.prefix_created", actor=actor, prefix_id=row.id, cidr=row.cidr, vrf=row.vrf)
            return _prefix_read(row)

    async def update_prefix(
        self,
        prefix_id: int,
        payload: IpamPrefixWrite,
        *,
        actor: str = "system",
    ) -> IpamPrefixRead:
        network = _network(payload.cidr)
        async with session_scope(self._session_factory) as session:
            await _lock_prefix(session, prefix_id)
            row = await session.get(IpamPrefix, prefix_id)
            if row is None:
                raise IpamNotFoundError("prefix does not exist")
            before = _prefix_snapshot(row)
            for vrf in sorted({row.vrf, payload.vrf}):
                await _lock_vrf(session, vrf)
            parent = await self._validate_hierarchy(
                session,
                network,
                payload.parent_id,
                payload.vrf,
                exclude_id=row.id,
            )
            children = list(
                (
                    await session.execute(select(IpamPrefix).where(IpamPrefix.parent_id == row.id))
                ).scalars()
            )
            if any(not _strictly_contains(network, _network(child.cidr)) for child in children):
                raise IpamConflictError("The updated prefix must continue to contain every child")
            if children and row.vrf != payload.vrf:
                raise IpamConflictError("Move or reparent child prefixes before changing this VRF")
            reservations = list(
                (
                    await session.execute(
                        select(IpReservation).where(
                            or_(
                                IpReservation.prefix_id == row.id,
                                (
                                    IpReservation.prefix_id.is_(None)
                                    & (IpReservation.subnet == row.cidr)
                                    & (IpReservation.vrf == row.vrf)
                                ),
                            )
                        )
                    )
                ).scalars()
            )
            if any(_ip_address(reservation.address) not in network for reservation in reservations):
                raise IpamConflictError(
                    "The updated prefix must continue to contain every recorded address"
                )
            if payload.site_id is not None and await session.get(Site, payload.site_id) is None:
                raise IpamNotFoundError("site does not exist")
            row.cidr = str(network)
            row.name = payload.name
            row.status = payload.status
            row.source = payload.source
            row.source_reference = payload.source_reference
            row.allocation_date = payload.allocation_date
            row.expiry_date = payload.expiry_date
            row.customer_name = payload.customer_name
            row.parent_id = parent.id if parent is not None else None
            row.site_id = payload.site_id
            row.vrf = payload.vrf
            row.vlan = payload.vlan
            row.description = payload.description
            row.tags = payload.tags
            row.updated_at = datetime.now(UTC)
            for reservation in reservations:
                reservation.subnet = row.cidr
                reservation.vrf = row.vrf
                reservation.prefix_id = row.id
            await _flush(session, "The updated prefix conflicts with a prefix in this VRF")
            await session.flush()
            await session.refresh(row)
            _record_audit_event(
                session,
                action="prefix.updated",
                object_type="prefix",
                object_id=row.id,
                prefix_id=row.id,
                cidr=row.cidr,
                actor=actor,
                before=before,
                after=_prefix_snapshot(row),
            )
            audit("ipam.prefix_updated", actor=actor, prefix_id=row.id, cidr=row.cidr, vrf=row.vrf)
            return _prefix_read(row)

    async def delete_prefix(self, prefix_id: int, *, actor: str = "system") -> None:
        async with session_scope(self._session_factory) as session:
            await _lock_prefix(session, prefix_id)
            row = await session.get(IpamPrefix, prefix_id)
            if row is None:
                raise IpamNotFoundError("prefix does not exist")
            await _lock_vrf(session, row.vrf)
            row = await session.scalar(
                select(IpamPrefix)
                .where(IpamPrefix.id == prefix_id)
                .execution_options(populate_existing=True)
            )
            if row is None:
                raise IpamNotFoundError("prefix does not exist")
            has_children = await session.scalar(
                select(IpamPrefix.id).where(IpamPrefix.parent_id == row.id).limit(1)
            )
            has_reservations = await session.scalar(
                select(IpReservation.id)
                .where(
                    or_(
                        IpReservation.prefix_id == row.id,
                        (
                            IpReservation.prefix_id.is_(None)
                            & (IpReservation.subnet == row.cidr)
                            & (IpReservation.vrf == row.vrf)
                        ),
                    )
                )
                .limit(1)
            )
            if has_children is not None:
                raise IpamConflictError("Delete or move child prefixes before deleting this prefix")
            if has_reservations is not None:
                raise IpamConflictError(
                    "Move or delete address records before deleting this prefix"
                )
            _record_audit_event(
                session,
                action="prefix.deleted",
                object_type="prefix",
                object_id=row.id,
                prefix_id=row.id,
                cidr=row.cidr,
                actor=actor,
                before=_prefix_snapshot(row),
            )
            await session.delete(row)
            audit(
                "ipam.prefix_deleted",
                actor=actor,
                prefix_id=prefix_id,
                cidr=row.cidr,
                vrf=row.vrf,
            )

    async def allocate_subnet(
        self,
        parent_id: int,
        payload: IpamSubnetWrite,
        *,
        actor: str = "system",
    ) -> IpamPrefixRead:
        async with session_scope(self._session_factory) as session:
            parent = await _locked_prefix(session, parent_id)
            parent_network = _network(parent.cidr)
            if payload.new_prefix <= parent_network.prefixlen:
                raise IpamInvalidError("The child prefix length must be longer than its parent")
            if payload.new_prefix > parent_network.max_prefixlen:
                raise IpamInvalidError("The requested prefix length is outside the address family")
            children = list(
                (
                    await session.execute(
                        select(IpamPrefix)
                        .where(IpamPrefix.parent_id == parent.id)
                        .order_by(IpamPrefix.cidr)
                    )
                ).scalars()
            )
            network = _first_free_subnet(parent_network, payload.new_prefix, children)
            if network is None:
                raise IpamConflictError(
                    "No free subnet of that size remains in the selected prefix"
                )
            if payload.site_id is not None and await session.get(Site, payload.site_id) is None:
                raise IpamNotFoundError("site does not exist")
            now = datetime.now(UTC)
            row = IpamPrefix(
                cidr=str(network),
                name=payload.name,
                status="active",
                source=payload.source,
                source_reference=payload.source_reference,
                allocation_date=payload.allocation_date,
                expiry_date=payload.expiry_date,
                customer_name=payload.customer_name,
                parent_id=parent.id,
                site_id=payload.site_id,
                vrf=parent.vrf,
                vlan=payload.vlan,
                description=payload.description,
                tags=[],
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            await _flush(session, "The selected subnet was allocated concurrently; try again")
            await session.refresh(row)
            _record_audit_event(
                session,
                action="subnet.allocated",
                object_type="prefix",
                object_id=row.id,
                prefix_id=row.id,
                cidr=row.cidr,
                actor=actor,
                after=_prefix_snapshot(row),
                detail={"parent_prefix_id": parent.id, "parent_cidr": parent.cidr},
            )
            audit(
                "ipam.subnet_allocated",
                actor=actor,
                prefix_id=row.id,
                parent_id=parent.id,
                cidr=row.cidr,
                vrf=row.vrf,
            )
            return _prefix_read(row)

    async def address_page(
        self,
        prefix_id: int,
        *,
        cursor: str = "0",
        page_size: int = 100,
        search: str | None = None,
    ) -> IpamAddressPageRead:
        if not 1 <= page_size <= MAX_ADDRESS_PAGE_SIZE:
            raise IpamInvalidError(f"Page size must be between 1 and {MAX_ADDRESS_PAGE_SIZE}")
        if not cursor.isdecimal() or len(cursor) > 39:
            raise IpamInvalidError("Address cursor must be a non-negative decimal offset")
        if search is not None:
            search = search.strip() or None
        offset = int(cursor)
        async with session_scope(self._session_factory) as session:
            prefix = await session.get(IpamPrefix, prefix_id)
            if prefix is None:
                raise IpamNotFoundError("prefix does not exist")
            network = _network(prefix.cidr)
            total = network.num_addresses
            if search:
                try:
                    searched_address = ipaddress.ip_address(search.strip())
                except ValueError as error:
                    raise IpamInvalidError("Search with an exact IPv4 or IPv6 address") from error
                if searched_address.version != network.version or searched_address not in network:
                    return IpamAddressPageRead(
                        prefix_id=prefix.id,
                        cidr=prefix.cidr,
                        total_count=str(total),
                        cursor=cursor,
                        next_cursor=None,
                        page_size=page_size,
                        results=[],
                    )
                offsets = [int(searched_address) - int(network.network_address)]
            else:
                if offset >= total:
                    offsets = []
                else:
                    offsets = list(range(offset, min(offset + page_size, total)))
            addresses = [str(network.network_address + index) for index in offsets]
            reservations = list(
                (
                    await session.execute(
                        select(IpReservation).where(
                            or_(
                                IpReservation.prefix_id == prefix.id,
                                (
                                    IpReservation.prefix_id.is_(None)
                                    & (IpReservation.subnet == prefix.cidr)
                                    & (IpReservation.vrf == prefix.vrf)
                                ),
                            ),
                            IpReservation.address.in_(addresses),
                        )
                    )
                ).scalars()
            )
            by_address = {row.address: row for row in reservations}
            target_rows = (
                list(
                    (
                        await session.execute(
                            select(Target.id, Target.name, Target.host_or_ip).where(
                                Target.host_or_ip.in_(addresses)
                            )
                        )
                    ).all()
                )
                if addresses
                else []
            )
            by_target = {address: (target_id, name) for target_id, name, address in target_rows}
            records: list[IpamAddressRead] = []
            for index, address_text in zip(offsets, addresses, strict=True):
                reservation = by_address.get(address_text)
                target = by_target.get(address_text)
                system_state = _system_address_state(network, index)
                if system_state is not None:
                    state = system_state
                elif reservation is not None:
                    state = reservation.kind
                elif target is not None:
                    state = "target"
                else:
                    state = "free"
                records.append(
                    IpamAddressRead(
                        address=address_text,
                        state=state,
                        reservation_id=reservation.id if reservation else None,
                        name=reservation.name if reservation else None,
                        dns_name=reservation.dns_name if reservation else None,
                        usage=reservation.usage if reservation else None,
                        device_type=reservation.device_type if reservation else None,
                        interface_name=reservation.interface_name if reservation else None,
                        mac=reservation.mac if reservation else None,
                        owner=reservation.owner if reservation else None,
                        department=reservation.department if reservation else None,
                        location=reservation.location if reservation else None,
                        vlan=reservation.vlan if reservation else None,
                        ticket_reference=reservation.ticket_reference if reservation else None,
                        customer_name=reservation.customer_name if reservation else None,
                        allocation_date=reservation.allocation_date if reservation else None,
                        expiry_date=reservation.expiry_date if reservation else None,
                        site_id=reservation.site_id if reservation else None,
                        target_id=target[0]
                        if target
                        else (reservation.target_id if reservation else None),
                        target_name=target[1] if target else None,
                        notes=reservation.notes if reservation else None,
                        custom_fields=reservation.custom_fields if reservation else {},
                    )
                )
            next_offset = offset + len(offsets)
            next_cursor = (
                str(next_offset) if search is None and next_offset < total and offsets else None
            )
            return IpamAddressPageRead(
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                total_count=str(total),
                cursor=cursor,
                next_cursor=next_cursor,
                page_size=page_size,
                results=records,
            )

    async def save_reservation(
        self,
        prefix_id: int,
        address_text: str,
        payload: IpamReservationWrite,
        *,
        actor: str = "system",
    ) -> IpamAddressRead:
        async with session_scope(self._session_factory) as session:
            prefix = await _locked_prefix(session, prefix_id)
            network = _network(prefix.cidr)
            try:
                address = ipaddress.ip_address(address_text)
            except ValueError as error:
                raise IpamInvalidError("Enter a valid IPv4 or IPv6 address") from error
            if address.version != network.version or address not in network:
                raise IpamInvalidError("The address is outside the selected prefix")
            if (
                payload.target_id is not None
                and await session.get(Target, payload.target_id) is None
            ):
                raise IpamNotFoundError("target does not exist")
            if payload.site_id is not None and await session.get(Site, payload.site_id) is None:
                raise IpamNotFoundError("site does not exist")
            normalized = str(address)
            row = await session.scalar(
                select(IpReservation).where(
                    or_(
                        IpReservation.prefix_id == prefix.id,
                        (
                            IpReservation.prefix_id.is_(None)
                            & (IpReservation.subnet == prefix.cidr)
                            & (IpReservation.vrf == prefix.vrf)
                        ),
                    ),
                    IpReservation.address == normalized,
                )
            )
            before = _reservation_snapshot(row) if row is not None else None
            mac = validate_mac(payload.mac) if payload.mac else None
            now = datetime.now(UTC)
            if row is None:
                row = IpReservation(
                    subnet=prefix.cidr,
                    address=normalized,
                    vrf=prefix.vrf,
                    name=payload.name,
                    kind=payload.kind,
                    mac=mac,
                    owner=payload.owner,
                    notes=payload.notes,
                    target_id=payload.target_id,
                    prefix_id=prefix.id,
                    site_id=payload.site_id,
                    dns_name=payload.dns_name,
                    usage=payload.usage,
                    device_type=payload.device_type,
                    interface_name=payload.interface_name,
                    department=payload.department,
                    location=payload.location,
                    vlan=payload.vlan,
                    ticket_reference=payload.ticket_reference,
                    customer_name=payload.customer_name,
                    allocation_date=payload.allocation_date,
                    expiry_date=payload.expiry_date,
                    custom_fields=payload.custom_fields,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.name = payload.name
                row.subnet = prefix.cidr
                row.kind = payload.kind
                row.mac = mac
                row.owner = payload.owner
                row.notes = payload.notes
                row.target_id = payload.target_id
                row.prefix_id = prefix.id
                row.vrf = prefix.vrf
                row.site_id = payload.site_id
                row.dns_name = payload.dns_name
                row.usage = payload.usage
                row.device_type = payload.device_type
                row.interface_name = payload.interface_name
                row.department = payload.department
                row.location = payload.location
                row.vlan = payload.vlan
                row.ticket_reference = payload.ticket_reference
                row.customer_name = payload.customer_name
                row.allocation_date = payload.allocation_date
                row.expiry_date = payload.expiry_date
                row.custom_fields = payload.custom_fields
                row.updated_at = now
            await _flush(session, "That IP address already has a record in this VRF")
            await session.flush()
            await session.refresh(row)
            _record_audit_event(
                session,
                action="address.created" if before is None else "address.updated",
                object_type="address",
                object_id=row.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                address=normalized,
                actor=actor,
                before=before,
                after=_reservation_snapshot(row),
            )
            target = (
                (
                    await session.execute(
                        select(Target.id, Target.name).where(Target.id == row.target_id)
                    )
                ).first()
                if row.target_id is not None
                else None
            )
            audit(
                "ipam.address_record_saved",
                actor=actor,
                prefix_id=prefix.id,
                address=normalized,
                kind=payload.kind,
            )
            return IpamAddressRead(
                address=normalized,
                state=payload.kind,
                reservation_id=row.id,
                name=row.name,
                dns_name=row.dns_name,
                usage=row.usage,
                device_type=row.device_type,
                interface_name=row.interface_name,
                mac=row.mac,
                owner=row.owner,
                department=row.department,
                location=row.location,
                vlan=row.vlan,
                ticket_reference=row.ticket_reference,
                customer_name=row.customer_name,
                allocation_date=row.allocation_date,
                expiry_date=row.expiry_date,
                site_id=row.site_id,
                target_id=row.target_id,
                target_name=target[1] if target else None,
                notes=row.notes,
                custom_fields=row.custom_fields,
            )

    async def delete_reservation(
        self, prefix_id: int, address_text: str, *, actor: str = "system"
    ) -> None:
        async with session_scope(self._session_factory) as session:
            prefix = await _locked_prefix(session, prefix_id)
            address = str(_ip_address(address_text))
            row = await session.scalar(
                select(IpReservation).where(
                    or_(
                        IpReservation.prefix_id == prefix.id,
                        (
                            IpReservation.prefix_id.is_(None)
                            & (IpReservation.subnet == prefix.cidr)
                            & (IpReservation.vrf == prefix.vrf)
                        ),
                    ),
                    IpReservation.address == address,
                )
            )
            if row is None:
                raise IpamNotFoundError("address record does not exist")
            _record_audit_event(
                session,
                action="address.deleted",
                object_type="address",
                object_id=row.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                address=address,
                actor=actor,
                before=_reservation_snapshot(row),
            )
            await session.delete(row)
            audit("ipam.address_record_deleted", actor=actor, prefix_id=prefix.id, address=address)

    async def export_reservations(self, prefix_id: int) -> str:
        import csv

        output = io.StringIO(newline="")
        writer = csv.writer(output)
        columns = (
            "address",
            "name",
            "kind",
            "dns_name",
            "usage",
            "device_type",
            "interface_name",
            "mac",
            "owner",
            "department",
            "location",
            "vlan",
            "ticket_reference",
            "customer_name",
            "allocation_date",
            "expiry_date",
            "site_id",
            "target_id",
            "notes",
        )
        writer.writerow(columns)
        async with session_scope(self._session_factory) as session:
            prefix = await session.get(IpamPrefix, prefix_id)
            if prefix is None:
                raise IpamNotFoundError("prefix does not exist")
            rows = list(
                (
                    await session.execute(
                        select(IpReservation)
                        .where(
                            or_(
                                IpReservation.prefix_id == prefix.id,
                                (
                                    IpReservation.prefix_id.is_(None)
                                    & (IpReservation.subnet == prefix.cidr)
                                    & (IpReservation.vrf == prefix.vrf)
                                ),
                            )
                        )
                        .order_by(IpReservation.address)
                    )
                ).scalars()
            )
            for row in rows:
                writer.writerow(
                    [row.address] + [getattr(row, column) or "" for column in columns[1:]]
                )
        return output.getvalue()

    async def audit_events(
        self, *, prefix_id: int | None = None, limit: int = 100
    ) -> list[IpamAuditEventRead]:
        if not 1 <= limit <= MAX_IPAM_AUDIT_PAGE_SIZE:
            raise IpamInvalidError(f"Limit must be between 1 and {MAX_IPAM_AUDIT_PAGE_SIZE}")
        async with session_scope(self._session_factory) as session:
            statement = select(IpamAuditEvent).order_by(IpamAuditEvent.created_at.desc())
            if prefix_id is not None:
                statement = statement.where(IpamAuditEvent.prefix_id == prefix_id)
            rows = list((await session.execute(statement.limit(limit))).scalars())
            return [IpamAuditEventRead.model_validate(row) for row in rows]

    async def monitoring_settings(self) -> IpamMonitoringSettings:
        async with session_scope(self._session_factory) as session:
            setting = await session.get(Setting, IPAM_MONITORING_SETTINGS_KEY)
            return _monitoring_settings(setting.value if setting is not None else None)

    async def update_monitoring_settings(
        self, payload: IpamMonitoringSettings, *, actor: str = "system"
    ) -> IpamMonitoringSettings:
        async with session_scope(self._session_factory) as session:
            setting = await session.get(Setting, IPAM_MONITORING_SETTINGS_KEY)
            before = (
                _monitoring_settings(setting.value).model_dump(mode="json")
                if setting is not None
                else DEFAULT_IPAM_MONITORING_SETTINGS.model_dump(mode="json")
            )
            value = payload.model_dump(mode="json")
            if setting is None:
                session.add(Setting(key=IPAM_MONITORING_SETTINGS_KEY, value=value))
            else:
                setting.value = value
            _record_audit_event(
                session,
                action="monitoring.settings_updated",
                object_type="settings",
                object_id=None,
                prefix_id=None,
                cidr=None,
                actor=actor,
                before=before,
                after=value,
            )
            audit("ipam.monitoring_settings_updated", actor=actor)
            return payload

    async def monitoring(self) -> IpamMonitoringRead:
        checked_at = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            setting = await session.get(Setting, IPAM_MONITORING_SETTINGS_KEY)
            settings = _monitoring_settings(setting.value if setting is not None else None)
            prefixes = list(
                (
                    await session.execute(
                        select(IpamPrefix).order_by(IpamPrefix.vrf, IpamPrefix.cidr)
                    )
                ).scalars()
            )
            if not prefixes:
                return IpamMonitoringRead(
                    settings=settings, checked_at=checked_at, alerts=[], utilization=[]
                )

            prefix_by_id = {prefix.id: prefix for prefix in prefixes}
            fallback_prefixes = {(prefix.vrf, prefix.cidr): prefix for prefix in prefixes}
            today = date.today()
            warning_deadline = today + timedelta(days=settings.expiry_warning_days)
            prefix_ids = list(prefix_by_id)
            cidrs = [prefix.cidr for prefix in prefixes]
            vrfs = {prefix.vrf for prefix in prefixes}
            reservation_filter = or_(
                IpReservation.prefix_id.in_(prefix_ids),
                (
                    IpReservation.prefix_id.is_(None)
                    & IpReservation.subnet.in_(cidrs)
                    & IpReservation.vrf.in_(vrfs)
                ),
            )
            reservation_counts = list(
                (
                    await session.execute(
                        select(
                            IpReservation.prefix_id,
                            IpReservation.subnet,
                            IpReservation.vrf,
                            func.count().label("record_count"),
                        )
                        .where(reservation_filter)
                        .group_by(
                            IpReservation.prefix_id,
                            IpReservation.subnet,
                            IpReservation.vrf,
                        )
                    )
                ).all()
            )
            expiring_reservations = list(
                (
                    await session.execute(
                        select(IpReservation)
                        .where(
                            reservation_filter,
                            IpReservation.expiry_date.is_not(None),
                            IpReservation.expiry_date <= warning_deadline,
                        )
                        .order_by(IpReservation.expiry_date, IpReservation.id)
                    )
                ).scalars()
            )
            children_by_parent: dict[int, list[IpamPrefix]] = {}
            for prefix in prefixes:
                if prefix.parent_id is not None:
                    children_by_parent.setdefault(prefix.parent_id, []).append(prefix)
            reservation_counts_by_prefix: dict[int, int] = {}
            for prefix_id, subnet, vrf, count in reservation_counts:
                matched_prefix = (
                    prefix_by_id.get(prefix_id)
                    if prefix_id is not None
                    else fallback_prefixes.get((vrf, subnet))
                )
                if matched_prefix is not None:
                    reservation_counts_by_prefix[matched_prefix.id] = (
                        reservation_counts_by_prefix.get(matched_prefix.id, 0) + count
                    )
            alerts: list[IpamMonitoringAlertRead] = []
            utilization: list[IpamUtilizationRead] = []

            for prefix in prefixes:
                network = _network(prefix.cidr)
                children = children_by_parent.get(prefix.id, [])
                allocated_addresses = sum(_network(child.cidr).num_addresses for child in children)
                recorded_addresses = reservation_counts_by_prefix.get(prefix.id, 0)
                usable_addresses = _usable_address_count(network)
                address_utilization = (
                    recorded_addresses / usable_addresses * 100 if usable_addresses else 0.0
                )
                subnet_utilization = allocated_addresses / network.num_addresses * 100
                utilization_item = IpamUtilizationRead(
                    prefix_id=prefix.id,
                    cidr=prefix.cidr,
                    name=prefix.name,
                    customer_name=prefix.customer_name,
                    child_prefix_count=len(children),
                    allocated_prefix_addresses=str(allocated_addresses),
                    total_addresses=str(network.num_addresses),
                    usable_addresses=str(usable_addresses),
                    recorded_addresses=recorded_addresses,
                    subnet_utilization_percent=round(subnet_utilization, 2),
                    address_utilization_percent=round(address_utilization, 2),
                )
                utilization.append(utilization_item)
                if prefix.expiry_date is not None and prefix.expiry_date <= warning_deadline:
                    days_remaining = (prefix.expiry_date - today).days
                    alerts.append(
                        _expiry_alert(
                            kind="prefix_expiry",
                            object_type="prefix",
                            object_id=prefix.id,
                            prefix_id=prefix.id,
                            cidr=prefix.cidr,
                            address=None,
                            customer_name=prefix.customer_name,
                            expiry_date=prefix.expiry_date,
                            days_remaining=days_remaining,
                            critical_days=settings.expiry_critical_days,
                        )
                    )
                if subnet_utilization >= settings.subnet_utilization_warning_percent:
                    alerts.append(
                        IpamMonitoringAlertRead(
                            kind="subnet_utilization",
                            severity="warning",
                            prefix_id=prefix.id,
                            object_type="prefix",
                            object_id=prefix.id,
                            cidr=prefix.cidr,
                            address=None,
                            customer_name=prefix.customer_name,
                            title="Prefix capacity threshold reached",
                            detail=(
                                f"{len(children)} child prefixes consume "
                                f"{subnet_utilization:.2f}% of this prefix."
                            ),
                            days_remaining=None,
                            utilization_percent=round(subnet_utilization, 2),
                        )
                    )
                if address_utilization >= settings.address_utilization_warning_percent:
                    alerts.append(
                        IpamMonitoringAlertRead(
                            kind="address_utilization",
                            severity="warning",
                            prefix_id=prefix.id,
                            object_type="prefix",
                            object_id=prefix.id,
                            cidr=prefix.cidr,
                            address=None,
                            customer_name=prefix.customer_name,
                            title="Address utilization threshold reached",
                            detail=(
                                f"{recorded_addresses} address records use "
                                f"{address_utilization:.2f}% of usable addresses."
                            ),
                            days_remaining=None,
                            utilization_percent=round(address_utilization, 2),
                        )
                    )

            for reservation in expiring_reservations:
                expiry_date = reservation.expiry_date
                if expiry_date is None:
                    continue
                matched_prefix = (
                    prefix_by_id.get(reservation.prefix_id)
                    if reservation.prefix_id is not None
                    else fallback_prefixes.get((reservation.vrf, reservation.subnet))
                )
                if matched_prefix is None:
                    continue
                days_remaining = (expiry_date - today).days
                alerts.append(
                    _expiry_alert(
                        kind="address_expiry",
                        object_type="address",
                        object_id=reservation.id,
                        prefix_id=matched_prefix.id,
                        cidr=matched_prefix.cidr,
                        address=reservation.address,
                        customer_name=reservation.customer_name,
                        expiry_date=expiry_date,
                        days_remaining=days_remaining,
                        critical_days=settings.expiry_critical_days,
                    )
                )

            alerts.sort(
                key=lambda alert: (
                    0 if alert.severity == "critical" else 1,
                    alert.days_remaining if alert.days_remaining is not None else 3650,
                    alert.cidr,
                )
            )
            return IpamMonitoringRead(
                settings=settings,
                checked_at=checked_at,
                alerts=alerts,
                utilization=utilization,
            )

    async def iana_registry(
        self, *, family: int | None = None, query: str | None = None, limit: int = 500
    ) -> list[IanaSpecialPrefixRead]:
        if not 1 <= limit <= MAX_PREFIX_PAGE_SIZE:
            raise IpamInvalidError(f"Limit must be between 1 and {MAX_PREFIX_PAGE_SIZE}")
        async with session_scope(self._session_factory) as session:
            statement = select(IanaSpecialPrefix).order_by(
                IanaSpecialPrefix.family, IanaSpecialPrefix.prefix
            )
            if family is not None:
                statement = statement.where(IanaSpecialPrefix.family == family)
            if query:
                match = f"%{query.strip()}%"
                statement = statement.where(
                    or_(
                        IanaSpecialPrefix.prefix.ilike(match),
                        IanaSpecialPrefix.name.ilike(match),
                        IanaSpecialPrefix.rfc.ilike(match),
                    )
                )
            rows = list((await session.execute(statement.limit(limit))).scalars())
            return [IanaSpecialPrefixRead.model_validate(row) for row in rows]

    async def sync_iana_registry(self) -> IanaSyncRead:
        raw_registries = await asyncio.gather(
            *(asyncio.to_thread(_fetch_iana_csv, url) for _, url in IANA_REGISTRIES)
        )
        rows: list[dict[str, Any]] = []
        for (family, url), content in zip(IANA_REGISTRIES, raw_registries, strict=True):
            rows.extend(_parse_iana_csv(content, family=family, source_url=url))
        if not rows:
            raise IpamInvalidError("IANA returned an empty special-purpose registry")
        synced_at = datetime.now(UTC)
        async with session_scope(self._session_factory) as session:
            await session.execute(delete(IanaSpecialPrefix))
            session.add_all(IanaSpecialPrefix(**row, synced_at=synced_at) for row in rows)
            await session.flush()
            audit(
                "ipam.iana_synced",
                records=len(rows),
                ipv4_records=sum(1 for row in rows if row["family"] == 4),
                ipv6_records=sum(1 for row in rows if row["family"] == 6),
            )
        return IanaSyncRead(
            records=len(rows),
            ipv4_records=sum(1 for row in rows if row["family"] == 4),
            ipv6_records=sum(1 for row in rows if row["family"] == 6),
            synced_at=synced_at,
        )

    async def _validate_hierarchy(
        self,
        session: AsyncSession,
        network: ipaddress.IPv4Network | ipaddress.IPv6Network,
        parent_id: int | None,
        vrf: str,
        *,
        exclude_id: int | None = None,
    ) -> IpamPrefix | None:
        parent = await session.get(IpamPrefix, parent_id) if parent_id is not None else None
        if parent_id is not None and parent is None:
            raise IpamNotFoundError("parent prefix does not exist")
        if parent is not None:
            parent_network = _network(parent.cidr)
            if parent.vrf != vrf:
                raise IpamInvalidError("A child prefix must use the same VRF as its parent")
            if not _strictly_contains(parent_network, network):
                raise IpamInvalidError("The child prefix must be strictly contained in its parent")

        rows = list(
            (
                await session.execute(
                    select(IpamPrefix).where(
                        IpamPrefix.vrf == vrf,
                        IpamPrefix.id != (exclude_id or -1),
                    )
                )
            ).scalars()
        )
        prefixes_by_id = {row.id: row for row in rows}
        descendants: set[int] = set()
        if exclude_id is not None:
            for existing in rows:
                ancestor_id = existing.parent_id
                while ancestor_id is not None:
                    if ancestor_id == exclude_id:
                        descendants.add(existing.id)
                        break
                    ancestor = prefixes_by_id.get(ancestor_id)
                    ancestor_id = ancestor.parent_id if ancestor is not None else None
        allowed_ancestors: set[int] = set()
        ancestor = parent
        while ancestor is not None:
            allowed_ancestors.add(ancestor.id)
            ancestor = (
                await session.get(IpamPrefix, ancestor.parent_id)
                if ancestor.parent_id is not None
                else None
            )
        for existing in rows:
            existing_network = _network(existing.cidr)
            if existing_network.version != network.version or not existing_network.overlaps(
                network
            ):
                continue
            if existing.id in descendants and _strictly_contains(network, existing_network):
                continue
            if existing.id not in allowed_ancestors:
                raise IpamConflictError(
                    f"{network} overlaps existing prefix {existing.cidr} in VRF {vrf}"
                )
        return parent


def _record_audit_event(
    session: AsyncSession,
    *,
    action: str,
    object_type: str,
    object_id: int | None,
    prefix_id: int | None,
    cidr: str | None,
    actor: str,
    address: str | None = None,
    before: dict[str, object] | None = None,
    after: dict[str, object] | None = None,
    detail: dict[str, object] | None = None,
) -> None:
    session.add(
        IpamAuditEvent(
            action=action,
            object_type=object_type,
            object_id=object_id,
            prefix_id=prefix_id,
            cidr=cidr,
            address=address,
            actor=actor[:100],
            before_json=before,
            after_json=after,
            detail_json=detail or {},
            created_at=datetime.now(UTC),
        )
    )


def _prefix_snapshot(row: IpamPrefix) -> dict[str, object]:
    return {
        "cidr": row.cidr,
        "name": row.name,
        "status": row.status,
        "source": row.source,
        "source_reference": row.source_reference,
        "allocation_date": row.allocation_date.isoformat() if row.allocation_date else None,
        "expiry_date": row.expiry_date.isoformat() if row.expiry_date else None,
        "customer_name": row.customer_name,
        "parent_id": row.parent_id,
        "site_id": row.site_id,
        "vrf": row.vrf,
        "vlan": row.vlan,
        "description": row.description,
        "tags": row.tags,
    }


def _reservation_snapshot(row: IpReservation) -> dict[str, object]:
    return {
        "address": row.address,
        "kind": row.kind,
        "name": row.name,
        "customer_name": row.customer_name,
        "allocation_date": row.allocation_date.isoformat() if row.allocation_date else None,
        "expiry_date": row.expiry_date.isoformat() if row.expiry_date else None,
        "owner": row.owner,
        "department": row.department,
        "location": row.location,
        "target_id": row.target_id,
        "site_id": row.site_id,
        "ticket_reference": row.ticket_reference,
    }


def _monitoring_settings(value: Any) -> IpamMonitoringSettings:
    if value is None:
        return DEFAULT_IPAM_MONITORING_SETTINGS
    if not isinstance(value, dict):
        raise IpamInvalidError("Stored IPAM monitoring settings are invalid")
    return IpamMonitoringSettings.model_validate(value)


def _usable_address_count(
    network: ipaddress.IPv4Network | ipaddress.IPv6Network,
) -> int:
    if network.version == 4 and network.prefixlen < 31:
        return max(network.num_addresses - 2, 1)
    return network.num_addresses


def _expiry_alert(
    *,
    kind: str,
    object_type: str,
    object_id: int,
    prefix_id: int,
    cidr: str,
    address: str | None,
    customer_name: str | None,
    expiry_date: date,
    days_remaining: int,
    critical_days: int,
) -> IpamMonitoringAlertRead:
    severity = "critical" if days_remaining <= critical_days else "warning"
    subject = address or cidr
    return IpamMonitoringAlertRead(
        kind=kind,
        severity=severity,
        prefix_id=prefix_id,
        object_type=object_type,
        object_id=object_id,
        cidr=cidr,
        address=address,
        customer_name=customer_name,
        title="Allocation expired" if days_remaining < 0 else "Allocation expiring",
        detail=(
            f"{subject} expired on {expiry_date.isoformat()}."
            if days_remaining < 0
            else f"{subject} expires on {expiry_date.isoformat()} "
            f"({days_remaining} days remaining)."
        ),
        days_remaining=days_remaining,
        utilization_percent=None,
    )


def _prefix_read(row: IpamPrefix) -> IpamPrefixRead:
    network = _network(row.cidr)
    return IpamPrefixRead(
        id=row.id,
        cidr=row.cidr,
        name=row.name,
        family=network.version,
        address_count=str(network.num_addresses),
        status=row.status,
        source=row.source,
        source_reference=row.source_reference,
        allocation_date=row.allocation_date,
        expiry_date=row.expiry_date,
        customer_name=row.customer_name,
        parent_id=row.parent_id,
        site_id=row.site_id,
        vrf=row.vrf,
        vlan=row.vlan,
        description=row.description,
        tags=row.tags,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _network(cidr: str) -> ipaddress.IPv4Network | ipaddress.IPv6Network:
    try:
        return ipaddress.ip_network(cidr.strip(), strict=False)
    except ValueError as error:
        raise IpamInvalidError("Enter a valid IPv4 or IPv6 CIDR prefix") from error


def _strictly_contains(
    parent: ipaddress.IPv4Network | ipaddress.IPv6Network,
    child: ipaddress.IPv4Network | ipaddress.IPv6Network,
) -> bool:
    return (
        parent.version == child.version
        and parent != child
        and int(parent.network_address) <= int(child.network_address)
        and int(child.broadcast_address) <= int(parent.broadcast_address)
    )


def _system_address_state(
    network: ipaddress.IPv4Network | ipaddress.IPv6Network,
    offset: int,
) -> str | None:
    if network.version != 4 or network.prefixlen > 30:
        return None
    if offset == 0:
        return "network"
    if offset == network.num_addresses - 1:
        return "broadcast"
    return None


def _ip_address(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    try:
        return ipaddress.ip_address(value.strip())
    except ValueError as error:
        raise IpamInvalidError("Enter a valid IPv4 or IPv6 address") from error


async def _lock_vrf(session: AsyncSession, vrf: str) -> None:
    await session.execute(select(func.pg_advisory_xact_lock(func.hashtext(vrf))))


async def _lock_prefix(session: AsyncSession, prefix_id: int) -> None:
    await session.execute(
        select(func.pg_advisory_xact_lock(func.hashtext(f"ipam-prefix:{prefix_id}")))
    )


async def _locked_prefix(session: AsyncSession, prefix_id: int) -> IpamPrefix:
    prefix = await session.get(IpamPrefix, prefix_id)
    if prefix is None:
        raise IpamNotFoundError("prefix does not exist")
    while True:
        vrf = prefix.vrf
        await _lock_vrf(session, vrf)
        refreshed = await session.scalar(
            select(IpamPrefix)
            .where(IpamPrefix.id == prefix_id)
            .execution_options(populate_existing=True)
        )
        if refreshed is None:
            raise IpamNotFoundError("prefix does not exist")
        prefix = refreshed
        if prefix.vrf == vrf:
            return prefix


async def _flush(session: AsyncSession, message: str) -> None:
    try:
        await session.flush()
    except IntegrityError as error:
        raise IpamConflictError(message) from error


def _first_free_subnet(
    parent: ipaddress.IPv4Network | ipaddress.IPv6Network,
    new_prefix: int,
    children: list[IpamPrefix],
) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    block_size = 1 << (parent.max_prefixlen - new_prefix)
    first = int(parent.network_address)
    end = int(parent.broadcast_address)
    candidate = first
    child_networks = sorted(
        (_network(child.cidr) for child in children),
        key=lambda child: int(child.network_address),
    )
    for child in child_networks:
        child_start = int(child.network_address)
        child_end = int(child.broadcast_address)
        aligned = ((candidate + block_size - 1) // block_size) * block_size
        if aligned + block_size - 1 < child_start:
            candidate = aligned
            break
        if aligned <= child_end:
            candidate = ((child_end + 1 + block_size - 1) // block_size) * block_size
    candidate = ((candidate + block_size - 1) // block_size) * block_size
    if candidate + block_size - 1 > end:
        return None
    return ipaddress.ip_network((candidate, new_prefix))


def _fetch_iana_csv(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={"Accept": "text/csv", "User-Agent": "PulseMonitor-IPAM/1"},
    )
    try:
        with urllib.request.urlopen(request, timeout=IANA_TIMEOUT_SECONDS) as response:
            content: bytes = response.read(IANA_MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise IpamInvalidError(f"Could not retrieve IANA reference data: {error}") from error
    if len(content) > IANA_MAX_BYTES:
        raise IpamInvalidError("IANA registry response exceeded the size limit")
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError as error:
        raise IpamInvalidError("IANA registry was not valid UTF-8 CSV") from error


def _parse_iana_csv(content: str, *, family: int, source_url: str) -> list[dict[str, Any]]:
    try:
        reader = csv.DictReader(io.StringIO(content))
        if not reader.fieldnames or "Address Block" not in reader.fieldnames:
            raise IpamInvalidError("IANA CSV is missing its Address Block column")
        rows: list[dict[str, Any]] = []
        for record in reader:
            blocks: object = record.get("Address Block", "")
            if not isinstance(blocks, str):
                raise IpamInvalidError("IANA CSV contained an invalid Address Block value")
            for raw_block in blocks.split(","):
                block = raw_block.strip().split()[0] if raw_block.strip() else ""
                if not block:
                    continue
                network = ipaddress.ip_network(block, strict=False)
                if network.version != family:
                    raise IpamInvalidError("IANA CSV contained a prefix from the wrong family")
                rows.append(
                    {
                        "prefix": str(network),
                        "family": family,
                        "name": _cell(record, "Name") or "Unnamed special-purpose block",
                        "rfc": _cell(record, "RFC"),
                        "allocation_date": _cell(record, "Allocation Date"),
                        "termination_date": _cell(record, "Termination Date"),
                        "source_allowed": _registry_bool(_cell(record, "Source")),
                        "destination_allowed": _registry_bool(_cell(record, "Destination")),
                        "forwardable": _registry_bool(_cell(record, "Forwardable")),
                        "globally_reachable": _registry_bool(_cell(record, "Globally Reachable")),
                        "reserved_by_protocol": _registry_bool(
                            _cell(record, "Reserved-by-Protocol")
                        ),
                        "source_url": source_url,
                    }
                )
    except (csv.Error, ValueError, IndexError) as error:
        raise IpamInvalidError(f"IANA registry CSV could not be parsed: {error}") from error
    if not rows:
        raise IpamInvalidError(f"IANA IPv{family} registry CSV contained no address blocks")
    return rows


def _cell(record: dict[str, str], name: str) -> str | None:
    raw_value: object = record.get(name, "")
    if not isinstance(raw_value, str):
        return None
    value = raw_value.strip()
    return value or None


def _registry_bool(value: str | None) -> bool | None:
    if value is None or value.upper().startswith("N/A"):
        return None
    if value.lower().startswith("true"):
        return True
    if value.lower().startswith("false"):
        return False
    return None


__all__ = [
    "IANA_REGISTRIES",
    "IpamConflictError",
    "IpamError",
    "IpamInvalidError",
    "IpamNotFoundError",
    "IpamService",
    "_first_free_subnet",
    "_parse_iana_csv",
]
