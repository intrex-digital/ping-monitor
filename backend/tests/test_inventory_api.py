"""Integration tests for group, site, and target management."""

from collections.abc import AsyncIterator
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.main import create_app
from app.services.inventory import InventoryService
from app.services.targets import TargetService
from tests.fakes import PASSWORD, FakeAuthenticator

pytestmark = pytest.mark.integration


@pytest.fixture
async def api(
    database_url: str,
) -> AsyncIterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
    engine = create_async_engine(database_url, poolclass=NullPool)
    factory = create_session_factory(engine)
    app = create_app(
        FakeAuthenticator(),
        target_service=TargetService(factory),
        inventory_service=InventoryService(factory),
    )
    client = TestClient(app)
    client.post("/api/auth/login", json={"password": PASSWORD})
    try:
        yield client, factory
    finally:
        await engine.dispose()


async def test_site_and_group_management_updates_device_diagram(
    api: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, factory = api
    suffix = uuid4().hex
    site_name = f"inventory-site-{suffix}"
    second_site_name = f"inventory-site-two-{suffix}"
    group_name = f"inventory-group-{suffix}"
    target_name = f"inventory-target-{suffix}"
    target_address = f"10.254.{int(suffix[:2], 16)}.{int(suffix[2:4], 16) or 1}"

    site_response = client.post("/api/inventory/sites", json={"name": site_name})
    assert site_response.status_code == 201
    site_id = site_response.json()["id"]
    second_site_response = client.post(
        "/api/inventory/sites",
        json={"name": second_site_name},
    )
    assert second_site_response.status_code == 201
    second_site_id = second_site_response.json()["id"]

    group_response = client.post("/api/inventory/groups", json={"name": group_name})
    assert group_response.status_code == 201
    group_id = group_response.json()["id"]
    assert (
        client.patch(
            f"/api/inventory/groups/{group_id}",
            json={"description": "Managed network devices"},
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/api/inventory/sites/{site_id}",
            json={"description": "Primary location"},
        ).status_code
        == 200
    )

    target_response = client.post(
        "/api/targets",
        json={"name": target_name, "host_or_ip": target_address},
    )
    assert target_response.status_code == 201
    target_id = target_response.json()["id"]

    try:
        assert (
            client.put(
                f"/api/inventory/groups/{group_id}/targets",
                json={"target_ids": [target_id]},
            ).status_code
            == 204
        )
        assert (
            client.put(
                f"/api/inventory/sites/{site_id}/groups",
                json={"group_ids": [group_id]},
            ).status_code
            == 204
        )

        group = next(
            group for group in client.get("/api/inventory/groups").json() if group["id"] == group_id
        )
        assert group["site_id"] == site_id
        assert {
            (row["group_id"], row["target_id"])
            for row in client.get("/api/inventory/memberships").json()
        } >= {(group_id, target_id)}

        assert client.delete(f"/api/inventory/sites/{site_id}").status_code == 409

        assert (
            client.put(
                f"/api/inventory/sites/{second_site_id}/groups",
                json={"group_ids": [group_id]},
            ).status_code
            == 204
        )
        moved_group = next(
            group for group in client.get("/api/inventory/groups").json() if group["id"] == group_id
        )
        assert moved_group["site_id"] == second_site_id
        assert client.delete(f"/api/inventory/sites/{site_id}").status_code == 204

        assert (
            client.put(
                f"/api/inventory/sites/{second_site_id}/groups",
                json={"group_ids": []},
            ).status_code
            == 204
        )
        assert (
            client.put(
                f"/api/inventory/groups/{group_id}/targets",
                json={"target_ids": []},
            ).status_code
            == 204
        )
        assert client.delete(f"/api/inventory/sites/{second_site_id}").status_code == 204
        assert client.delete(f"/api/inventory/groups/{group_id}").status_code == 204
    finally:
        async with session_scope(factory) as session:
            await session.execute(
                text("DELETE FROM targets WHERE name = :name"), {"name": target_name}
            )
            await session.execute(
                text("DELETE FROM device_groups WHERE name = :name"), {"name": group_name}
            )
            await session.execute(text("DELETE FROM sites WHERE name = :name"), {"name": site_name})
            await session.execute(
                text("DELETE FROM sites WHERE name = :name"), {"name": second_site_name}
            )
