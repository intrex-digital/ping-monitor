from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.inventory_phase6 import IpReservation
from app.models.ipam import IpamAssignment, IpamCustomer, IpamPrefix
from app.services.ipam import _prefix_read


async def _flush_in_savepoint(session: AsyncSession, record: object) -> None:
    async with session.begin_nested():
        session.add(record)
        await session.flush()


async def _retire_in_savepoint(session: AsyncSession, prefix: IpamPrefix) -> None:
    async with session.begin_nested():
        prefix.status = "released"
        prefix.released_at = datetime.now(UTC)
        await session.flush()


@pytest.mark.integration
async def test_database_rejects_overlapping_siblings_and_out_of_parent_prefixes(
    session: AsyncSession,
) -> None:
    suffix = uuid4().hex[:8]
    parent = IpamPrefix(
        cidr="198.18.0.0/16",
        name=f"IPAM integration {suffix}",
        status="active",
        source="internal",
        kind="pool",
        vrf=f"ipam-test-{suffix}",
        tags=[],
    )
    session.add(parent)
    await session.flush()

    session.add(
        IpamPrefix(
            cidr="198.18.0.0/24",
            name=f"First child {suffix}",
            status="active",
            source="internal",
            kind="pool",
            vrf=parent.vrf,
            parent_id=parent.id,
            tags=[],
        )
    )
    await session.flush()

    with pytest.raises(IntegrityError):
        await _flush_in_savepoint(
            session,
            IpamPrefix(
                cidr="198.18.0.128/25",
                name=f"Overlapping child {suffix}",
                status="active",
                source="internal",
                kind="pool",
                vrf=parent.vrf,
                parent_id=parent.id,
                tags=[],
            ),
        )

    with pytest.raises(IntegrityError):
        await _flush_in_savepoint(
            session,
            IpamPrefix(
                cidr="198.19.0.0/24",
                name=f"Outside child {suffix}",
                status="active",
                source="internal",
                kind="pool",
                vrf=parent.vrf,
                parent_id=parent.id,
                tags=[],
            ),
        )


@pytest.mark.integration
async def test_database_cidr_values_serialize_as_strings(session: AsyncSession) -> None:
    suffix = uuid4().hex[:8]
    prefix = IpamPrefix(
        cidr="198.21.0.0/24",
        name=f"CIDR serialization {suffix}",
        status="active",
        source="internal",
        kind="pool",
        vrf=f"ipam-cidr-{suffix}",
        tags=[],
    )
    session.add(prefix)
    await session.flush()
    await session.refresh(prefix)

    assert _prefix_read(prefix).cidr == "198.21.0.0/24"


@pytest.mark.integration
async def test_database_rejects_multiple_open_assignments_and_retiring_assigned_prefix(
    session: AsyncSession,
) -> None:
    suffix = uuid4().hex[:8]
    prefix = IpamPrefix(
        cidr="198.19.0.0/24",
        name=f"Assignment integration {suffix}",
        status="active",
        source="internal",
        kind="assignment",
        vrf=f"ipam-assignment-{suffix}",
        tags=[],
    )
    customer = IpamCustomer(name=f"Customer {suffix}", code=f"test-{suffix}")
    session.add_all([prefix, customer])
    await session.flush()
    assignment = IpamAssignment(
        prefix_id=prefix.id,
        customer_id=customer.id,
        assignment_kind="assignment",
        start_date=datetime.now(UTC).date(),
        created_by="integration-test",
    )
    session.add(assignment)
    await session.flush()

    with pytest.raises(IntegrityError):
        await _flush_in_savepoint(
            session,
            IpamAssignment(
                prefix_id=prefix.id,
                customer_id=customer.id,
                assignment_kind="assignment",
                start_date=datetime.now(UTC).date(),
                created_by="integration-test",
            ),
        )

    with pytest.raises(IntegrityError):
        await _retire_in_savepoint(session, prefix)


@pytest.mark.integration
async def test_database_rejects_retiring_prefix_with_active_address_records(
    session: AsyncSession,
) -> None:
    suffix = uuid4().hex[:8]
    now = datetime.now(UTC)
    prefix = IpamPrefix(
        cidr="198.20.0.0/24",
        name=f"Address record integration {suffix}",
        status="active",
        source="internal",
        kind="pool",
        vrf=f"ipam-address-{suffix}",
        tags=[],
    )
    session.add(prefix)
    await session.flush()
    session.add(
        IpReservation(
            subnet=prefix.cidr,
            address="198.20.0.10",
            vrf=prefix.vrf,
            name=f"Gateway {suffix}",
            kind="allocated",
            prefix_id=prefix.id,
            custom_fields={},
            created_at=now,
            updated_at=now,
        )
    )
    await session.flush()

    with pytest.raises(IntegrityError):
        await _retire_in_savepoint(session, prefix)
