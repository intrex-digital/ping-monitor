"""Integration tests for the version 2 target, incident and public APIs."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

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
from app.services.alerts import AlertQueryService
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
    )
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
    assert updated.json()["payload_bytes"] == 32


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
