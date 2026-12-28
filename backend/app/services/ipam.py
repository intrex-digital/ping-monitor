"""Prefix hierarchy, address inventory, and IANA special-purpose registry operations."""

from __future__ import annotations

import asyncio
import csv
import io
import ipaddress
import urllib.error
import urllib.request
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.database import session_scope
from app.models import IanaSpecialPrefix, IpamPrefix, IpReservation, Site, Target
from app.network.lookup.validation import validate_mac
from app.schemas.ipam import (
    IanaSpecialPrefixRead,
    IanaSyncRead,
    IpamAddressPageRead,
    IpamAddressRead,
    IpamPrefixRead,
    IpamPrefixWrite,
    IpamReservationWrite,
    IpamSubnetWrite,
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

    async def create_prefix(self, payload: IpamPrefixWrite) -> IpamPrefixRead:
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
            audit("ipam.prefix_created", prefix_id=row.id, cidr=row.cidr, vrf=row.vrf)
            return _prefix_read(row)

    async def update_prefix(self, prefix_id: int, payload: IpamPrefixWrite) -> IpamPrefixRead:
        network = _network(payload.cidr)
        async with session_scope(self._session_factory) as session:
            await _lock_prefix(session, prefix_id)
            row = await session.get(IpamPrefix, prefix_id)
            if row is None:
                raise IpamNotFoundError("prefix does not exist")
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
            audit("ipam.prefix_updated", prefix_id=row.id, cidr=row.cidr, vrf=row.vrf)
            return _prefix_read(row)

    async def delete_prefix(self, prefix_id: int) -> None:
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
            await session.delete(row)
            audit("ipam.prefix_deleted", prefix_id=prefix_id, cidr=row.cidr, vrf=row.vrf)

    async def allocate_subnet(self, parent_id: int, payload: IpamSubnetWrite) -> IpamPrefixRead:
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
            audit(
                "ipam.subnet_allocated",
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
                row.custom_fields = payload.custom_fields
                row.updated_at = now
            await _flush(session, "That IP address already has a record in this VRF")
            await session.flush()
            await session.refresh(row)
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
                site_id=row.site_id,
                target_id=row.target_id,
                target_name=target[1] if target else None,
                notes=row.notes,
                custom_fields=row.custom_fields,
            )

    async def delete_reservation(self, prefix_id: int, address_text: str) -> None:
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
            await session.delete(row)
            audit("ipam.address_record_deleted", prefix_id=prefix.id, address=address)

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
