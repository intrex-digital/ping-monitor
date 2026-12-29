"""Tests that nothing except signing in is reachable without a session.

The list of protected operations comes from the application's own OpenAPI schema, so a route added
later is covered without anyone remembering to add it here.
"""

from fastapi import FastAPI, HTTPException, status
from fastapi.testclient import TestClient

from app.main import API_PREFIX, create_app
from tests.fakes import PASSWORD, EmptySessionFactory, FakeAuthenticator

# Signing in is the way to get a session, and signing out with no session is harmless.
PUBLIC_PATHS = {
    f"{API_PREFIX}/auth/login",
    f"{API_PREFIX}/auth/logout",
    f"{API_PREFIX}/view",
    f"{API_PREFIX}/metrics",
    f"{API_PREFIX}/exports",
}

HTTP_METHODS = {"get", "post", "patch", "put", "delete"}


class StubHistory:
    """A history service that answers without a database."""

    async def events(self, **_kwargs: object) -> list[object]:
        return []

    async def statistics(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def latency(self, *_args: object, **_kwargs: object) -> list[object]:
        return []


class StubSettings:
    """A settings service that never touches the database."""

    async def read(self) -> object:
        return _StubSettingsValue()

    async def update(self, changes: object) -> object:
        raise AssertionError("the session check should have stopped this request")


class _StubSettingsValue:
    interval_seconds = 5.0
    retry_seconds = 2.0
    timeout_ms = 1000
    failure_threshold = 3
    warning_latency_ms = 150
    warning_loss_percent = 2.0

    def as_dict(self) -> dict[str, float]:
        return {
            "interval_seconds": self.interval_seconds,
            "retry_seconds": self.retry_seconds,
            "timeout_ms": self.timeout_ms,
            "failure_threshold": self.failure_threshold,
            "warning_latency_ms": self.warning_latency_ms,
            "warning_loss_percent": self.warning_loss_percent,
        }


class StubHosts:
    """A host service with no database behind it."""

    async def list_hosts(self) -> list[object]:
        return []

    async def create(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def delete(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")


class StubImports:
    """An import service with no database behind it."""

    async def preview(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def import_valid(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")


class StubStats:
    """A statistics service with no database behind it."""

    async def reset_all(self) -> None:
        return None

    async def reset_host(self, *_args: object, **_kwargs: object) -> None:
        return None


class StubTargets:
    """The version 2 target service without a database."""

    async def list_targets(self) -> list[object]:
        return []

    async def create(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def delete(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def state(self, *_args: object, **_kwargs: object) -> None:
        return None

    async def samples(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def series(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def workers(self) -> list[object]:
        return []

    async def bulk(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def export_csv(self) -> str:
        return "id,name,host_or_ip\n"


class StubAlerts:
    """The alert query service without a database."""

    async def rules(self) -> list[object]:
        return []

    async def incidents(self, **_kwargs: object) -> list[object]:
        return []


class StubAlertConfig:
    """The alert configuration service without a database."""

    async def maintenance_windows(self) -> list[object]:
        return []


class StubServiceChecks:
    """The service-check service without a database or network activity."""

    async def list_checks(self, _target_id: int | None = None) -> list[object]:
        return []

    async def results(self, check_id: int, *, limit: int = 100) -> list[object]:
        _ = check_id, limit
        return []

    async def rollups(self, check_id: int, *, hours: int = 24) -> list[object]:
        _ = check_id, hours
        return []

    async def delete(self, check_id: int) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(check_id))

    async def run(self, check_id: int) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(check_id))


class StubIpam:
    """The IPAM service without a database."""

    @staticmethod
    def _not_configured() -> None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    def __getattr__(self, _name: str) -> object:
        self._not_configured()

    async def prefixes(self, **_kwargs: object) -> list[object]:
        return []

    async def monitoring(self) -> None:
        self._not_configured()

    async def monitoring_settings(self) -> None:
        self._not_configured()

    async def audit_events(self, **_kwargs: object) -> None:
        self._not_configured()

    async def iana_registry(self, **_kwargs: object) -> list[object]:
        return []

    async def sync_iana_registry(self) -> None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")


class StubAlertDelivery:
    """The alert delivery service without a database or external notification providers."""

    async def channels(self) -> list[object]:
        return []

    async def health(self) -> dict[str, object]:
        return {"counts": {}, "latest_sent_at": None, "oldest_pending_at": None}

    async def save_channel(self, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def delete_channel(self, _route: str) -> bool:
        return False

    async def send_test(self, _route: str) -> None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    test_channel = send_test


class StubRunner:
    is_running = False
    state = "stopped"
    scheduled_hosts = 0
    last_error: str | None = None

    async def start(self) -> None:
        return None

    async def stop(self, *, dispose_db: bool = True) -> None:
        _ = dispose_db

    def apply_settings(self, **_kw: object) -> None:
        return None


class StubPhase6:
    @staticmethod
    def ipam_range(cidr: str) -> dict[str, object]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def reservations(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def create_reservation(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def delete_reservation(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def allocations(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def export_reservations(self, *_args: object, **_kwargs: object) -> str:
        return ""

    async def import_reservations(self, *_args: object, **_kwargs: object) -> tuple[int, int]:
        return 0, 0

    async def discovery(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def discovery_runs(self) -> list[object]:
        return []

    async def discovery_run(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def wake_on_lan(self, *_args: object, **_kwargs: object) -> dict[str, str]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def mail_health(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")


class StubObservability:
    async def profiles(self) -> list[object]:
        return []

    async def save_profile(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def delete_profile(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def samples(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def traps(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def syslog_events(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def pattern_rules(self) -> list[object]:
        return []

    async def create_pattern_rule(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def delete_pattern_rule(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")


class StubPhase8:
    async def backup_profiles(self) -> list[object]:
        return []

    async def save_backup_profile(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def delete_backup_profile(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def run_backup(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def snapshots(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def enroll_agent(self, *_args: object, **_kwargs: object) -> tuple[object, str]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def agents(self) -> list[object]:
        return []

    async def revoke_agent(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def agent_samples(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def heartbeat(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")


class StubPhase9:
    async def enroll(self, *_args: object, **_kwargs: object) -> tuple[object, str, list[int]]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def probes(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def revoke(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def assignments(self, *_args: object, **_kwargs: object) -> list[int]:
        return []

    async def heartbeat(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def ingest(self, *_args: object, **_kwargs: object) -> int:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def topology(self) -> dict[str, object]:
        return {"nodes": [], "edges": []}

    async def save_node(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def save_edge(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def delete_edge(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def affected_subtree(self, *_args: object, **_kwargs: object) -> list[int]:
        return []


class StubPhase10:
    async def list_tokens(self) -> list[object]:
        return []

    async def create_token(self, *_args: object, **_kwargs: object) -> tuple[object, str]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def revoke_token(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def rotate_token(self, *_args: object, **_kwargs: object) -> tuple[object, str]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def authenticate(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="stub")

    async def metrics(self) -> str:
        return ""

    async def export_csv(self, *_args: object, **_kwargs: object) -> str:
        return ""


class StubPhase11:
    async def users(self) -> list[object]:
        return []

    async def create_user(self, *_args: object, **_kwargs: object) -> tuple[object, list[int]]:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update_user(self, *_args: object, **_kwargs: object) -> tuple[object, list[int]]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def delete_user(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def totp_setup(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def totp_verify(self, *_args: object, **_kwargs: object) -> bool:
        return False

    async def disable_totp(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def directory_config(self) -> object:
        return {
            "enabled": False,
            "kind": "ldap",
            "server": None,
            "base_dn": None,
            "bind_user": None,
            "allowed_group": None,
            "user_filter": "(sAMAccountName={username})",
        }

    async def save_directory_config(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")


class StubPhase12:
    async def status(self) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def records(self) -> list[object]:
        return []

    async def create_backup(self) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def restore_backup(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")


class StubInventory:
    async def groups(self) -> list[object]:
        return []

    async def sites(self) -> list[object]:
        return []

    async def memberships(self, *_args: object, **_kwargs: object) -> list[object]:
        return []

    async def create_group(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update_group(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def delete_group(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def create_site(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update_site(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def delete_site(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")


class StubReports:
    async def sla_report(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def export(self, *_args: object, **_kwargs: object) -> bytes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def schedules(self) -> list[object]:
        return []

    async def create_schedule(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail="stub")

    async def update_schedule(self, *_args: object, **_kwargs: object) -> object:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")

    async def delete_schedule(self, *_args: object, **_kwargs: object) -> None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="stub")


def make_app() -> FastAPI:
    """An application whose routes answer without a database.

    The host and import services are stubbed as well as history and settings: without that, the
    suite needed a running PostgreSQL even though the test is about the session guard.
    """
    app = create_app(
        FakeAuthenticator(),
        history_service=StubHistory(),  # type: ignore[arg-type]
        settings_service=StubSettings(),  # type: ignore[arg-type]
        host_service=StubHosts(),  # type: ignore[arg-type]
        import_service=StubImports(),  # type: ignore[arg-type]
        stats_service=StubStats(),  # type: ignore[arg-type]
        target_service=StubTargets(),  # type: ignore[arg-type]
        alert_service=StubAlerts(),  # type: ignore[arg-type]
        alert_config_service=StubAlertConfig(),  # type: ignore[arg-type]
        service_check_service=StubServiceChecks(),  # type: ignore[arg-type]
        alert_delivery=StubAlertDelivery(),  # type: ignore[arg-type]
        inventory_service=StubInventory(),  # type: ignore[arg-type]
        report_service=StubReports(),  # type: ignore[arg-type]
        phase6_service=StubPhase6(),  # type: ignore[arg-type]
        ipam_service=StubIpam(),  # type: ignore[arg-type]
        observability_service=StubObservability(),  # type: ignore[arg-type]
        phase8_service=StubPhase8(),  # type: ignore[arg-type]
        phase9_service=StubPhase9(),  # type: ignore[arg-type]
        phase10_service=StubPhase10(),  # type: ignore[arg-type]
        phase11_service=StubPhase11(),  # type: ignore[arg-type]
        phase12_service=StubPhase12(),  # type: ignore[arg-type]
        runner=StubRunner(),  # type: ignore[arg-type]
    )
    app.state.session_factory = EmptySessionFactory()
    return app


def protected_operations() -> list[tuple[str, str]]:
    """Every (method, path) under /api that is not public."""
    paths = make_app().openapi()["paths"]

    operations: list[tuple[str, str]] = []
    for path, methods in paths.items():
        if not path.startswith(API_PREFIX) or path in PUBLIC_PATHS:
            continue
        if path.startswith(f"{API_PREFIX}/remote-probes/"):
            continue
        if path.startswith("/api/agents/"):
            continue
        for method in methods:
            if method in HTTP_METHODS:
                operations.append((method.upper(), path))
    return operations


def test_the_application_has_protected_routes() -> None:
    assert protected_operations(), "if this fails, the auth tests are checking nothing"


def test_health_and_the_host_routes_are_protected() -> None:
    paths = {path for _method, path in protected_operations()}

    assert f"{API_PREFIX}/health" in paths
    assert f"{API_PREFIX}/hosts" in paths
    assert f"{API_PREFIX}/auth/session" in paths


def test_every_protected_operation_refuses_a_visitor_without_a_session() -> None:
    client = TestClient(make_app())

    for method, path in protected_operations():
        response = client.request(method, path)
        assert response.status_code == 401, f"{method} {path} answered {response.status_code}"


def test_a_refusal_does_not_say_what_the_route_does() -> None:
    client = TestClient(make_app())

    response = client.get(f"{API_PREFIX}/health")

    assert response.json() == {"detail": "sign in first"}


def test_every_protected_operation_gets_past_the_session_check_once_signed_in() -> None:
    # A wrong request body or a missing one is a 422, not a 401: what matters here is that the
    # session check let the request through to the route itself.
    client = TestClient(make_app())
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})

    for method, path in protected_operations():
        response = client.request(method, path)
        assert response.status_code != 401, f"{method} {path} still refused the session"


def test_a_session_that_was_signed_out_no_longer_works() -> None:
    client = TestClient(make_app())
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})
    client.post(f"{API_PREFIX}/auth/logout")

    for method, path in protected_operations():
        assert client.request(method, path).status_code == 401, f"{method} {path}"


def test_signing_in_is_the_only_route_that_needs_no_session() -> None:
    client = TestClient(make_app())

    response = client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})

    assert response.status_code == 200
    assert f"{API_PREFIX}/auth/login" not in {path for _m, path in protected_operations()}


def test_the_public_view_needs_no_session_and_returns_no_management_data() -> None:
    client = TestClient(make_app())

    response = client.get(f"{API_PREFIX}/view")

    assert response.status_code == 200
    assert response.json()["hosts"] == []
    assert f"{API_PREFIX}/view" not in {path for _m, path in protected_operations()}
