"""Prefix hierarchy, address inventory, and IANA special-purpose registry operations."""

from __future__ import annotations

import asyncio
import csv
import io
import ipaddress
import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import PurePath
from typing import Any, Literal

from sqlalchemy import String, bindparam, cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import CIDR, INET
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.database import session_scope
from app.models import (
    IanaSpecialPrefix,
    IpamAssignment,
    IpamAuditEvent,
    IpamCustomer,
    IpamImportBatch,
    IpamPrefix,
    IpamRegistryBlock,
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
    IpamAssignmentRead,
    IpamAssignmentWrite,
    IpamAuditEventRead,
    IpamBlockReportRead,
    IpamCustomerRead,
    IpamCustomerWrite,
    IpamImportBatchRead,
    IpamImportCommitWrite,
    IpamImportMapping,
    IpamImportPreviewRead,
    IpamImportRowRead,
    IpamMergeWrite,
    IpamMonitoringAlertRead,
    IpamMonitoringRead,
    IpamMonitoringSettings,
    IpamOperationPreview,
    IpamPrefixRead,
    IpamPrefixWrite,
    IpamRegistryBlockRead,
    IpamRegistryBlockWrite,
    IpamReleaseWrite,
    IpamReservationWrite,
    IpamResizeWrite,
    IpamRouteSummaryRead,
    IpamRouteSummaryWrite,
    IpamSearchRead,
    IpamSplitWrite,
    IpamSubnetWrite,
    IpamUtilizationRead,
)
from app.services.ipam_import import IpamFileError, parse_ipam_file
from app.services.pdf_export import build_pdf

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
MAX_IPAM_CUSTOMER_PAGE_SIZE = 1000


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
            await self._advance_quarantines(session, actor="system")
            statement = (
                select(IpamPrefix)
                .where(IpamPrefix.released_at.is_(None))
                .order_by(IpamPrefix.vrf, IpamPrefix.cidr)
                .limit(limit)
            )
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
            await self._advance_quarantines(session, actor="system")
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
                quarantine_until=payload.quarantine_until,
                customer_name=payload.customer_name,
                parent_id=parent.id if parent is not None else None,
                site_id=payload.site_id,
                vrf=payload.vrf,
                vlan=payload.vlan,
                description=payload.description,
                tags=payload.tags,
                kind=payload.kind,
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
                        IpReservation.released_at.is_(None),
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
            await self._advance_quarantines(session, actor="system")
            await _lock_prefix(session, prefix_id)
            row = await session.get(IpamPrefix, prefix_id)
            if row is None:
                raise IpamNotFoundError("prefix does not exist")
            if row.released_at is not None:
                raise IpamConflictError("A retired prefix cannot be edited")
            before = _prefix_snapshot(row)
            for vrf in sorted({row.vrf, payload.vrf}):
                await _lock_vrf(session, vrf)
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
                            ),
                            IpReservation.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            parent = await self._validate_hierarchy(
                session,
                network,
                payload.parent_id,
                payload.vrf,
                exclude_id=row.id,
                exclude_reservation_ids={reservation.id for reservation in reservations},
            )
            children = list(
                (
                    await session.execute(
                        select(IpamPrefix).where(
                            IpamPrefix.parent_id == row.id,
                            IpamPrefix.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            if any(not _strictly_contains(network, _network(child.cidr)) for child in children):
                raise IpamConflictError("The updated prefix must continue to contain every child")
            if children and row.vrf != payload.vrf:
                raise IpamConflictError("Move or reparent child prefixes before changing this VRF")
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
            row.quarantine_until = payload.quarantine_until
            row.customer_name = payload.customer_name
            row.parent_id = parent.id if parent is not None else None
            row.site_id = payload.site_id
            row.vrf = payload.vrf
            row.vlan = payload.vlan
            row.description = payload.description
            row.tags = payload.tags
            row.kind = payload.kind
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
                select(IpamPrefix.id)
                .where(
                    IpamPrefix.parent_id == row.id,
                    IpamPrefix.released_at.is_(None),
                )
                .limit(1)
            )
            has_assignment = await session.scalar(
                select(IpamAssignment.id)
                .where(
                    IpamAssignment.prefix_id == row.id,
                    IpamAssignment.end_date.is_(None),
                    IpamAssignment.cancelled_at.is_(None),
                )
                .limit(1)
            )
            if has_children is not None:
                raise IpamConflictError("Retire child prefixes before retiring this prefix")
            if has_assignment is not None:
                raise IpamConflictError("Release the active customer assignment before retiring it")
            if row.released_at is not None:
                raise IpamConflictError("Prefix is already retired")
            has_active_address_record = await session.scalar(
                select(IpReservation.id)
                .where(
                    or_(
                        IpReservation.prefix_id == row.id,
                        (
                            IpReservation.prefix_id.is_(None)
                            & (IpReservation.subnet == row.cidr)
                            & (IpReservation.vrf == row.vrf)
                        ),
                    ),
                    IpReservation.released_at.is_(None),
                )
                .limit(1)
            )
            if has_active_address_record is not None:
                raise IpamConflictError(
                    "Release active address records before retiring this prefix"
                )
            before = _prefix_snapshot(row)
            row.status = "released"
            row.released_at = datetime.now(UTC)
            row.updated_at = row.released_at
            _record_audit_event(
                session,
                action="prefix.retired",
                object_type="prefix",
                object_id=row.id,
                prefix_id=row.id,
                cidr=row.cidr,
                actor=actor,
                before=before,
                after=_prefix_snapshot(row),
            )
            audit(
                "ipam.prefix_retired",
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
        dry_run: bool = False,
    ) -> IpamPrefixRead | IpamOperationPreview:
        async with session_scope(self._session_factory) as session:
            await self._advance_quarantines(session, actor="system")
            parent = await _locked_prefix(session, parent_id)
            if parent.released_at is not None:
                raise IpamConflictError("A retired prefix cannot be subnetted")
            if parent.status == "quarantine":
                raise IpamConflictError("A quarantined prefix cannot be subnetted")
            parent_network = _network(parent.cidr)
            if payload.new_prefix <= parent_network.prefixlen:
                raise IpamInvalidError("The child prefix length must be longer than its parent")
            if payload.new_prefix > parent_network.max_prefixlen:
                raise IpamInvalidError("The requested prefix length is outside the address family")
            children = list(
                (
                    await session.execute(
                        select(IpamPrefix)
                        .where(
                            IpamPrefix.parent_id == parent.id,
                            IpamPrefix.released_at.is_(None),
                        )
                        .order_by(IpamPrefix.cidr)
                    )
                ).scalars()
            )
            parent_addresses = await _parent_address_networks(session, parent)
            network = _best_fit_subnet(
                parent_network,
                payload.new_prefix,
                [*children, *parent_addresses],
            )
            if network is None:
                raise IpamConflictError(
                    "No free subnet of that size remains in the selected prefix"
                )
            if dry_run:
                return IpamOperationPreview(
                    operation="allocate",
                    preview=True,
                    parent_prefix_id=parent.id,
                    cidrs=[str(network)],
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
                kind=payload.kind,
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
            prefix_tree = (
                select(IpamPrefix.id.label("id"), IpamPrefix.parent_id.label("parent_id"))
                .where(IpamPrefix.id == prefix.id)
                .cte("prefix_tree", recursive=True)
            )
            prefix_tree = prefix_tree.union_all(
                select(IpamPrefix.id, IpamPrefix.parent_id).join(
                    prefix_tree,
                    IpamPrefix.parent_id == prefix_tree.c.id,
                )
            )
            scoped_prefixes = list(
                (
                    await session.execute(
                        select(IpamPrefix)
                        .join(prefix_tree, IpamPrefix.id == prefix_tree.c.id)
                        .where(IpamPrefix.released_at.is_(None))
                    )
                ).scalars()
            )
            scope_ids = {row.id for row in scoped_prefixes}
            scope_cidrs = {row.cidr for row in scoped_prefixes}
            assignment_rows = (
                await session.execute(
                    select(IpamAssignment, IpamCustomer)
                    .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                    .where(
                        IpamAssignment.prefix_id.in_(scope_ids),
                        IpamAssignment.end_date.is_(None),
                        IpamAssignment.cancelled_at.is_(None),
                    )
                )
            ).all()
            prefix_by_id = {row.id: row for row in scoped_prefixes}
            assigned_networks = sorted(
                [
                    (
                        _network(prefix_by_id[assignment.prefix_id].cidr),
                        customer.name,
                        assignment.start_date,
                    )
                    for assignment, customer in assignment_rows
                    if assignment.prefix_id in prefix_by_id
                ],
                key=lambda item: item[0].prefixlen,
                reverse=True,
            )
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
                                IpReservation.prefix_id.in_(scope_ids),
                                (
                                    IpReservation.prefix_id.is_(None)
                                    & IpReservation.subnet.in_(scope_cidrs)
                                    & (IpReservation.vrf == prefix.vrf)
                                ),
                            ),
                            IpReservation.released_at.is_(None),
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
            for _index, address_text in zip(offsets, addresses, strict=True):
                reservation = by_address.get(address_text)
                target = by_target.get(address_text)
                address_value = ipaddress.ip_address(address_text)
                system_state = _system_address_state_for_address(
                    address_value,
                    [network, *(_network(row.cidr) for row in scoped_prefixes)],
                )
                assignment = _assignment_for_address(address_value, assigned_networks)
                if system_state is not None:
                    state = system_state
                elif reservation is not None:
                    state = reservation.kind
                elif target is not None:
                    state = "target"
                elif assignment is not None:
                    state = "allocated"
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
                        customer_name=(
                            reservation.customer_name
                            if reservation and reservation.customer_name
                            else assignment[1]
                            if assignment
                            else None
                        ),
                        allocation_date=(
                            reservation.allocation_date
                            if reservation
                            else assignment[2]
                            if assignment
                            else None
                        ),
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
            if prefix.released_at is not None:
                raise IpamConflictError("Address records cannot be changed on a retired prefix")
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
                    IpReservation.released_at.is_(None),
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
            if prefix.released_at is not None:
                raise IpamConflictError("Address records cannot be changed on a retired prefix")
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
                    IpReservation.released_at.is_(None),
                )
            )
            if row is None:
                raise IpamNotFoundError("address record does not exist")
            before = _reservation_snapshot(row)
            now = datetime.now(UTC)
            row.released_at = now
            row.updated_at = now
            _record_audit_event(
                session,
                action="address.released",
                object_type="address",
                object_id=row.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                address=address,
                actor=actor,
                before=before,
                after=_reservation_snapshot(row),
            )
            audit("ipam.address_record_released", actor=actor, prefix_id=prefix.id, address=address)

    async def export_reservations(self, prefix_id: int) -> bytes:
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
                            ),
                            IpReservation.released_at.is_(None),
                        )
                        .order_by(IpReservation.address)
                    )
                ).scalars()
            )
            for row in rows:
                writer.writerow(
                    [row.address] + [getattr(row, column) or "" for column in columns[1:]]
                )
        parsed = list(csv.reader(io.StringIO(output.getvalue())))
        return build_pdf(
            "IPAM Prefix Reservations",
            subtitle="Prefix address records",
            columns=parsed[0] if parsed else (),
            rows=parsed[1:] if parsed else [],
        )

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
            reservation_filter = reservation_filter & IpReservation.released_at.is_(None)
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
            for prefix in sorted(
                prefixes,
                key=lambda row: _network(row.cidr).prefixlen,
                reverse=True,
            ):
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

            for prefix in sorted(
                prefixes,
                key=lambda item: _network(item.cidr).prefixlen,
                reverse=True,
            ):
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

    async def customers(
        self, *, query: str | None = None, include_inactive: bool = True
    ) -> list[IpamCustomerRead]:
        async with session_scope(self._session_factory) as session:
            statement = (
                select(IpamCustomer).order_by(IpamCustomer.name).limit(MAX_IPAM_CUSTOMER_PAGE_SIZE)
            )
            if not include_inactive:
                statement = statement.where(IpamCustomer.active.is_(True))
            if query:
                match = f"%{query.strip()}%"
                statement = statement.where(
                    or_(
                        IpamCustomer.name.ilike(match),
                        IpamCustomer.code.ilike(match),
                        IpamCustomer.email.ilike(match),
                    )
                )
            return [_customer_read(row) for row in (await session.execute(statement)).scalars()]

    async def create_customer(self, payload: IpamCustomerWrite, *, actor: str) -> IpamCustomerRead:
        async with session_scope(self._session_factory) as session:
            row = IpamCustomer(**payload.model_dump())
            session.add(row)
            await _flush(session, "A customer with this code already exists")
            await session.refresh(row)
            _record_audit_event(
                session,
                action="customer.created",
                object_type="customer",
                object_id=row.id,
                prefix_id=None,
                cidr=None,
                actor=actor,
                after=_customer_snapshot(row),
            )
            return _customer_read(row)

    async def update_customer(
        self, customer_id: int, payload: IpamCustomerWrite, *, actor: str
    ) -> IpamCustomerRead:
        async with session_scope(self._session_factory) as session:
            row = await session.get(IpamCustomer, customer_id)
            if row is None:
                raise IpamNotFoundError("customer does not exist")
            if not payload.active:
                current = await session.scalar(
                    select(IpamAssignment.id)
                    .where(
                        IpamAssignment.customer_id == customer_id,
                        IpamAssignment.end_date.is_(None),
                        IpamAssignment.cancelled_at.is_(None),
                    )
                    .limit(1)
                )
                if current is not None:
                    raise IpamConflictError(
                        "Release the customer's active prefixes before deactivating them"
                    )
            before = _customer_snapshot(row)
            for key, value in payload.model_dump().items():
                setattr(row, key, value)
            row.updated_at = datetime.now(UTC)
            await _flush(session, "A customer with this code already exists")
            _record_audit_event(
                session,
                action="customer.updated",
                object_type="customer",
                object_id=row.id,
                prefix_id=None,
                cidr=None,
                actor=actor,
                before=before,
                after=_customer_snapshot(row),
            )
            return _customer_read(row)

    async def registry_blocks(self) -> list[IpamRegistryBlockRead]:
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(IpamRegistryBlock, IpamPrefix)
                    .join(IpamPrefix, IpamPrefix.id == IpamRegistryBlock.prefix_id)
                    .where(IpamPrefix.released_at.is_(None))
                    .order_by(IpamPrefix.cidr)
                    .limit(MAX_PREFIX_PAGE_SIZE)
                )
            ).all()
            return [_registry_block_read(block, prefix) for block, prefix in rows]

    async def export_apnic_registry_draft(self) -> bytes:
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(IpamRegistryBlock, IpamPrefix)
                    .join(IpamPrefix, IpamPrefix.id == IpamRegistryBlock.prefix_id)
                    .where(
                        IpamRegistryBlock.source_type == "apnic",
                        IpamPrefix.released_at.is_(None),
                    )
                    .order_by(IpamPrefix.cidr)
                )
            ).all()
            objects: list[str] = [
                "# Review-only APNIC object draft. This file does not update APNIC records."
            ]
            for block, prefix in rows:
                network = _network(prefix.cidr)
                netname = "".join(
                    char if char.isascii() and (char.isalnum() or char in "-_") else "-"
                    for char in (block.netname or prefix.name).upper()
                )[:64].strip("-")
                if not netname:
                    netname = f"PM-IPAM-{prefix.id}"
                range_value = (
                    f"{network.network_address} - {network.broadcast_address}"
                    if network.version == 4
                    else str(network)
                )
                lines = [
                    f"{'inetnum' if network.version == 4 else 'inet6num'}: {range_value}",
                    f"netname: {netname}",
                    f"descr: {_clean_registry_text(prefix.name)}",
                ]
                if block.provider:
                    lines.append(
                        f"remarks: Upstream provider: {_clean_registry_text(block.provider)}"
                    )
                if block.contract_reference:
                    lines.append(
                        "remarks: Contract reference: "
                        f"{_clean_registry_text(block.contract_reference)}"
                    )
                if block.date_received:
                    lines.append(f"remarks: Received: {block.date_received.isoformat()}")
                if block.notes:
                    lines.append(f"remarks: {_clean_registry_text(block.notes)}")
                lines.extend(("source: APNIC", ""))
                objects.append("\n".join(lines))
            text = "\n\n".join(objects).rstrip() + "\n"
            return build_pdf(
                "APNIC Registry Draft",
                subtitle="Review-only draft; does not update APNIC records",
                columns=("Draft object",),
                rows=[[text]],
                record_layout=True,
            )

    async def preview_import(
        self,
        file_name: str,
        content: bytes,
        mapping: IpamImportMapping,
        *,
        actor: str,
    ) -> IpamImportPreviewRead:
        try:
            headers, raw_rows = parse_ipam_file(
                file_name,
                content,
                sheet_name=mapping.sheet_name,
            )
        except IpamFileError as error:
            raise IpamInvalidError(str(error)) from error
        allowed_columns = {
            "cidr",
            "name",
            "vrf",
            "source",
            "source_type",
            "provider",
            "contract_reference",
            "netname",
            "source_reference",
            "status",
            "kind",
            "parent_cidr",
            "allocation_date",
            "expiry_date",
            "quarantine_until",
            "date_received",
            "return_date",
            "customer",
            "order_reference",
            "assignment_kind",
            "start_date",
            "end_date",
            "description",
            "vlan",
        }
        if "cidr" not in mapping.columns:
            raise IpamInvalidError("Map a source column to the required CIDR field")
        if set(mapping.columns) - allowed_columns:
            raise IpamInvalidError("The import mapping contains an unsupported field")
        header_by_name = {header.strip().casefold(): header for header in headers if header.strip()}
        for field, column in mapping.columns.items():
            if column.strip().casefold() not in header_by_name:
                raise IpamInvalidError(f"Mapped column for {field} does not exist in this file")
        if not raw_rows:
            raise IpamInvalidError("The uploaded file contains no data rows")
        async with session_scope(self._session_factory) as session:
            existing = list(
                (
                    await session.execute(
                        select(IpamPrefix).where(IpamPrefix.released_at.is_(None))
                    )
                ).scalars()
            )
            customers = list(
                (
                    await session.execute(select(IpamCustomer).where(IpamCustomer.active.is_(True)))
                ).scalars()
            )
            customer_lookup = {
                value.casefold(): customer
                for customer in customers
                for value in (customer.name, customer.code)
                if value
            }
            normalized = [
                _normalize_import_row(row_number, row, mapping.columns, header_by_name)
                for row_number, row in raw_rows
            ]
            row_by_cidr: dict[tuple[str, str], list[dict[str, Any]]] = {}
            for item in normalized:
                if item["cidr"] is not None:
                    row_by_cidr.setdefault((item["vrf"], item["cidr"]), []).append(item)
            for duplicates in row_by_cidr.values():
                if len(duplicates) > 1:
                    for item in duplicates:
                        item["errors"].append("CIDR is duplicated in this import")
            existing_by_key = {(row.vrf, str(row.cidr)): row for row in existing}
            existing_networks = [(row, _network(row.cidr)) for row in existing]
            for item in normalized:
                if item["customer"]:
                    customer = customer_lookup.get(item["customer"].casefold())
                    if customer is None:
                        item["errors"].append(
                            f"Unknown active customer {item['customer']!r}; create it before import"
                        )
                    else:
                        item["customer_id"] = customer.id
                        item["customer_name"] = customer.name
                if item["customer"] and item["start_date"] is None:
                    item["errors"].append("Customer assignments require a start_date")
                if (
                    item["start_date"] is not None
                    and item["end_date"] is not None
                    and item["end_date"] < item["start_date"]
                ):
                    item["errors"].append("Assignment end_date precedes its start_date")
                if (item["vrf"], item["cidr"]) in existing_by_key:
                    item["errors"].append("CIDR already exists in this VRF")
            valid_rows = [
                item for item in normalized if item["cidr"] is not None and not item["errors"]
            ]
            valid_networks = [(item, _network(item["cidr"])) for item in valid_rows]
            for item, network in valid_networks:
                candidates: list[tuple[int, int, str]] = []
                explicit = item["parent_cidr"]
                if explicit:
                    parent_network = _network(explicit)
                    if parent_network.version != network.version or not _strictly_contains(
                        parent_network, network
                    ):
                        item["errors"].append("parent_cidr must strictly contain this prefix")
                        continue
                    for row, current_network in existing_networks:
                        if row.vrf == item["vrf"] and str(current_network) == str(parent_network):
                            candidates.append((current_network.prefixlen, row.id, "existing"))
                    for parent_item, current_network in valid_networks:
                        if (
                            parent_item["row_number"] != item["row_number"]
                            and parent_item["vrf"] == item["vrf"]
                            and str(current_network) == str(parent_network)
                        ):
                            candidates.append(
                                (current_network.prefixlen, parent_item["row_number"], "import")
                            )
                else:
                    for row, current_network in existing_networks:
                        if (
                            row.vrf == item["vrf"]
                            and current_network.version == network.version
                            and _strictly_contains(current_network, network)
                        ):
                            candidates.append((current_network.prefixlen, row.id, "existing"))
                    for parent_item, current_network in valid_networks:
                        if (
                            parent_item["row_number"] != item["row_number"]
                            and parent_item["vrf"] == item["vrf"]
                            and _strictly_contains(current_network, network)
                        ):
                            candidates.append(
                                (current_network.prefixlen, parent_item["row_number"], "import")
                            )
                if explicit and not candidates:
                    item["errors"].append(
                        "parent_cidr does not identify a current or imported prefix"
                    )
                elif candidates:
                    _prefix_length, parent_key, parent_type = max(candidates)
                    if parent_type == "existing":
                        item["parent_existing_id"] = parent_key
                    else:
                        item["parent_row_number"] = parent_key
                if item["source_type"] and (
                    item["parent_existing_id"] is not None or item["parent_row_number"] is not None
                ):
                    item["errors"].append("Registry/provider details can only be on a root block")
                if item["status"] == "quarantine" and item["quarantine_until"] is None:
                    item["errors"].append("Quarantined prefixes require quarantine_until")
            for index, (first, first_network) in enumerate(valid_networks):
                if first["errors"]:
                    continue
                for second, second_network in valid_networks[index + 1 :]:
                    if second["errors"] or first["vrf"] != second["vrf"]:
                        continue
                    if not first_network.overlaps(second_network):
                        continue
                    if not (
                        _import_ancestor(first, second, normalized)
                        or _import_ancestor(second, first, normalized)
                    ):
                        first["errors"].append(
                            f"Prefix overlaps import row {second['row_number']} "
                            "without a parent relationship"
                        )
                        second["errors"].append(
                            f"Prefix overlaps import row {first['row_number']} "
                            "without a parent relationship"
                        )
            for item, network in valid_networks:
                if item["errors"]:
                    continue
                ancestor_ids = _import_existing_ancestors(item, normalized, existing)
                for current, current_network in existing_networks:
                    if current.vrf != item["vrf"] or not network.overlaps(current_network):
                        continue
                    if current_network == network:
                        item["errors"].append("CIDR already exists in this VRF")
                    elif (
                        _strictly_contains(current_network, network)
                        and current.id not in ancestor_ids
                    ):
                        item["errors"].append(
                            f"Prefix overlaps {current.cidr} but is not its descendant"
                        )
                    elif _strictly_contains(network, current_network):
                        item["errors"].append(
                            f"Prefix would contain existing block {current.cidr}; "
                            "reparenting is not automatic"
                        )
                    else:
                        item["errors"].append(
                            f"Prefix partially overlaps existing block {current.cidr}"
                        )
            preview = {
                "rows": normalized,
                "headers": headers,
            }
            invalid_count = sum(bool(item["errors"]) for item in normalized)
            batch = IpamImportBatch(
                file_name=PurePath(file_name).name[:255],
                status="previewed",
                mapping_json={
                    "sheet_name": mapping.sheet_name or "",
                    **mapping.columns,
                },
                preview_json=preview,
                row_count=len(normalized),
                error_count=invalid_count,
                created_by=actor[:100],
            )
            session.add(batch)
            await session.flush()
            await session.refresh(batch)
            _record_audit_event(
                session,
                action="import.previewed",
                object_type="import",
                object_id=batch.id,
                prefix_id=None,
                cidr=None,
                actor=actor,
                after={
                    "file_name": batch.file_name,
                    "row_count": batch.row_count,
                    "error_count": batch.error_count,
                },
            )
            return _import_preview_read(batch)

    async def import_batches(self, *, limit: int = 100) -> list[IpamImportBatchRead]:
        if not 1 <= limit <= 500:
            raise IpamInvalidError("Import history limit must be between 1 and 500")
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(IpamImportBatch).order_by(IpamImportBatch.created_at.desc()).limit(limit)
                )
            ).scalars()
            return [_import_batch_read(row) for row in rows]

    async def commit_import(
        self,
        batch_id: int,
        payload: IpamImportCommitWrite,
        *,
        actor: str,
    ) -> IpamImportBatchRead:
        skip_rows = set(payload.skip_rows)
        if len(skip_rows) != len(payload.skip_rows):
            raise IpamInvalidError("A row can be skipped only once")
        async with session_scope(self._session_factory) as session:
            batch = await session.scalar(
                select(IpamImportBatch).where(IpamImportBatch.id == batch_id).with_for_update()
            )
            if batch is None:
                raise IpamNotFoundError("Import batch does not exist")
            if batch.status != "previewed":
                raise IpamConflictError("Only a previewed import batch can be committed")
            raw_rows = batch.preview_json.get("rows")
            if not isinstance(raw_rows, list):
                raise IpamConflictError("The saved import preview is invalid")
            rows = [row for row in raw_rows if isinstance(row, dict)]
            row_numbers = {int(row["row_number"]) for row in rows}
            if skip_rows - row_numbers:
                raise IpamInvalidError("Skip rows must match rows in the saved import preview")
            remaining_errors = [
                row for row in rows if int(row["row_number"]) not in skip_rows and row.get("errors")
            ]
            if remaining_errors:
                raise IpamInvalidError(
                    "Skip each invalid row or upload a corrected file before committing"
                )
            selected = [row for row in rows if int(row["row_number"]) not in skip_rows]
            if not selected:
                raise IpamInvalidError("The import has no rows left to commit")
            imported_rows = {int(row["row_number"]): row for row in selected}
            for row in selected:
                parent_row = row.get("parent_row_number")
                if parent_row is not None and int(parent_row) not in imported_rows:
                    raise IpamInvalidError(
                        f"Import row {row['row_number']} depends on a skipped parent row"
                    )
            for vrf in sorted({str(row["vrf"]) for row in selected}):
                await _lock_vrf(session, vrf)
            created_by_row: dict[int, IpamPrefix] = {}
            now = datetime.now(UTC)
            for item in sorted(
                selected,
                key=lambda row: (
                    4 if ipaddress.ip_network(str(row["cidr"])).version == 4 else 6,
                    ipaddress.ip_network(str(row["cidr"])).prefixlen,
                    int(row["row_number"]),
                ),
            ):
                row_number = int(item["row_number"])
                parent_row = item.get("parent_row_number")
                parent_id = (
                    created_by_row[int(parent_row)].id
                    if parent_row is not None
                    else int(item["parent_existing_id"])
                    if item.get("parent_existing_id") is not None
                    else None
                )
                network = _network(str(item["cidr"]))
                await self._validate_hierarchy(
                    session,
                    network,
                    parent_id,
                    str(item["vrf"]),
                )
                customer_id = item.get("customer_id")
                customer: IpamCustomer | None = None
                if customer_id is not None:
                    customer = await session.get(IpamCustomer, int(customer_id))
                    if customer is None or not customer.active:
                        raise IpamConflictError(
                            f"Customer for import row {row_number} is no longer active"
                        )
                prefix = IpamPrefix(
                    cidr=str(network),
                    name=str(item["name"]),
                    status=str(item["status"]),
                    source=str(item["source"]),
                    kind=str(item["kind"]),
                    source_reference=item.get("source_reference"),
                    allocation_date=_import_date(item.get("allocation_date")),
                    expiry_date=_import_date(item.get("expiry_date")),
                    quarantine_until=_import_date(item.get("quarantine_until")),
                    customer_name=customer.name if customer else None,
                    parent_id=parent_id,
                    vrf=str(item["vrf"]),
                    vlan=item.get("vlan"),
                    description=item.get("description"),
                    tags=[],
                    import_batch_id=batch.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(prefix)
                await _flush(
                    session,
                    f"Import row {row_number} conflicts with saved IPAM data",
                )
                await session.refresh(prefix)
                created_by_row[row_number] = prefix
                source_type = item.get("source_type")
                if source_type:
                    session.add(
                        IpamRegistryBlock(
                            prefix_id=prefix.id,
                            source_type=str(source_type),
                            provider=item.get("provider"),
                            contract_reference=item.get("contract_reference"),
                            netname=item.get("netname"),
                            date_received=_import_date(item.get("date_received")),
                            return_date=_import_date(item.get("return_date")),
                        )
                    )
                if customer is not None:
                    session.add(
                        IpamAssignment(
                            prefix_id=prefix.id,
                            customer_id=customer.id,
                            assignment_kind=str(item["assignment_kind"]),
                            order_reference=item.get("order_reference"),
                            start_date=_import_date(item.get("start_date")) or date.today(),
                            end_date=_import_date(item.get("end_date")),
                            notes=None,
                            created_by=actor[:100],
                            import_batch_id=batch.id,
                        )
                    )
                _record_audit_event(
                    session,
                    action="prefix.imported",
                    object_type="prefix",
                    object_id=prefix.id,
                    prefix_id=prefix.id,
                    cidr=prefix.cidr,
                    actor=actor,
                    after=_prefix_snapshot(prefix),
                    detail={"import_batch_id": batch.id, "row_number": row_number},
                )
            batch.status = "committed"
            batch.committed_at = now
            await _flush(session, "The import transaction could not be committed")
            _record_audit_event(
                session,
                action="import.committed",
                object_type="import",
                object_id=batch.id,
                prefix_id=None,
                cidr=None,
                actor=actor,
                after={
                    "import_batch_id": batch.id,
                    "committed_rows": len(selected),
                    "skipped_rows": sorted(skip_rows),
                },
            )
            return _import_batch_read(batch)

    async def undo_import(self, batch_id: int, *, actor: str) -> IpamImportBatchRead:
        async with session_scope(self._session_factory) as session:
            batch = await session.scalar(
                select(IpamImportBatch).where(IpamImportBatch.id == batch_id).with_for_update()
            )
            if batch is None:
                raise IpamNotFoundError("Import batch does not exist")
            if batch.status != "committed" or batch.committed_at is None:
                raise IpamConflictError("Only a committed import batch can be undone")
            prefixes = list(
                (
                    await session.execute(
                        select(IpamPrefix)
                        .where(IpamPrefix.import_batch_id == batch.id)
                        .order_by(IpamPrefix.id)
                        .with_for_update()
                    )
                ).scalars()
            )
            if not prefixes:
                raise IpamConflictError("The import batch has no managed prefixes to undo")
            prefix_ids = [prefix.id for prefix in prefixes]
            for vrf in sorted({prefix.vrf for prefix in prefixes}):
                await _lock_vrf(session, vrf)
            external_child = await session.scalar(
                select(IpamPrefix.id)
                .where(
                    IpamPrefix.parent_id.in_(prefix_ids),
                    or_(
                        IpamPrefix.import_batch_id.is_(None),
                        IpamPrefix.import_batch_id != batch.id,
                    ),
                )
                .limit(1)
            )
            if external_child is not None:
                raise IpamConflictError("An imported prefix has child records created after import")
            external_assignment = await session.scalar(
                select(IpamAssignment.id)
                .where(
                    IpamAssignment.prefix_id.in_(prefix_ids),
                    or_(
                        IpamAssignment.import_batch_id.is_(None),
                        IpamAssignment.import_batch_id != batch.id,
                    ),
                )
                .limit(1)
            )
            if external_assignment is not None:
                raise IpamConflictError(
                    "An imported prefix has assignment history created outside this batch"
                )
            reservations = await session.scalar(
                select(IpReservation.id).where(IpReservation.prefix_id.in_(prefix_ids)).limit(1)
            )
            if reservations is not None:
                raise IpamConflictError(
                    "An imported prefix has address records and cannot be undone"
                )
            changed_event = await session.scalar(
                select(IpamAuditEvent.id)
                .where(
                    IpamAuditEvent.prefix_id.in_(prefix_ids),
                    IpamAuditEvent.created_at > batch.committed_at,
                    IpamAuditEvent.action != "prefix.imported",
                )
                .limit(1)
            )
            if changed_event is not None or any(
                prefix.updated_at != batch.committed_at for prefix in prefixes
            ):
                raise IpamConflictError(
                    "The import has changed since commit and can no longer be undone safely"
                )
            now = datetime.now(UTC)
            assignments = list(
                (
                    await session.execute(
                        select(IpamAssignment).where(
                            IpamAssignment.prefix_id.in_(prefix_ids),
                            IpamAssignment.import_batch_id == batch.id,
                        )
                    )
                ).scalars()
            )
            for assignment in assignments:
                assignment.cancelled_at = now
            for prefix in sorted(
                prefixes,
                key=lambda item: _network(item.cidr).prefixlen,
                reverse=True,
            ):
                before = _prefix_snapshot(prefix)
                prefix.status = "released"
                prefix.released_at = now
                prefix.quarantine_until = None
                prefix.updated_at = now
                _record_audit_event(
                    session,
                    action="prefix.import_undone",
                    object_type="prefix",
                    object_id=prefix.id,
                    prefix_id=prefix.id,
                    cidr=prefix.cidr,
                    actor=actor,
                    before=before,
                    after=_prefix_snapshot(prefix),
                    detail={"import_batch_id": batch.id},
                )
            batch.status = "undone"
            batch.undone_at = now
            _record_audit_event(
                session,
                action="import.undone",
                object_type="import",
                object_id=batch.id,
                prefix_id=None,
                cidr=None,
                actor=actor,
                after={"import_batch_id": batch.id, "retired_prefix_ids": prefix_ids},
            )
            return _import_batch_read(batch)

    async def save_registry_block(
        self,
        prefix_id: int,
        payload: IpamRegistryBlockWrite,
        *,
        actor: str,
    ) -> IpamRegistryBlockRead:
        async with session_scope(self._session_factory) as session:
            prefix = await session.get(IpamPrefix, prefix_id)
            if prefix is None or prefix.released_at is not None:
                raise IpamNotFoundError("active prefix does not exist")
            if prefix.parent_id is not None:
                raise IpamInvalidError("Registry source details belong on a top-level prefix")
            block = await session.scalar(
                select(IpamRegistryBlock).where(IpamRegistryBlock.prefix_id == prefix_id)
            )
            before = _registry_snapshot(block) if block is not None else None
            if block is None:
                block = IpamRegistryBlock(prefix_id=prefix_id, **payload.model_dump())
                session.add(block)
                action = "registry_block.created"
            else:
                for key, value in payload.model_dump().items():
                    setattr(block, key, value)
                block.updated_at = datetime.now(UTC)
                action = "registry_block.updated"
            await _flush(session, "Could not save source-block details")
            await session.refresh(block)
            _record_audit_event(
                session,
                action=action,
                object_type="registry",
                object_id=block.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                actor=actor,
                before=before,
                after=_registry_snapshot(block),
            )
            return _registry_block_read(block, prefix)

    async def assignment_history(self, prefix_id: int) -> list[IpamAssignmentRead]:
        async with session_scope(self._session_factory) as session:
            if await session.get(IpamPrefix, prefix_id) is None:
                raise IpamNotFoundError("prefix does not exist")
            rows = (
                await session.execute(
                    select(IpamAssignment, IpamCustomer)
                    .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                    .where(IpamAssignment.prefix_id == prefix_id)
                    .order_by(IpamAssignment.start_date.desc(), IpamAssignment.id.desc())
                )
            ).all()
            return [_assignment_read(assignment, customer) for assignment, customer in rows]

    async def all_assignment_history(
        self,
        *,
        customer_id: int | None = None,
        root_prefix_id: int | None = None,
        subnet_id: int | None = None,
        status: Literal["active", "released", "cancelled"] | None = None,
        assignment_kind: Literal["assignment", "sub-allocation"] | None = None,
        search: str | None = None,
        start_date_from: date | None = None,
        start_date_to: date | None = None,
        end_date_from: date | None = None,
        end_date_to: date | None = None,
    ) -> list[IpamAssignmentRead]:
        async with session_scope(self._session_factory) as session:
            statement = (
                select(IpamAssignment, IpamCustomer)
                .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                .join(IpamPrefix, IpamPrefix.id == IpamAssignment.prefix_id)
            )
            if customer_id is not None:
                statement = statement.where(IpamAssignment.customer_id == customer_id)
            if subnet_id is not None:
                statement = statement.where(IpamAssignment.prefix_id == subnet_id)
            elif root_prefix_id is not None:
                statement = statement.where(IpamAssignment.prefix_id == root_prefix_id)
            if status == "active":
                statement = statement.where(
                    IpamAssignment.end_date.is_(None),
                    IpamAssignment.cancelled_at.is_(None),
                )
            elif status == "released":
                statement = statement.where(
                    IpamAssignment.end_date.is_not(None),
                    IpamAssignment.cancelled_at.is_(None),
                )
            elif status == "cancelled":
                statement = statement.where(IpamAssignment.cancelled_at.is_not(None))
            if assignment_kind is not None:
                statement = statement.where(IpamAssignment.assignment_kind == assignment_kind)
            if search:
                pattern = f"%{search.strip()}%"
                statement = statement.where(
                    or_(
                        IpamCustomer.name.ilike(pattern),
                        IpamCustomer.code.ilike(pattern),
                        IpamAssignment.order_reference.ilike(pattern),
                        IpamPrefix.name.ilike(pattern),
                        cast(IpamPrefix.cidr, String).ilike(pattern),
                    )
                )
            if start_date_from is not None:
                statement = statement.where(IpamAssignment.start_date >= start_date_from)
            if start_date_to is not None:
                statement = statement.where(IpamAssignment.start_date <= start_date_to)
            if end_date_from is not None:
                statement = statement.where(IpamAssignment.end_date >= end_date_from)
            if end_date_to is not None:
                statement = statement.where(IpamAssignment.end_date <= end_date_to)
            rows = (
                await session.execute(
                    statement.order_by(
                        IpamAssignment.start_date.desc(),
                        IpamAssignment.id.desc(),
                    )
                )
            ).all()
            return [_assignment_read(assignment, customer) for assignment, customer in rows]

    async def assign_prefix(
        self,
        prefix_id: int,
        payload: IpamAssignmentWrite,
        *,
        actor: str,
    ) -> IpamAssignmentRead:
        async with session_scope(self._session_factory) as session:
            prefix = await _locked_prefix(session, prefix_id)
            if prefix.status == "quarantine":
                raise IpamConflictError("A quarantined prefix cannot be assigned")
            if prefix.released_at is not None:
                raise IpamConflictError("A retired prefix cannot be assigned")
            customer = await session.get(IpamCustomer, payload.customer_id)
            if customer is None or not customer.active:
                raise IpamNotFoundError("active customer does not exist")
            if (
                payload.target_id is not None
                and await session.get(Target, payload.target_id) is None
            ):
                raise IpamNotFoundError("monitoring target does not exist")
            current = await session.scalar(
                select(IpamAssignment.id)
                .where(
                    IpamAssignment.prefix_id == prefix.id,
                    IpamAssignment.end_date.is_(None),
                    IpamAssignment.cancelled_at.is_(None),
                )
                .limit(1)
            )
            if current is not None:
                raise IpamConflictError("This prefix already has an active customer assignment")
            has_children = await session.scalar(
                select(IpamPrefix.id)
                .where(
                    IpamPrefix.parent_id == prefix.id,
                    IpamPrefix.released_at.is_(None),
                )
                .limit(1)
            )
            if has_children is not None and payload.assignment_kind != "sub-allocation":
                raise IpamConflictError(
                    "A prefix with child subnets must be assigned as a sub-allocation"
                )
            before = _prefix_snapshot(prefix)
            assignment = IpamAssignment(
                prefix_id=prefix.id,
                customer_id=customer.id,
                target_id=payload.target_id,
                assignment_kind=payload.assignment_kind,
                order_reference=payload.order_reference,
                start_date=payload.start_date,
                notes=payload.notes,
                created_by=actor[:100],
            )
            session.add(assignment)
            prefix.status = "active"
            prefix.kind = payload.assignment_kind
            prefix.customer_name = customer.name
            prefix.updated_at = datetime.now(UTC)
            await _flush(session, "This prefix was assigned concurrently")
            await session.refresh(assignment)
            _record_audit_event(
                session,
                action="prefix.assigned",
                object_type="assignment",
                object_id=assignment.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                actor=actor,
                before=before,
                after={
                    "customer_id": customer.id,
                    "customer_name": customer.name,
                    "target_id": assignment.target_id,
                    "order_reference": assignment.order_reference,
                    "start_date": assignment.start_date.isoformat(),
                    "assignment_kind": assignment.assignment_kind,
                },
            )
            return _assignment_read(assignment, customer)

    async def release_prefix(
        self,
        prefix_id: int,
        payload: IpamReleaseWrite,
        *,
        actor: str,
    ) -> IpamPrefixRead:
        async with session_scope(self._session_factory) as session:
            prefix = await _locked_prefix(session, prefix_id)
            if prefix.released_at is not None:
                raise IpamConflictError("Prefix is already retired")
            children = await session.scalar(
                select(IpamPrefix.id)
                .where(
                    IpamPrefix.parent_id == prefix.id,
                    IpamPrefix.released_at.is_(None),
                )
                .limit(1)
            )
            if children is not None:
                raise IpamConflictError(
                    "Release or move child prefixes before releasing this prefix"
                )
            assignment = await session.scalar(
                select(IpamAssignment)
                .where(
                    IpamAssignment.prefix_id == prefix.id,
                    IpamAssignment.end_date.is_(None),
                    IpamAssignment.cancelled_at.is_(None),
                )
                .with_for_update()
            )
            if assignment is not None:
                if payload.end_date < assignment.start_date:
                    raise IpamInvalidError("Release date cannot be earlier than assignment start")
                assignment.end_date = payload.end_date
            elif prefix.status != "reserved":
                raise IpamConflictError("Only an assigned or reserved prefix can be released")
            before = _prefix_snapshot(prefix)
            settings_row = await session.get(Setting, IPAM_MONITORING_SETTINGS_KEY)
            monitoring_settings = _monitoring_settings(
                settings_row.value if settings_row is not None else None
            )
            quarantine_days = monitoring_settings.quarantine_days
            prefix.status = "quarantine"
            prefix.quarantine_until = payload.end_date + timedelta(days=quarantine_days)
            prefix.updated_at = datetime.now(UTC)
            _record_audit_event(
                session,
                action="prefix.released",
                object_type="prefix",
                object_id=prefix.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                actor=actor,
                before=before,
                after={
                    **_prefix_snapshot(prefix),
                    "quarantine_days": quarantine_days,
                },
            )
            return _prefix_read(prefix)

    async def split_prefix(
        self,
        parent_id: int,
        payload: IpamSplitWrite,
        *,
        actor: str,
        dry_run: bool,
    ) -> list[IpamPrefixRead] | IpamOperationPreview:
        async with session_scope(self._session_factory) as session:
            await self._advance_quarantines(session, actor="system")
            parent = await _locked_prefix(session, parent_id)
            if parent.released_at is not None:
                raise IpamConflictError("A retired prefix cannot be split")
            if parent.status == "quarantine":
                raise IpamConflictError("A quarantined prefix cannot be split")
            parent_network = _network(parent.cidr)
            if not parent_network.prefixlen < payload.new_prefix <= parent_network.max_prefixlen:
                raise IpamInvalidError("Split prefix length must be longer than the parent")
            children = list(
                (
                    await session.execute(
                        select(IpamPrefix).where(
                            IpamPrefix.parent_id == parent.id,
                            IpamPrefix.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            planned: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
            occupied: list[IpamPrefix | ipaddress.IPv4Network | ipaddress.IPv6Network] = [
                *children,
                *await _parent_address_networks(session, parent),
            ]
            for _ in range(payload.count):
                candidate = _best_fit_subnet(parent_network, payload.new_prefix, occupied)
                if candidate is None:
                    raise IpamConflictError(
                        f"Only {len(planned)} of {payload.count} requested subnets fit"
                    )
                planned.append(candidate)
                occupied.append(_prefix_for_network(candidate))
            if dry_run:
                return IpamOperationPreview(
                    operation="split",
                    preview=True,
                    parent_prefix_id=parent.id,
                    cidrs=[str(network) for network in planned],
                )
            now = datetime.now(UTC)
            rows = [
                IpamPrefix(
                    cidr=str(network),
                    name=_split_prefix_name(payload.name_prefix, payload.count, index),
                    status="active",
                    source="internal",
                    parent_id=parent.id,
                    vrf=parent.vrf,
                    tags=[],
                    kind="pool",
                    created_at=now,
                    updated_at=now,
                )
                for index, network in enumerate(planned, start=1)
            ]
            session.add_all(rows)
            await _flush(session, "Split conflicted with an existing child prefix")
            for row in rows:
                await session.refresh(row)
                _record_audit_event(
                    session,
                    action="prefix.split",
                    object_type="prefix",
                    object_id=row.id,
                    prefix_id=row.id,
                    cidr=row.cidr,
                    actor=actor,
                    after=_prefix_snapshot(row),
                    detail={"parent_prefix_id": parent.id, "parent_cidr": parent.cidr},
                )
            return [_prefix_read(row) for row in rows]

    async def merge_prefixes(
        self,
        payload: IpamMergeWrite,
        *,
        actor: str,
        dry_run: bool,
    ) -> IpamPrefixRead | IpamOperationPreview:
        if len(set(payload.prefix_ids)) != len(payload.prefix_ids):
            raise IpamInvalidError("A prefix can be selected only once")
        async with session_scope(self._session_factory) as session:
            rows = list(
                (
                    await session.execute(
                        select(IpamPrefix)
                        .where(
                            IpamPrefix.id.in_(payload.prefix_ids),
                            IpamPrefix.released_at.is_(None),
                        )
                        .order_by(IpamPrefix.id)
                    )
                ).scalars()
            )
            if len(rows) != len(payload.prefix_ids):
                raise IpamNotFoundError("One or more selected prefixes do not exist")
            for prefix in rows:
                await _lock_prefix(session, prefix.id)
            vrfs = {row.vrf for row in rows}
            parents = {row.parent_id for row in rows}
            kinds = {row.kind for row in rows}
            sources = {(row.source, row.source_reference) for row in rows}
            legacy_customers = {row.customer_name for row in rows}
            if (
                len(vrfs) != 1
                or len(parents) != 1
                or len(kinds) != 1
                or len(sources) != 1
                or len(legacy_customers) != 1
            ):
                raise IpamInvalidError(
                    "Merged prefixes must share the same parent, VRF, kind, customer, and source"
                )
            if len({row.status for row in rows}) != 1:
                raise IpamInvalidError("Merged prefixes must have the same lifecycle status")
            vrf = next(iter(vrfs))
            await _lock_vrf(session, vrf)
            if any(row.status in {"quarantine", "released"} for row in rows):
                raise IpamConflictError("Quarantined or retired prefixes cannot be merged")
            children = await session.scalar(
                select(IpamPrefix.id)
                .where(
                    IpamPrefix.parent_id.in_(payload.prefix_ids),
                    IpamPrefix.released_at.is_(None),
                )
                .limit(1)
            )
            if children is not None:
                raise IpamConflictError("Retire or move child prefixes before merging")
            networks = [_network(row.cidr) for row in rows]
            try:
                merged = _collapse_networks(networks)
            except ValueError as error:
                raise IpamInvalidError(
                    "IPv4 and IPv6 prefixes cannot be merged together"
                ) from error
            if len(merged) != 1 or merged[0].num_addresses != sum(
                network.num_addresses for network in networks
            ):
                raise IpamInvalidError(
                    "Prefixes must be aligned adjacent blocks with no gaps or overlap"
                )
            network = merged[0]
            parent_id = rows[0].parent_id
            parent = await session.get(IpamPrefix, parent_id) if parent_id is not None else None
            if parent is not None and not _strictly_contains(_network(parent.cidr), network):
                raise IpamConflictError("The merged prefix would extend outside its parent")
            _validate_no_sibling_overlap(
                network,
                rows[0].vrf,
                rows[0].parent_id,
                [
                    existing
                    for existing in (
                        await session.execute(
                            select(IpamPrefix).where(
                                IpamPrefix.vrf == vrf,
                                IpamPrefix.released_at.is_(None),
                            )
                        )
                    ).scalars()
                    if existing.id not in payload.prefix_ids
                ],
            )
            current_assignments = (
                (
                    await session.execute(
                        select(IpamAssignment)
                        .where(
                            IpamAssignment.prefix_id.in_(payload.prefix_ids),
                            IpamAssignment.end_date.is_(None),
                            IpamAssignment.cancelled_at.is_(None),
                        )
                        .with_for_update()
                    )
                )
                .scalars()
                .all()
            )
            if current_assignments and len(current_assignments) != len(rows):
                raise IpamConflictError(
                    "All merged prefixes must be assigned to the same customer or all be free"
                )
            current_customer_ids = {row.customer_id for row in current_assignments}
            assignment_kinds = {row.assignment_kind for row in current_assignments}
            if len(current_customer_ids) > 1 or len(assignment_kinds) > 1:
                raise IpamConflictError(
                    "Merged prefixes must have the same current customer and assignment kind"
                )
            if any(item.start_date > date.today() for item in current_assignments):
                raise IpamConflictError("Future-dated assignments cannot be merged")
            registry_rows = list(
                (
                    await session.execute(
                        select(IpamRegistryBlock).where(
                            IpamRegistryBlock.prefix_id.in_(payload.prefix_ids)
                        )
                    )
                ).scalars()
            )
            registry_values = {
                tuple(
                    sorted(
                        (key, value)
                        for key, value in _registry_snapshot(registry).items()
                        if key != "prefix_id"
                    )
                )
                for registry in registry_rows
            }
            if registry_rows and (len(registry_rows) != len(rows) or len(registry_values) != 1):
                raise IpamConflictError(
                    "Registry blocks with different or incomplete source details cannot be merged"
                )
            if dry_run:
                return IpamOperationPreview(
                    operation="merge",
                    preview=True,
                    parent_prefix_id=parent_id,
                    prefix_ids=payload.prefix_ids,
                    cidrs=[str(network)],
                )
            originals = [_prefix_snapshot(row) for row in rows]
            base = rows[0]
            now = datetime.now(UTC)
            merged_prefix = IpamPrefix(
                cidr=str(network),
                name=payload.name.strip(),
                status=base.status,
                source=base.source,
                source_reference=base.source_reference,
                allocation_date=min(
                    (row.allocation_date for row in rows if row.allocation_date is not None),
                    default=None,
                ),
                parent_id=parent_id,
                site_id=base.site_id,
                vrf=vrf,
                vlan=base.vlan,
                description=base.description,
                tags=[],
                kind=base.kind,
                customer_name=base.customer_name,
                created_at=now,
                updated_at=now,
            )
            session.add(merged_prefix)
            await _flush(session, "The merged prefix conflicts with existing address space")
            await session.refresh(merged_prefix)
            if registry_rows:
                registry = registry_rows[0]
                session.add(
                    IpamRegistryBlock(
                        prefix_id=merged_prefix.id,
                        source_type=registry.source_type,
                        provider=registry.provider,
                        contract_reference=registry.contract_reference,
                        netname=registry.netname,
                        date_received=registry.date_received,
                        return_date=registry.return_date,
                        notes=registry.notes,
                    )
                )
            reservation_rows = list(
                (
                    await session.execute(
                        select(IpReservation).where(
                            IpReservation.prefix_id.in_(payload.prefix_ids),
                            IpReservation.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            for reservation in reservation_rows:
                reservation.subnet = merged_prefix.cidr
                reservation.prefix_id = merged_prefix.id
                reservation.vrf = merged_prefix.vrf
            for prefix, before in zip(rows, originals, strict=True):
                prefix.status = "released"
                prefix.released_at = now
                prefix.updated_at = now
                _record_audit_event(
                    session,
                    action="prefix.merged",
                    object_type="prefix",
                    object_id=prefix.id,
                    prefix_id=prefix.id,
                    cidr=prefix.cidr,
                    actor=actor,
                    before=before,
                    after={
                        "merged_into_prefix_id": merged_prefix.id,
                        "released_at": now.isoformat(),
                    },
                )
            if current_assignments:
                customer = await session.get(IpamCustomer, current_assignments[0].customer_id)
                if customer is None:
                    raise IpamConflictError("The assigned customer no longer exists")
                for assignment in current_assignments:
                    assignment.end_date = date.today()
                new_assignment = IpamAssignment(
                    prefix_id=merged_prefix.id,
                    customer_id=customer.id,
                    assignment_kind=current_assignments[0].assignment_kind,
                    start_date=date.today(),
                    created_by=actor[:100],
                )
                session.add(new_assignment)
                merged_prefix.customer_name = customer.name
            _record_audit_event(
                session,
                action="prefix.merge_created",
                object_type="prefix",
                object_id=merged_prefix.id,
                prefix_id=merged_prefix.id,
                cidr=merged_prefix.cidr,
                actor=actor,
                after=_prefix_snapshot(merged_prefix),
                detail={"merged_prefix_ids": payload.prefix_ids},
            )
            await _flush(session, "Could not commit the prefix merge")
            return _prefix_read(merged_prefix)

    async def resize_prefix(
        self,
        prefix_id: int,
        payload: IpamResizeWrite,
        *,
        actor: str,
        dry_run: bool,
    ) -> IpamPrefixRead | IpamOperationPreview:
        async with session_scope(self._session_factory) as session:
            prefix = await _locked_prefix(session, prefix_id)
            if prefix.released_at is not None:
                raise IpamConflictError("Retired prefixes cannot be resized")
            old_network = _network(prefix.cidr)
            if payload.new_prefix > old_network.max_prefixlen:
                raise IpamInvalidError("Prefix length is outside the address family")
            if payload.new_prefix < old_network.prefixlen:
                try:
                    new_network = old_network.supernet(new_prefix=payload.new_prefix)
                except ValueError as error:
                    raise IpamInvalidError("Prefix cannot be expanded to that size") from error
            elif payload.new_prefix > old_network.prefixlen:
                new_network = ipaddress.ip_network(
                    (old_network.network_address, payload.new_prefix), strict=False
                )
            else:
                new_network = old_network
            if new_network == old_network:
                return (
                    IpamOperationPreview(
                        operation="resize",
                        preview=dry_run,
                        prefix_ids=[prefix.id],
                        cidrs=[str(old_network)],
                    )
                    if dry_run
                    else _prefix_read(prefix)
                )
            children = list(
                (
                    await session.execute(
                        select(IpamPrefix).where(
                            IpamPrefix.parent_id == prefix.id,
                            IpamPrefix.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            if any(not _strictly_contains(new_network, _network(child.cidr)) for child in children):
                raise IpamConflictError("Resized prefix must continue to contain every child")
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
                            IpReservation.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            if any(_ip_address(row.address) not in new_network for row in reservations):
                raise IpamConflictError(
                    "Resized prefix must continue to contain recorded addresses"
                )
            await self._validate_hierarchy(
                session,
                new_network,
                prefix.parent_id,
                prefix.vrf,
                exclude_id=prefix.id,
                exclude_reservation_ids={reservation.id for reservation in reservations},
            )
            if dry_run:
                return IpamOperationPreview(
                    operation="resize",
                    preview=True,
                    parent_prefix_id=prefix.parent_id,
                    prefix_ids=[prefix.id],
                    cidrs=[str(new_network)],
                )
            before = _prefix_snapshot(prefix)
            prefix.cidr = str(new_network)
            prefix.updated_at = datetime.now(UTC)
            for reservation in reservations:
                reservation.subnet = prefix.cidr
            await _flush(session, "Resized prefix overlaps another managed prefix")
            _record_audit_event(
                session,
                action="prefix.resized",
                object_type="prefix",
                object_id=prefix.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                actor=actor,
                before=before,
                after=_prefix_snapshot(prefix),
            )
            return _prefix_read(prefix)

    async def summarize_routes(self, payload: IpamRouteSummaryWrite) -> IpamRouteSummaryRead:
        if len(set(payload.prefix_ids)) != len(payload.prefix_ids):
            raise IpamInvalidError("A prefix can be selected only once")
        async with session_scope(self._session_factory) as session:
            rows = list(
                (
                    await session.execute(
                        select(IpamPrefix).where(
                            IpamPrefix.id.in_(payload.prefix_ids),
                            IpamPrefix.released_at.is_(None),
                        )
                    )
                ).scalars()
            )
            if len(rows) != len(payload.prefix_ids):
                raise IpamNotFoundError("One or more selected prefixes do not exist")
            networks = [_network(row.cidr) for row in rows]
            try:
                routes = _collapse_networks(networks)
            except ValueError as error:
                raise IpamInvalidError(
                    "A route summary cannot mix IPv4 and IPv6 prefixes"
                ) from error
            return IpamRouteSummaryRead(
                selected_prefixes=len(rows),
                routes=[str(network) for network in routes],
            )

    async def block_reports(self) -> list[IpamBlockReportRead]:
        async with session_scope(self._session_factory) as session:
            await self._advance_quarantines(session, actor="system")
            prefixes = list(
                (
                    await session.execute(
                        select(IpamPrefix).where(IpamPrefix.released_at.is_(None))
                    )
                ).scalars()
            )
            children: dict[int | None, list[IpamPrefix]] = {}
            for prefix in prefixes:
                children.setdefault(prefix.parent_id, []).append(prefix)
            roots = sorted(children.get(None, []), key=lambda prefix: prefix.cidr)
            registry_rows = list((await session.execute(select(IpamRegistryBlock))).scalars())
            registry_by_prefix = {row.prefix_id: row for row in registry_rows}
            current_assignments = list(
                (
                    await session.execute(
                        select(IpamAssignment, IpamCustomer)
                        .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                        .where(
                            IpamAssignment.end_date.is_(None),
                            IpamAssignment.cancelled_at.is_(None),
                        )
                    )
                ).all()
            )
            all_assignments = list(
                (
                    await session.execute(
                        select(IpamAssignment, IpamCustomer).join(
                            IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id
                        )
                    )
                ).all()
            )
            address_records = list(
                (
                    await session.execute(
                        select(IpReservation).where(IpReservation.released_at.is_(None))
                    )
                ).scalars()
            )
            address_records_by_prefix: dict[int, list[IpReservation]] = {}
            unlinked_address_records: dict[tuple[str, str], list[IpReservation]] = {}
            for record in address_records:
                if record.prefix_id is not None:
                    address_records_by_prefix.setdefault(record.prefix_id, []).append(record)
                else:
                    unlinked_address_records.setdefault((record.vrf, record.subnet), []).append(
                        record
                    )
            assignments_by_prefix: dict[int, list[IpamAssignmentRead]] = {}
            for assignment, customer in all_assignments:
                assignments_by_prefix.setdefault(assignment.prefix_id, []).append(
                    _assignment_read(assignment, customer)
                )
            current_by_prefix = {
                assignment.prefix_id: assignment for assignment, _customer in current_assignments
            }
            reports: list[IpamBlockReportRead] = []
            for root in roots:
                descendants: list[IpamPrefix] = []
                pending = list(children.get(root.id, []))
                while pending:
                    child = pending.pop()
                    descendants.append(child)
                    pending.extend(children.get(child.id, []))
                direct_children = children.get(root.id, [])
                root_network = _network(root.cidr)
                total = root_network.num_addresses
                scope_ids = {root.id, *(child.id for child in descendants)}
                assigned_networks = [
                    _network(prefix.cidr)
                    for prefix in prefixes
                    if prefix.id in scope_ids and prefix.id in current_by_prefix
                ]
                reserved_networks = [
                    _network(prefix.cidr)
                    for prefix in [root, *descendants]
                    if prefix.status in {"reserved", "quarantine"}
                ]
                scoped_address_records = [
                    record
                    for prefix in [root, *descendants]
                    for record in (
                        *address_records_by_prefix.get(prefix.id, []),
                        *unlinked_address_records.get((root.vrf, prefix.cidr), []),
                    )
                ]
                assigned, reserved, host_networks = _block_address_usage_counts(
                    root_network,
                    assigned_networks,
                    reserved_networks,
                    scoped_address_records,
                )
                child_counts: dict[str, int] = {}
                for child in descendants:
                    prefixlen = _network(child.cidr).prefixlen
                    key = f"/{prefixlen}"
                    child_counts[key] = child_counts.get(key, 0) + 1
                recipients = [
                    assignment
                    for child in [root, *descendants]
                    for assignment in assignments_by_prefix.get(child.id, [])
                ]
                source = registry_by_prefix.get(root.id)
                largest_free = (
                    None
                    if root.status in {"reserved", "quarantine"} or root.id in current_by_prefix
                    else _largest_free_prefix(
                        root_network,
                        [*direct_children, *host_networks],
                    )
                )
                reports.append(
                    IpamBlockReportRead(
                        prefix_id=root.id,
                        cidr=root.cidr,
                        name=root.name,
                        source_type=source.source_type if source else None,
                        provider=source.provider if source else None,
                        total_addresses=str(total),
                        used_addresses=str(assigned),
                        reserved_addresses=str(reserved),
                        free_addresses=str(max(total - assigned - reserved, 0)),
                        largest_free_prefix=largest_free,
                        child_counts_by_prefix=child_counts,
                        recipients=sorted(
                            recipients,
                            key=lambda assignment: (assignment.start_date, assignment.id),
                            reverse=True,
                        ),
                    )
                )
            return reports

    async def customer_reports(self) -> list[dict[str, object]]:
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(IpamAssignment, IpamCustomer, IpamPrefix)
                    .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                    .join(IpamPrefix, IpamPrefix.id == IpamAssignment.prefix_id)
                    .order_by(IpamCustomer.name, IpamAssignment.start_date.desc())
                )
            ).all()
            result: dict[int, dict[str, Any]] = {}
            for assignment, customer, prefix in rows:
                entry = result.setdefault(
                    customer.id,
                    {
                        "customer_id": customer.id,
                        "customer_name": customer.name,
                        "customer_code": customer.code,
                        "active": customer.active,
                        "current_prefixes": [],
                        "assignment_history": [],
                    },
                )
                item = {
                    "prefix_id": prefix.id,
                    "cidr": prefix.cidr,
                    "prefix_name": prefix.name,
                    "order_reference": assignment.order_reference,
                    "start_date": assignment.start_date.isoformat(),
                    "end_date": assignment.end_date.isoformat() if assignment.end_date else None,
                    "cancelled_at": (
                        assignment.cancelled_at.isoformat() if assignment.cancelled_at else None
                    ),
                    "status": (
                        "cancelled"
                        if assignment.cancelled_at
                        else "released"
                        if assignment.end_date
                        else "active"
                    ),
                    "assignment_kind": assignment.assignment_kind,
                    "created_by": assignment.created_by,
                }
                entry["assignment_history"].append(item)
                if assignment.end_date is None and assignment.cancelled_at is None:
                    entry["current_prefixes"].append(item)
            return list(result.values())

    async def provider_reports(self) -> list[dict[str, object]]:
        async with session_scope(self._session_factory) as session:
            rows = (
                await session.execute(
                    select(IpamRegistryBlock, IpamPrefix)
                    .join(IpamPrefix, IpamPrefix.id == IpamRegistryBlock.prefix_id)
                    .where(IpamPrefix.released_at.is_(None))
                    .order_by(IpamRegistryBlock.provider, IpamPrefix.cidr)
                )
            ).all()
            assignments = (
                await session.execute(
                    select(IpamAssignment, IpamCustomer)
                    .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                    .order_by(IpamAssignment.start_date.desc())
                )
            ).all()
            history_by_prefix: dict[int, list[IpamAssignmentRead]] = {}
            for assignment, customer in assignments:
                history_by_prefix.setdefault(assignment.prefix_id, []).append(
                    _assignment_read(assignment, customer)
                )
            return [
                {
                    "prefix_id": prefix.id,
                    "cidr": prefix.cidr,
                    "name": prefix.name,
                    "source_type": block.source_type,
                    "provider": block.provider,
                    "contract_reference": block.contract_reference,
                    "date_received": (
                        block.date_received.isoformat() if block.date_received else None
                    ),
                    "return_date": block.return_date.isoformat() if block.return_date else None,
                    "customer_name": prefix.customer_name,
                    "assignment_history": [
                        assignment.model_dump(mode="json")
                        for assignment in history_by_prefix.get(prefix.id, [])
                    ],
                    "renumbering_required": block.return_date is not None
                    and block.return_date <= date.today(),
                }
                for block, prefix in rows
            ]

    async def report_data(self, report_name: str) -> list[dict[str, object]]:
        if report_name == "blocks":
            reports = await self.block_reports()
            return [
                {
                    "prefix_id": report.prefix_id,
                    "cidr": report.cidr,
                    "name": report.name,
                    "source_type": report.source_type,
                    "provider": report.provider,
                    "total_addresses": report.total_addresses,
                    "used_addresses": report.used_addresses,
                    "reserved_addresses": report.reserved_addresses,
                    "free_addresses": report.free_addresses,
                    "largest_free_prefix": report.largest_free_prefix,
                    "subnets_by_prefix": report.child_counts_by_prefix,
                    "recipients": [
                        f"{assignment.customer_name} {assignment.start_date.isoformat()}-"
                        f"{assignment.end_date.isoformat() if assignment.end_date else 'current'}"
                        for assignment in report.recipients
                    ],
                }
                for report in reports
            ]
        if report_name == "customers":
            return await self.customer_reports()
        if report_name == "providers":
            return await self.provider_reports()
        if report_name == "return-obligations":
            return [
                row
                for row in await self.provider_reports()
                if row["source_type"] == "upstream" and row["return_date"] is not None
            ]
        raise IpamInvalidError("Unknown IPAM report")

    async def export_report(self, report_name: str, file_format: str) -> tuple[bytes, str]:
        if file_format != "pdf":
            raise IpamInvalidError("Report format must be PDF")
        rows = await self.report_data(report_name)
        return _render_ipam_pdf(report_name, rows), "application/pdf"

    async def search_address(self, address: str) -> IpamSearchRead:
        parsed = _ip_address(address)
        async with session_scope(self._session_factory) as session:
            row = await session.scalar(
                select(IpamPrefix)
                .where(
                    IpamPrefix.released_at.is_(None),
                    IpamPrefix.cidr.op(">>=")(bindparam("address", str(parsed), type_=INET)),
                )
                .order_by(func.masklen(IpamPrefix.cidr).desc())
                .limit(1)
            )
            if row is None:
                raise IpamNotFoundError("address is not in a managed prefix")
            assignments = (
                await session.execute(
                    select(IpamAssignment, IpamCustomer)
                    .join(IpamCustomer, IpamCustomer.id == IpamAssignment.customer_id)
                    .where(IpamAssignment.prefix_id == row.id)
                    .order_by(IpamAssignment.start_date.desc(), IpamAssignment.id.desc())
                )
            ).all()
            history = [
                _assignment_read(assignment, customer) for assignment, customer in assignments
            ]
            return IpamSearchRead(
                address=str(parsed),
                prefix=_prefix_read(row),
                current_assignment=next(
                    (
                        item
                        for item in history
                        if item.end_date is None and item.cancelled_at is None
                    ),
                    None,
                ),
                assignment_history=history,
            )

    async def _advance_quarantines(self, session: AsyncSession, *, actor: str) -> None:
        today = date.today()
        expired = list(
            (
                await session.execute(
                    select(IpamPrefix)
                    .where(
                        IpamPrefix.status == "quarantine",
                        IpamPrefix.quarantine_until <= today,
                        IpamPrefix.released_at.is_(None),
                    )
                    .order_by(IpamPrefix.vrf, IpamPrefix.id)
                )
            ).scalars()
        )
        for prefix in expired:
            await _lock_vrf(session, prefix.vrf)
            now = datetime.now(UTC)
            await _release_prefix_reservations(
                session,
                prefix,
                actor=actor,
                released_at=now,
            )
            await session.flush()
            before = _prefix_snapshot(prefix)
            prefix.status = "released"
            prefix.released_at = now
            prefix.updated_at = prefix.released_at
            _record_audit_event(
                session,
                action="prefix.quarantine_expired",
                object_type="prefix",
                object_id=prefix.id,
                prefix_id=prefix.id,
                cidr=prefix.cidr,
                actor=actor,
                before=before,
                after=_prefix_snapshot(prefix),
            )

    async def _validate_hierarchy(
        self,
        session: AsyncSession,
        network: ipaddress.IPv4Network | ipaddress.IPv6Network,
        parent_id: int | None,
        vrf: str,
        *,
        exclude_id: int | None = None,
        exclude_reservation_ids: set[int] | None = None,
    ) -> IpamPrefix | None:
        parent = await session.get(IpamPrefix, parent_id) if parent_id is not None else None
        if parent_id is not None and parent is None:
            raise IpamNotFoundError("parent prefix does not exist")
        if parent is not None and parent.released_at is not None:
            raise IpamConflictError("A retired prefix cannot contain new child prefixes")
        if parent is not None and parent.status == "quarantine":
            raise IpamConflictError("A quarantined prefix cannot contain new child prefixes")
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
                        IpamPrefix.released_at.is_(None),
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
        excluded_prefix_ids = set(descendants)
        if exclude_id is not None:
            excluded_prefix_ids.add(exclude_id)
        address_query = select(IpReservation.id).where(
            IpReservation.vrf == vrf,
            IpReservation.released_at.is_(None),
            IpReservation.address.cast(INET).op("<<=")(
                bindparam("network", str(network), type_=CIDR)
            ),
        )
        if excluded_prefix_ids:
            address_query = address_query.where(
                or_(
                    IpReservation.prefix_id.is_(None),
                    IpReservation.prefix_id.not_in(excluded_prefix_ids),
                )
            )
        if exclude_reservation_ids:
            address_query = address_query.where(IpReservation.id.not_in(exclude_reservation_ids))
        if await session.scalar(address_query.limit(1)) is not None:
            raise IpamConflictError(f"{network} contains an address already recorded in VRF {vrf}")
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


async def _release_prefix_reservations(
    session: AsyncSession,
    prefix: IpamPrefix,
    *,
    actor: str,
    released_at: datetime,
) -> None:
    reservations = list(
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
                    ),
                    IpReservation.released_at.is_(None),
                )
                .with_for_update()
            )
        ).scalars()
    )
    for reservation in reservations:
        before = _reservation_snapshot(reservation)
        reservation.released_at = released_at
        reservation.updated_at = released_at
        _record_audit_event(
            session,
            action="address.released",
            object_type="address",
            object_id=reservation.id,
            prefix_id=prefix.id,
            cidr=prefix.cidr,
            address=reservation.address,
            actor=actor,
            before=before,
            after=_reservation_snapshot(reservation),
            detail={"reason": "prefix_quarantine_expired"},
        )


def _prefix_snapshot(row: IpamPrefix) -> dict[str, object]:
    return {
        "cidr": row.cidr,
        "name": row.name,
        "status": row.status,
        "kind": row.kind,
        "source": row.source,
        "source_reference": row.source_reference,
        "allocation_date": row.allocation_date.isoformat() if row.allocation_date else None,
        "expiry_date": row.expiry_date.isoformat() if row.expiry_date else None,
        "customer_name": row.customer_name,
        "released_at": row.released_at.isoformat() if row.released_at else None,
        "quarantine_until": row.quarantine_until.isoformat() if row.quarantine_until else None,
        "import_batch_id": row.import_batch_id,
        "parent_id": row.parent_id,
        "site_id": row.site_id,
        "vrf": row.vrf,
        "vlan": row.vlan,
        "description": row.description,
        "tags": row.tags,
    }


def _customer_snapshot(row: IpamCustomer) -> dict[str, object]:
    return {
        "name": row.name,
        "code": row.code,
        "primary_contact": row.primary_contact,
        "email": row.email,
        "abuse_email": row.abuse_email,
        "phone": row.phone,
        "notes": row.notes,
        "active": row.active,
    }


def _customer_read(row: IpamCustomer) -> IpamCustomerRead:
    return IpamCustomerRead(
        id=row.id,
        name=row.name,
        code=row.code,
        primary_contact=row.primary_contact,
        email=row.email,
        abuse_email=row.abuse_email,
        phone=row.phone,
        notes=row.notes,
        active=row.active,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _registry_snapshot(row: IpamRegistryBlock) -> dict[str, object]:
    return {
        "prefix_id": row.prefix_id,
        "source_type": row.source_type,
        "provider": row.provider,
        "contract_reference": row.contract_reference,
        "netname": row.netname,
        "date_received": row.date_received.isoformat() if row.date_received else None,
        "return_date": row.return_date.isoformat() if row.return_date else None,
        "notes": row.notes,
    }


def _registry_block_read(block: IpamRegistryBlock, prefix: IpamPrefix) -> IpamRegistryBlockRead:
    return IpamRegistryBlockRead(
        id=block.id,
        prefix_id=prefix.id,
        cidr=prefix.cidr,
        prefix_name=prefix.name,
        source_type=block.source_type,
        provider=block.provider,
        contract_reference=block.contract_reference,
        netname=block.netname,
        date_received=block.date_received,
        return_date=block.return_date,
        notes=block.notes,
        created_at=block.created_at,
        updated_at=block.updated_at,
    )


def _normalize_import_row(
    row_number: int,
    row: dict[str, str],
    columns: dict[str, str],
    header_by_name: dict[str, str],
) -> dict[str, Any]:
    def value(field: str) -> str:
        mapped = columns.get(field)
        if not mapped:
            return ""
        header = header_by_name.get(mapped.strip().casefold())
        return row.get(header, "").strip() if header else ""

    errors: list[str] = []
    raw_cidr = value("cidr")
    try:
        network = _network(raw_cidr)
        cidr = str(network)
    except IpamInvalidError:
        cidr = None
        errors.append("CIDR is missing or invalid")
    vrf = value("vrf") or "default"
    if len(vrf) > 100:
        errors.append("VRF is longer than 100 characters")
    source_type: str | None = value("source_type").casefold() or None
    if source_type not in {None, "apnic", "upstream", "other"}:
        errors.append("source_type must be apnic, upstream, or other")
    source_value = value("source").casefold()
    if source_value in {"apnic", "rir"}:
        source = "rir"
        source_type = source_type or "apnic"
    elif source_value in {"upstream", "isp"}:
        source = "isp"
        source_type = source_type or "upstream"
    elif source_value in {"internal", "other"}:
        source = source_value
    elif source_value:
        source = "internal"
        errors.append("source must be apnic, upstream, rir, isp, internal, or other")
    else:
        source = (
            "rir" if source_type == "apnic" else "isp" if source_type == "upstream" else "internal"
        )
    status_value = value("status").casefold() or "active"
    if status_value not in {"active", "reserved", "quarantine"}:
        errors.append("status must be active, reserved, or quarantine")
        status_value = "active"
    kind_value = value("kind").casefold() or ("registry" if source_type else "pool")
    allowed_kinds = {
        "registry",
        "pool",
        "sub-allocation",
        "assignment",
        "infrastructure",
        "reserved",
    }
    if kind_value not in allowed_kinds:
        errors.append("kind is not a supported prefix kind")
        kind_value = "pool"
    if status_value == "quarantine" and not value("quarantine_until"):
        errors.append("Quarantined prefixes require quarantine_until")
    parsed_dates: dict[str, date | None] = {}
    for field in (
        "allocation_date",
        "expiry_date",
        "quarantine_until",
        "date_received",
        "return_date",
        "start_date",
        "end_date",
    ):
        try:
            parsed_dates[field] = _import_date(value(field))
        except IpamInvalidError as error:
            errors.append(f"{field}: {error}")
            parsed_dates[field] = None
    if (
        parsed_dates["allocation_date"]
        and parsed_dates["expiry_date"]
        and parsed_dates["expiry_date"] < parsed_dates["allocation_date"]
    ):
        errors.append("expiry_date precedes allocation_date")
    if (
        parsed_dates["date_received"]
        and parsed_dates["return_date"]
        and parsed_dates["return_date"] < parsed_dates["date_received"]
    ):
        errors.append("return_date precedes date_received")
    parent_cidr: str | None = value("parent_cidr") or None
    if parent_cidr:
        try:
            parent_cidr = str(_network(parent_cidr))
        except IpamInvalidError:
            errors.append("parent_cidr is invalid")
            parent_cidr = None
    customer_name = value("customer")
    assignment_kind = value("assignment_kind").casefold() or (
        "sub-allocation" if kind_value == "sub-allocation" else "assignment"
    )
    if assignment_kind not in {"assignment", "sub-allocation"}:
        errors.append("assignment_kind must be assignment or sub-allocation")
        assignment_kind = "assignment"
    if customer_name and parsed_dates["start_date"] is None:
        errors.append("Customer assignments require a start_date")
    if (
        parsed_dates["start_date"]
        and parsed_dates["end_date"]
        and parsed_dates["end_date"] < parsed_dates["start_date"]
    ):
        errors.append("Assignment end_date precedes its start_date")
    return {
        "row_number": row_number,
        "cidr": cidr,
        "name": value("name") or cidr or f"Invalid row {row_number}",
        "vrf": vrf,
        "source": source,
        "source_type": source_type,
        "provider": value("provider") or None,
        "contract_reference": value("contract_reference") or None,
        "netname": value("netname") or None,
        "source_reference": value("source_reference") or None,
        "status": status_value,
        "kind": kind_value,
        "parent_cidr": parent_cidr or None,
        "parent_existing_id": None,
        "parent_row_number": None,
        "allocation_date": (
            parsed_dates["allocation_date"].isoformat() if parsed_dates["allocation_date"] else None
        ),
        "expiry_date": (
            parsed_dates["expiry_date"].isoformat() if parsed_dates["expiry_date"] else None
        ),
        "quarantine_until": (
            parsed_dates["quarantine_until"].isoformat()
            if parsed_dates["quarantine_until"]
            else None
        ),
        "date_received": (
            parsed_dates["date_received"].isoformat() if parsed_dates["date_received"] else None
        ),
        "return_date": (
            parsed_dates["return_date"].isoformat() if parsed_dates["return_date"] else None
        ),
        "customer": customer_name or None,
        "customer_id": None,
        "customer_name": None,
        "order_reference": value("order_reference") or None,
        "assignment_kind": assignment_kind,
        "start_date": (
            parsed_dates["start_date"].isoformat() if parsed_dates["start_date"] else None
        ),
        "end_date": parsed_dates["end_date"].isoformat() if parsed_dates["end_date"] else None,
        "description": value("description") or None,
        "vlan": value("vlan") or None,
        "errors": errors,
    }


def _import_ancestor(
    item: dict[str, Any],
    candidate: dict[str, Any],
    rows: list[dict[str, Any]],
) -> bool:
    by_row = {int(row["row_number"]): row for row in rows}
    cursor = item.get("parent_row_number")
    while cursor is not None:
        if int(cursor) == int(candidate["row_number"]):
            return True
        parent = by_row.get(int(cursor))
        cursor = parent.get("parent_row_number") if parent else None
    return False


def _import_existing_ancestors(
    item: dict[str, Any],
    rows: list[dict[str, Any]],
    existing: list[IpamPrefix],
) -> set[int]:
    existing_by_id = {prefix.id: prefix for prefix in existing}
    imported_by_row = {int(row["row_number"]): row for row in rows}
    ancestors: set[int] = set()
    imported_parent = item.get("parent_row_number")
    while imported_parent is not None:
        parent_row = imported_by_row.get(int(imported_parent))
        if parent_row is None:
            break
        imported_parent = parent_row.get("parent_row_number")
        if imported_parent is None:
            parent_id = parent_row.get("parent_existing_id")
            if parent_id is not None:
                imported_parent = None
                cursor: int | None = int(parent_id)
                while cursor is not None and cursor not in ancestors:
                    ancestors.add(cursor)
                    existing_parent = existing_by_id.get(cursor)
                    cursor = existing_parent.parent_id if existing_parent else None
                break
    parent_id = item.get("parent_existing_id")
    cursor = int(parent_id) if parent_id is not None else None
    while cursor is not None and cursor not in ancestors:
        ancestors.add(cursor)
        parent = existing_by_id.get(cursor)
        cursor = parent.parent_id if parent else None
    return ancestors


def _import_date(value: object) -> date | None:
    if value is None or value == "":
        return None

    text_value = str(value).strip()
    try:
        if "T" in text_value:
            return datetime.fromisoformat(text_value.replace("Z", "+00:00")).date()
        return date.fromisoformat(text_value)
    except ValueError as error:
        raise IpamInvalidError("Enter a date in YYYY-MM-DD format") from error


def _split_prefix_name(name_prefix: str, count: int, index: int) -> str:
    return name_prefix if count == 1 else f"{name_prefix} {index}"


def _import_batch_read(row: IpamImportBatch) -> IpamImportBatchRead:
    return IpamImportBatchRead(
        id=row.id,
        file_name=row.file_name,
        status=row.status,
        row_count=row.row_count,
        error_count=row.error_count,
        created_by=row.created_by,
        created_at=row.created_at,
        committed_at=row.committed_at,
        undone_at=row.undone_at,
    )


def _import_preview_read(row: IpamImportBatch) -> IpamImportPreviewRead:
    raw_rows = row.preview_json.get("rows", [])
    previews: list[IpamImportRowRead] = []
    errors: list[str] = []
    if isinstance(raw_rows, list):
        for item in raw_rows:
            if not isinstance(item, dict):
                continue
            row_errors = item.get("errors", [])
            if not isinstance(row_errors, list):
                row_errors = ["Saved preview error data is invalid"]
            row_number = int(item.get("row_number", 0))
            previews.append(
                IpamImportRowRead(
                    row_number=row_number,
                    cidr=str(item["cidr"]) if item.get("cidr") else None,
                    name=str(item["name"]) if item.get("name") else None,
                    valid=not row_errors,
                    errors=[str(error) for error in row_errors],
                )
            )
            errors.extend(f"Row {row_number}: {error}" for error in row_errors)
    return IpamImportPreviewRead(
        batch_id=row.id,
        file_name=row.file_name,
        row_count=row.row_count,
        error_count=row.error_count,
        rows=previews,
        errors=errors,
    )


def _export_value(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _spreadsheet_safe(value: str) -> str:
    if value.startswith(("=", "+", "-", "@", "\t", "\r")):
        return f"'{value}"
    return value


def _clean_registry_text(value: str) -> str:
    return " ".join(value.split())


def _render_ipam_pdf(report_name: str, rows: list[dict[str, object]]) -> bytes:
    fields = sorted({key for row in rows for key in row})
    return build_pdf(
        f"IPAM {report_name.replace('-', ' ').title()} Report",
        subtitle="PulseMonitor IPAM report",
        columns=fields,
        rows=rows,
        record_layout=True,
    )


def _assignment_read(assignment: IpamAssignment, customer: IpamCustomer) -> IpamAssignmentRead:
    return IpamAssignmentRead(
        id=assignment.id,
        prefix_id=assignment.prefix_id,
        customer_id=customer.id,
        customer_name=customer.name,
        customer_code=customer.code,
        target_id=assignment.target_id,
        status=(
            "cancelled"
            if assignment.cancelled_at
            else "released"
            if assignment.end_date
            else "active"
        ),
        assignment_kind=assignment.assignment_kind,
        order_reference=assignment.order_reference,
        start_date=assignment.start_date,
        end_date=assignment.end_date,
        cancelled_at=assignment.cancelled_at,
        notes=assignment.notes,
        created_by=assignment.created_by,
        created_at=assignment.created_at,
    )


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
        "released_at": row.released_at.isoformat() if row.released_at else None,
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
        kind=row.kind,
        source=row.source,
        source_reference=row.source_reference,
        allocation_date=row.allocation_date,
        expiry_date=row.expiry_date,
        customer_name=row.customer_name,
        released_at=row.released_at,
        quarantine_until=row.quarantine_until,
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


def _collapse_networks(
    networks: Sequence[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> list[ipaddress.IPv4Network] | list[ipaddress.IPv6Network]:
    ipv4_networks = [network for network in networks if isinstance(network, ipaddress.IPv4Network)]
    ipv6_networks = [network for network in networks if isinstance(network, ipaddress.IPv6Network)]
    if ipv4_networks and ipv6_networks:
        raise ValueError("Cannot collapse mixed IP families")
    if ipv4_networks:
        return list(ipaddress.collapse_addresses(ipv4_networks))
    return list(ipaddress.collapse_addresses(ipv6_networks))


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


def _system_address_state_for_address(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> str | None:
    for network in networks:
        if network.version != 4 or network.prefixlen > 30:
            continue
        if address == network.network_address:
            return "network"
        if address == network.broadcast_address:
            return "broadcast"
    return None


def _assignment_for_address(
    address: ipaddress.IPv4Address | ipaddress.IPv6Address,
    assigned_networks: list[
        tuple[
            ipaddress.IPv4Network | ipaddress.IPv6Network,
            str,
            date,
        ]
    ],
) -> tuple[ipaddress.IPv4Network | ipaddress.IPv6Network, str, date] | None:
    for network, customer_name, start_date in assigned_networks:
        if address in network:
            return network, customer_name, start_date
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


async def _parent_address_networks(
    session: AsyncSession,
    parent: IpamPrefix,
) -> list[ipaddress.IPv4Network | ipaddress.IPv6Network]:
    addresses = (
        await session.execute(
            select(IpReservation.address).where(
                or_(
                    IpReservation.prefix_id == parent.id,
                    (
                        IpReservation.prefix_id.is_(None)
                        & (IpReservation.subnet == parent.cidr)
                        & (IpReservation.vrf == parent.vrf)
                    ),
                ),
                IpReservation.released_at.is_(None),
            )
        )
    ).scalars()
    networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for value in addresses:
        address = _ip_address(value)
        networks.append(
            ipaddress.ip_network(
                f"{address}/{address.max_prefixlen}",
                strict=False,
            )
        )
    return networks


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


def _union_address_count(
    networks: Sequence[ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> int:
    intervals = sorted(
        (
            network.version,
            int(network.network_address),
            int(network.broadcast_address),
        )
        for network in networks
    )
    total = 0
    current_version: int | None = None
    current_start: int | None = None
    current_end: int | None = None
    for version, start, end in intervals:
        if current_version == version and current_end is not None and start <= current_end + 1:
            current_end = max(current_end, end)
            continue
        if current_start is not None and current_end is not None:
            total += current_end - current_start + 1
        current_version, current_start, current_end = version, start, end
    if current_start is not None and current_end is not None:
        total += current_end - current_start + 1
    return total


def _network_intersection(
    left: ipaddress.IPv4Network | ipaddress.IPv6Network,
    right: ipaddress.IPv4Network | ipaddress.IPv6Network,
) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    if left.version != right.version or not left.overlaps(right):
        return None
    address_type = type(left.network_address)
    return ipaddress.ip_network(
        (
            address_type(max(int(left.network_address), int(right.network_address))),
            max(left.prefixlen, right.prefixlen),
        ),
        strict=False,
    )


def _block_address_usage_counts(
    root: ipaddress.IPv4Network | ipaddress.IPv6Network,
    assigned_networks: Sequence[ipaddress.IPv4Network | ipaddress.IPv6Network],
    reserved_networks: Sequence[ipaddress.IPv4Network | ipaddress.IPv6Network],
    records: Sequence[IpReservation],
) -> tuple[
    int,
    int,
    list[ipaddress.IPv4Network | ipaddress.IPv6Network],
]:
    assigned = _union_address_count(assigned_networks)
    reserved = _union_address_count(reserved_networks)
    overlaps = [
        overlap
        for assigned_network in assigned_networks
        for reserved_network in reserved_networks
        if (overlap := _network_intersection(assigned_network, reserved_network)) is not None
    ]
    reserved = max(reserved - _union_address_count(overlaps), 0)
    assigned_hosts: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    reserved_hosts: set[ipaddress.IPv4Address | ipaddress.IPv6Address] = set()
    host_networks: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    for record in records:
        address = _ip_address(record.address)
        if address not in root:
            continue
        if any(address in network for network in assigned_networks):
            continue
        if any(address in network for network in reserved_networks):
            continue
        host_networks.append(
            ipaddress.ip_network(
                f"{address}/{address.max_prefixlen}",
                strict=False,
            )
        )
        if record.kind == "reserved":
            reserved_hosts.add(address)
        else:
            assigned_hosts.add(address)
    return assigned + len(assigned_hosts), reserved + len(reserved_hosts), host_networks


def _largest_free_prefix(
    parent: ipaddress.IPv4Network | ipaddress.IPv6Network,
    children: Sequence[IpamPrefix | ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> str | None:
    occupied = [
        _network(child.cidr) if isinstance(child, IpamPrefix) else child
        for child in children
        if _strictly_contains(
            parent,
            _network(child.cidr) if isinstance(child, IpamPrefix) else child,
        )
    ]
    occupied.sort(key=lambda child: int(child.network_address))
    cursor = int(parent.network_address)
    parent_end = int(parent.broadcast_address)
    candidates: list[ipaddress.IPv4Network | ipaddress.IPv6Network] = []
    address_type = type(parent.network_address)
    for child in occupied:
        child_start = int(child.network_address)
        if cursor < child_start:
            candidates.extend(
                ipaddress.summarize_address_range(
                    address_type(cursor),
                    address_type(child_start - 1),
                )
            )
        cursor = max(cursor, int(child.broadcast_address) + 1)
    if cursor <= parent_end:
        candidates.extend(
            ipaddress.summarize_address_range(
                address_type(cursor),
                address_type(parent_end),
            )
        )
    if not candidates:
        return None
    return str(max(candidates, key=lambda network: network.num_addresses))


def _best_fit_subnet(
    parent: ipaddress.IPv4Network | ipaddress.IPv6Network,
    new_prefix: int,
    children: Sequence[IpamPrefix | ipaddress.IPv4Network | ipaddress.IPv6Network],
) -> ipaddress.IPv4Network | ipaddress.IPv6Network | None:
    if not parent.prefixlen < new_prefix <= parent.max_prefixlen:
        return None
    block_size = 1 << (parent.max_prefixlen - new_prefix)
    occupied = sorted(
        (_network(child.cidr) if isinstance(child, IpamPrefix) else child for child in children),
        key=lambda child: int(child.network_address),
    )
    gaps: list[tuple[int, int, int]] = []
    cursor = int(parent.network_address)
    parent_end = int(parent.broadcast_address)
    for child in occupied:
        if child.version != parent.version or not _strictly_contains(parent, child):
            continue
        child_start = int(child.network_address)
        if cursor < child_start:
            aligned = ((cursor + block_size - 1) // block_size) * block_size
            if aligned + block_size - 1 < child_start:
                gaps.append((child_start - cursor, aligned, child_start - 1))
        cursor = max(cursor, int(child.broadcast_address) + 1)
    if cursor <= parent_end:
        aligned = ((cursor + block_size - 1) // block_size) * block_size
        if aligned + block_size - 1 <= parent_end:
            gaps.append((parent_end - cursor + 1, aligned, parent_end))
    if not gaps:
        return None
    _, candidate, _ = min(gaps, key=lambda gap: (gap[0], gap[1]))
    return ipaddress.ip_network((candidate, new_prefix))


def _prefix_for_network(
    network: ipaddress.IPv4Network | ipaddress.IPv6Network,
) -> IpamPrefix:
    return IpamPrefix(
        cidr=str(network),
        name="",
        status="active",
        source="internal",
        kind="pool",
        vrf="default",
        tags=[],
    )


def _validate_no_sibling_overlap(
    network: ipaddress.IPv4Network | ipaddress.IPv6Network,
    vrf: str,
    parent_id: int | None,
    existing_rows: list[IpamPrefix],
) -> None:
    by_id = {row.id: row for row in existing_rows}
    ancestors: set[int] = set()
    cursor = parent_id
    while cursor is not None and cursor not in ancestors:
        ancestors.add(cursor)
        parent = by_id.get(cursor)
        cursor = parent.parent_id if parent is not None else None
    for existing in existing_rows:
        existing_network = _network(existing.cidr)
        if (
            existing.vrf != vrf
            or existing_network.version != network.version
            or not existing_network.overlaps(network)
        ):
            continue
        if existing.id in ancestors and _strictly_contains(existing_network, network):
            continue
        raise IpamConflictError(f"{network} overlaps existing prefix {existing.cidr} in VRF {vrf}")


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
