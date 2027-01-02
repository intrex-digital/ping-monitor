from collections.abc import AsyncIterator
from datetime import UTC, date, datetime
from uuid import uuid4

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.models.inventory_phase6 import IpReservation
from app.models.ipam import IpamAssignment, IpamCustomer, IpamPrefix
from app.services.ipam import IpamService, _prefix_read


@pytest.fixture
async def factory(database_url: str) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    yield create_session_factory(engine)
    await engine.dispose()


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
        assignment_kind="sub-allocation",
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
                assignment_kind="sub-allocation",
                start_date=datetime.now(UTC).date(),
                created_by="integration-test",
            ),
        )

    with pytest.raises(IntegrityError):
        await _retire_in_savepoint(session, prefix)


@pytest.mark.integration
async def test_all_assignment_history_filters_and_preserves_exact_prefix_endpoint(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    suffix = uuid4().hex[:8]
    root = IpamPrefix(
        cidr=f"198.51.{int(suffix[:2], 16) % 255}.0/24",
        name=f"Root {suffix}",
        status="active",
        source="internal",
        kind="pool",
        vrf=f"ipam-history-{suffix}",
        tags=[],
    )
    async with factory() as session:
        session.add(root)
        await session.flush()
        subnet = IpamPrefix(
            cidr=f"198.51.{int(suffix[:2], 16) % 255}.0/25",
            name=f"Subnet {suffix}",
            status="active",
            source="internal",
            kind="pool",
            vrf=root.vrf,
            parent_id=root.id,
            tags=[],
        )
        customer = IpamCustomer(name=f"Customer {suffix}", code=f"CODE-{suffix}")
        other_customer = IpamCustomer(name=f"Other {suffix}", code=f"OTHER-{suffix}")
        session.add_all([subnet, customer, other_customer])
        await session.flush()
        session.add_all(
            [
                IpamAssignment(
                    prefix_id=root.id,
                    customer_id=customer.id,
                    assignment_kind="sub-allocation",
                    order_reference=f"ORDER-{suffix}",
                    start_date=date(2027, 1, 1),
                    created_by="integration-test",
                ),
                IpamAssignment(
                    prefix_id=subnet.id,
                    customer_id=other_customer.id,
                    assignment_kind="sub-allocation",
                    order_reference=f"REF-{suffix}",
                    start_date=date(2027, 1, 2),
                    end_date=date(2027, 1, 3),
                    created_by="integration-test",
                ),
                IpamAssignment(
                    prefix_id=subnet.id,
                    customer_id=customer.id,
                    assignment_kind="assignment",
                    start_date=date(2027, 1, 4),
                    cancelled_at=datetime.now(UTC),
                    created_by="integration-test",
                ),
            ]
        )
        await session.commit()

    service = IpamService(factory)
    history = await service.all_assignment_history(
        root_prefix_id=root.id,
        subnet_id=subnet.id,
        status="released",
        search=f"REF-{suffix}",
        start_date_from=date(2027, 1, 2),
        end_date_to=date(2027, 1, 3),
    )
    assert [item.prefix_id for item in history] == [subnet.id]
    assert history[0].status == "released"

    cidr_history = await service.all_assignment_history(
        subnet_id=subnet.id,
        status="released",
        search=str(subnet.cidr),
    )
    assert [item.prefix_id for item in cidr_history] == [subnet.id]

    exact = await service.assignment_history(root.id)
    assert [item.prefix_id for item in exact] == [root.id]
    assert exact[0].status == "active"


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


@pytest.mark.integration
async def test_address_page_marks_assigned_child_subnet_allocated(
    factory: async_sessionmaker[AsyncSession],
) -> None:
    suffix = uuid4().hex[:8]
    async with session_scope(factory) as session:
        root = IpamPrefix(
            cidr="37.111.192.0/24",
            name=f"Address root {suffix}",
            status="active",
            source="internal",
            kind="pool",
            vrf=f"ipam-address-assignment-{suffix}",
            tags=[],
        )
        session.add(root)
        await session.flush()
        child = IpamPrefix(
            cidr="37.111.192.0/28",
            name=f"Assigned child {suffix}",
            status="active",
            source="internal",
            kind="sub-allocation",
            parent_id=root.id,
            vrf=root.vrf,
            tags=[],
        )
        customer = IpamCustomer(name=f"Assigned customer {suffix}", code=f"assigned-{suffix}")
        session.add_all([child, customer])
        await session.flush()
        session.add(
            IpamAssignment(
                prefix_id=child.id,
                customer_id=customer.id,
                assignment_kind="sub-allocation",
                start_date=datetime.now(UTC).date(),
                created_by="integration-test",
            )
        )
        await session.flush()
        root_id = root.id
        child_id = child.id
        customer_id = customer.id
        customer_name = customer.name

    try:
        page = await IpamService(factory).address_page(root_id, page_size=100)
        by_address = {row.address: row for row in page.results}

        assert by_address["37.111.192.0"].state == "network"
        assert by_address["37.111.192.1"].state == "allocated"
        assert by_address["37.111.192.1"].customer_name == customer_name
        assert by_address["37.111.192.14"].state == "allocated"
        assert by_address["37.111.192.15"].state == "broadcast"
        assert by_address["37.111.192.16"].state == "free"
    finally:
        async with session_scope(factory) as session:
            await session.execute(
                delete(IpamAssignment).where(IpamAssignment.prefix_id == child_id)
            )
            await session.execute(delete(IpamPrefix).where(IpamPrefix.id == child_id))
            await session.execute(delete(IpamPrefix).where(IpamPrefix.id == root_id))
            await session.execute(delete(IpamCustomer).where(IpamCustomer.id == customer_id))
