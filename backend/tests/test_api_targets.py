"""Integration tests for the version 2 target, incident and public APIs."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.core.database import create_session_factory, session_scope
from app.main import create_app
from app.models import AlertIncident, ProbeRollup1m, ProbeSample, TargetState
from app.services.alert_config import AlertConfigService
from app.services.alerts import AlertQueryService
from app.services.hosts import HostService
from app.services.inventory import InventoryService
from app.services.targets import TargetService
from tests.fakes import PASSWORD, FakeAuthenticator

pytestmark = pytest.mark.integration


@pytest.fixture
async def api(
    database_url: str,
) -> AsyncIterator[tuple[TestClient, async_sessionmaker[AsyncSession]]]:
    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    factory = create_session_factory(engine)
    app = create_app(
        FakeAuthenticator(),
        target_service=TargetService(factory),
        alert_service=AlertQueryService(factory),
        alert_config_service=AlertConfigService(factory),
        host_service=HostService(factory),
        inventory_service=InventoryService(factory),
    )
    app.state.session_factory = factory
    client = TestClient(app)
    client.post("/api/auth/login", json={"password": PASSWORD})
    try:
        yield client, factory
    finally:
        async with session_scope(factory) as session:
            await session.execute(
                text(
                    "DELETE FROM alert_incidents WHERE target_id IN "
                    "(SELECT id FROM targets WHERE host_or_ip LIKE '10.99.%')"
                )
            )
            await session.execute(text("DELETE FROM targets WHERE host_or_ip LIKE '10.99.%'"))
        await engine.dispose()


def _target_input(address: str = "10.99.0.1") -> dict[str, object]:
    return {
        "name": "api-target",
        "host_or_ip": address,
        "protocol": "tcp",
        "port": 443,
        "interval_ms": 5000,
        "timeout_ms": 900,
        "payload_bytes": 12,
        "site": "lab",
        "tags_json": {"env": "test"},
    }


async def test_target_crud_state_series_samples_and_public_view(
    api: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, factory = api
    created = client.post("/api/targets", json=_target_input())
    assert created.status_code == 201
    target_id = created.json()["id"]

    now = datetime.now(UTC)
    async with session_scope(factory) as session:
        await session.execute(
            text("UPDATE targets SET show_in_target_list = false WHERE id = :id"),
            {"id": target_id},
        )
        session.add(
            TargetState(
                target_id=target_id,
                worker_id=1,
                health_state="degraded",
                state_since=now - timedelta(minutes=2),
                last_rtt_us=42000,
                current_loss_streak=1,
                flap_count_1h=3,
                last_sample_at=now,
            )
        )
        session.add(
            ProbeSample(
                target_id=target_id,
                worker_id=1,
                ts=now,
                status=0,
                rtt_us=42000,
            )
        )
        session.add(
            ProbeRollup1m(
                target_id=target_id,
                worker_id=1,
                bucket_start=now.replace(second=0, microsecond=0),
                sent_count=12,
                ok_count=11,
                loss_pct=Decimal("8.333"),
                rtt_avg_us=Decimal("42000.00"),
                rtt_p95_us=60000,
                rtt_p99_us=62000,
                jitter_us=800,
                consecutive_loss_max=1,
            )
        )

    listing = client.get("/api/targets")
    assert listing.status_code == 200
    row = next(item for item in listing.json() if item["id"] == target_id)
    assert row["protocol"] == "tcp"
    assert row["port"] == 443
    assert row["show_in_target_list"] is False
    assert row["state"]["health_state"] == "degraded"
    assert row["loss_10m"] == pytest.approx(8.333333, abs=0.01)

    detail = client.get(f"/api/targets/{target_id}")
    assert detail.status_code == 200
    assert detail.json()["name"] == "api-target"

    series = client.get(f"/api/targets/{target_id}/series?range=1h")
    assert series.status_code == 200
    assert len(series.json()["points"]) == 1
    assert series.json()["points"][0]["rtt_p95_us"] == 60000

    samples = client.get(f"/api/targets/{target_id}/samples")
    assert samples.status_code == 200
    assert samples.json()[0]["rtt_us"] == 42000

    public = client.get("/api/view")
    assert public.status_code == 200
    assert all(item["description"] != "api-target" for item in public.json()["hosts"])

    updated = client.patch(
        f"/api/targets/{target_id}",
        json={"interval_ms": 7000, "port": 8443, "payload_bytes": 32},
    )
    assert updated.status_code == 200
    assert updated.json()["interval_ms"] == 7000
    assert updated.json()["port"] == 8443

    promoted = client.patch(
        f"/api/targets/{target_id}",
        json={"show_in_target_list": True},
    )
    assert promoted.status_code == 200
    assert promoted.json()["show_in_target_list"] is True
    assert updated.json()["payload_bytes"] == 32


async def test_public_snapshot_includes_a_sanitized_site_hierarchy(
    api: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, factory = api
    suffix = uuid4().hex
    site_name = f"public-test-site-{suffix}"
    group_name = f"public-test-group-{suffix}"

    try:
        site_response = client.post("/api/inventory/sites", json={"name": site_name})
        assert site_response.status_code == 201
        site_id = site_response.json()["id"]

        group_response = client.post("/api/inventory/groups", json={"name": group_name})
        assert group_response.status_code == 201
        group_id = group_response.json()["id"]

        target_response = client.post("/api/targets", json=_target_input("10.99.255.254"))
        assert target_response.status_code == 201
        target_id = target_response.json()["id"]

        membership_response = client.put(
            f"/api/inventory/groups/{group_id}/targets",
            json={"target_ids": [target_id]},
        )
        assert membership_response.status_code == 204
        site_groups_response = client.put(
            f"/api/inventory/sites/{site_id}/groups",
            json={"group_ids": [group_id]},
        )
        assert site_groups_response.status_code == 204

        now = datetime.now(UTC)
        async with session_scope(factory) as session:
            session.add(
                TargetState(
                    target_id=target_id,
                    worker_id=1,
                    health_state="degraded",
                    state_since=now,
                    last_rtt_us=42400,
                    current_loss_streak=1,
                    flap_count_1h=0,
                    last_sample_at=now,
                )
            )

        response = client.get("/api/view")
        assert response.status_code == 200
        snapshot = response.json()

        public_site = next(row for row in snapshot["sites"] if row["id"] == site_id)
        assert public_site == {
            "id": site_id,
            "name": site_name,
            "parent_site_id": None,
        }
        public_group = next(row for row in snapshot["groups"] if row["id"] == group_id)
        assert public_group == {
            "id": group_id,
            "name": group_name,
            "parent_group_id": None,
            "site_id": site_id,
        }
        public_target = next(row for row in snapshot["targets"] if row["id"] == target_id)
        assert public_target == {
            "id": target_id,
            "name": "api-target",
            "status": "degraded",
            "latency_ms": 42.4,
        }
        assert snapshot["memberships"] == [{"target_id": target_id, "group_id": group_id}]
        assert "10.99.255.254" not in response.text
        assert "host_or_ip" not in public_target
        assert "description" not in public_site
        assert "description" not in public_group
    finally:
        async with session_scope(factory) as session:
            await session.execute(
                text("DELETE FROM device_groups WHERE name = :name"),
                {"name": group_name},
            )
            await session.execute(
                text("DELETE FROM sites WHERE name = :name"),
                {"name": site_name},
            )


async def test_a_firing_incident_is_listed_and_target_delete_cleans_it(
    api: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, factory = api
    target = client.post("/api/targets", json=_target_input("10.99.0.2")).json()
    now = datetime.now(UTC)
    async with session_scope(factory) as session:
        session.add(
            AlertIncident(
                rule_id=1,
                target_id=target["id"],
                worker_id=1,
                state="firing",
                opened_at=now,
                peak_value=Decimal("100"),
                last_value=Decimal("80"),
                sample_count=5,
                dedup_key=f"1:{target['id']}:1",
                last_seen_at=now,
            )
        )

    incidents = client.get("/api/alerts/incidents?state=firing")
    assert incidents.status_code == 200
    row = next(item for item in incidents.json() if item["target_id"] == target["id"])
    assert row["rule_name"] == "Host / Link Down"
    assert row["severity"] == "critical"

    rules = client.get("/api/alerts/rules")
    assert rules.status_code == 200
    assert any(rule["name"] == "Host / Link Down" for rule in rules.json())

    removed = client.delete(f"/api/targets/{target['id']}")
    assert removed.status_code == 204
    remaining = [item for item in client.get("/api/targets").json() if item["id"] == target["id"]]
    assert remaining == []


async def test_alert_rule_maintenance_and_dependency_management(
    api: tuple[TestClient, async_sessionmaker[AsyncSession]],
) -> None:
    client, _factory = api
    suffix = uuid4().hex
    primary = client.post(
        "/api/targets", json=_target_input(f"10.99.1.{int(suffix[:2], 16) % 200 + 1}")
    ).json()
    dependent = client.post(
        "/api/targets", json=_target_input(f"10.99.2.{int(suffix[2:4], 16) % 200 + 1}")
    ).json()
    rule_payload = {
        "name": f"test-rule-{suffix}",
        "metric": "loss_pct",
        "operator": "gte",
        "threshold_value": 20,
        "window_seconds": 60,
        "min_samples": 3,
        "clear_window_seconds": 30,
        "severity": "warning",
    }
    created = client.post("/api/alerts/rules", json=rule_payload)
    assert created.status_code == 201
    rule_id = created.json()["id"]

    copied = client.post(
        f"/api/alerts/rules/{rule_id}/copy",
        json={"name": f"copy-{suffix}"},
    )
    assert copied.status_code == 201
    copy_id = copied.json()["id"]
    assert copied.json()["enabled"] is False

    tested = client.post(
        f"/api/alerts/rules/{rule_id}/test",
        json={"target_id": primary["id"]},
    )
    assert tested.status_code == 200
    assert tested.json()["eligible"] is False

    dependency = client.post(
        "/api/alerts/dependencies",
        json={
            "target_id": dependent["id"],
            "depends_on_target_id": primary["id"],
        },
    )
    assert dependency.status_code == 201
    assert dependency.json()["depends_on_name"] == primary["name"]
    assert (
        client.post(
            "/api/alerts/dependencies",
            json={
                "target_id": primary["id"],
                "depends_on_target_id": dependent["id"],
            },
        ).status_code
        == 409
    )
    listing = client.get(f"/api/alerts/dependencies?target_id={dependent['id']}")
    assert listing.status_code == 200
    assert len(listing.json()) == 1

    now = datetime.now(UTC)
    window = client.post(
        "/api/alerts/maintenance",
        json={
            "name": f"window-{suffix}",
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert window.status_code == 201
    window_id = window.json()["id"]
    assert window.json()["target_id"] is None
    assert (
        client.patch(
            f"/api/alerts/maintenance/{window_id}",
            json={"name": f"updated-window-{suffix}"},
        ).status_code
        == 200
    )
    assert client.delete(f"/api/alerts/maintenance/{window_id}").status_code == 204

    assert (
        client.delete(f"/api/alerts/dependencies/{dependent['id']}/{primary['id']}").status_code
        == 204
    )
    assert client.delete(f"/api/alerts/rules/{copy_id}").status_code == 204
    assert client.delete(f"/api/alerts/rules/{rule_id}").status_code == 204
