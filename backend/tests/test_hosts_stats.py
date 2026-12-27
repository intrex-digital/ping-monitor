"""The export and reset endpoints the dashboard's toolbar uses."""

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.main import API_PREFIX, create_app
from app.monitor.live import HostStatus
from tests.fakes import PASSWORD, FakeAuthenticator


@dataclass
class StubHost:
    id: int
    name: str
    address: str
    group_name: str | None = None
    notes: str | None = None
    enabled: bool = True
    protocol: str = "icmp"
    port: int | None = None
    interval_ms: int = 5000
    timeout_ms: int = 1000


class StubHosts:
    async def list_hosts(self) -> list[StubHost]:
        return [
            StubHost(1, "Google DNS", "8.8.8.8"),
            StubHost(2, "paused", "10.0.0.2", enabled=False),
        ]

    async def __getattr__(self, _name: str) -> object:
        raise AssertionError("the export only lists hosts")


class StubStats:
    def __init__(self) -> None:
        self.reset_all_calls = 0
        self.reset_host_calls: list[int] = []

    async def reset_all(self) -> None:
        self.reset_all_calls += 1

    async def reset_host(self, host_id: int) -> None:
        self.reset_host_calls.append(host_id)


class StubEngine:
    def statuses(self) -> list[HostStatus]:
        return [
            HostStatus(
                host_id=1,
                state="up",
                rtt_ms=12.4,
                failures=0,
                sent=14,
                received=14,
                sent_10m=14,
                received_10m=14,
                state_since=datetime(2026, 12, 11, 10, 15, 0, tzinfo=UTC),
            )
        ]


class StubRunner:
    engine = StubEngine()


def make_client() -> tuple[TestClient, StubStats]:
    stats = StubStats()
    app = create_app(
        FakeAuthenticator(),
        host_service=StubHosts(),  # type: ignore[arg-type]
        stats_service=stats,  # type: ignore[arg-type]
        runner=StubRunner(),  # type: ignore[arg-type]
    )
    client = TestClient(app)
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})
    return client, stats


def test_export_answers_csv_with_the_grid_columns() -> None:
    client, _ = make_client()

    response = client.get(f"{API_PREFIX}/hosts/export")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    lines = response.text.splitlines()
    assert lines[0].startswith("Description,Host,Group,Status,Latency (ms),Sent,Received,Loss %")
    assert "Google DNS,8.8.8.8,,up,12,14,14,0.0" in lines[1]
    assert "paused" in lines[2]


def test_reset_all_and_one_host_answer_no_content() -> None:
    client, stats = make_client()

    assert client.post(f"{API_PREFIX}/hosts/reset").status_code == 204
    assert stats.reset_all_calls == 1

    assert client.post(f"{API_PREFIX}/hosts/1/reset").status_code == 204
    assert stats.reset_host_calls == [1]
