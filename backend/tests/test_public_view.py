"""The public status page: no session, no management fields, only what the view needs."""

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import API_PREFIX, create_app
from app.monitor.live import HostStatus
from tests.fakes import EmptySessionFactory


@dataclass
class Host:
    id: int
    name: str
    address: str
    group_name: str | None = "group"
    notes: str | None = "a private note"
    enabled: bool = True


class Hosts:
    async def list_hosts(self) -> list[Host]:
        return [Host(1, "Google DNS", "8.8.8.8"), Host(2, "Paused", "10.0.0.2", enabled=False)]


class Engine:
    def statuses(self) -> list[HostStatus]:
        return [
            HostStatus(
                host_id=1,
                state="up",
                rtt_ms=12.4,
                failures=0,
                loss_percent=1.5,
                state_since=datetime(2026, 12, 12, 10, 0, tzinfo=UTC),
            )
        ]


class Runner:
    engine = Engine()


def test_public_view_returns_only_status_fields() -> None:
    app = create_app(host_service=Hosts(), runner=Runner())  # type: ignore[arg-type]
    app.state.session_factory = EmptySessionFactory()
    response = TestClient(app).get(f"{API_PREFIX}/view")

    assert response.status_code == 200
    body = response.json()
    rows = body["hosts"]
    assert [row["description"] for row in rows] == ["Google DNS", "Paused"]
    assert rows[0]["host"] == "8.8.8.8"
    assert rows[0]["state"] == "up"
    assert rows[0]["rtt_ms"] == 12.4
    assert rows[1]["state"] == "paused"
    # Notes and groups are management data and must not leak to the public page.
    assert "notes" not in rows[0]
    assert "group_name" not in rows[0]
