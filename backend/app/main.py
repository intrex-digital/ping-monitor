"""The application factory.

The API lives under /api so the built web UI can own every other path. Everything under /api needs a
session except signing in, which is the rule ARCHITECTURE.md sets.

The monitor engine is started here too, in the lifespan, because ADR-004 puts the API and the engine
in one process: there is no separate service to start, and the engine stops when the API does.
"""

import asyncio
import contextlib
import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.alerts import router as alerts_router
from app.api.auth import router as auth_router
from app.api.deps import get_current_user
from app.api.diagnostics import router as diagnostics_router
from app.api.diagnostics import target_router as diagnostics_target_router
from app.api.health import probe_router
from app.api.health import router as health_router
from app.api.hosts import router as hosts_router
from app.api.inventory import router as inventory_router
from app.api.ipam import router as ipam_router
from app.api.live import router as live_router
from app.api.monitoring import router as monitoring_router
from app.api.observability import router as observability_router
from app.api.phase6 import router as phase6_router
from app.api.phase8 import agent_router as phase8_agent_router
from app.api.phase8 import router as phase8_router
from app.api.phase9 import remote_router as phase9_remote_router
from app.api.phase9 import router as phase9_router
from app.api.phase10 import export_router as phase10_export_router
from app.api.phase10 import metrics_router as phase10_metrics_router
from app.api.phase10 import router as phase10_router
from app.api.phase11 import router as phase11_router
from app.api.phase12 import router as phase12_router
from app.api.reports import router as reports_router
from app.api.service_checks import router as service_checks_router
from app.api.targets import router as targets_router
from app.api.targets import workers_router
from app.api.tools import router as tools_router
from app.api.view import router as view_router
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.http_guard import install_middleware
from app.core.site_access import SiteScopeDeniedError
from app.monitor.live import LiveHub
from app.monitor.runner import EngineRunner
from app.monitor.target_runner import TargetProbeRunner
from app.network.dns import DnsCache
from app.network.icmp import IcmpPinger
from app.services.alert_config import AlertConfigService
from app.services.alert_delivery import AlertDeliveryService
from app.services.alerts import AlertQueryService
from app.services.auth import Authenticator, AuthService
from app.services.diagnostics import PathDiagnosticsService
from app.services.history import HistoryService
from app.services.hosts import HostService
from app.services.importing import HostImportService
from app.services.incidents import IncidentService
from app.services.inventory import InventoryService
from app.services.ipam import IpamService
from app.services.maintenance import MaintenanceService
from app.services.observability import ObservabilityService
from app.services.phase6 import Phase6Service
from app.services.phase8 import Phase8Service
from app.services.phase9 import Phase9Service
from app.services.phase10 import Phase10Service
from app.services.phase11 import Phase11Service
from app.services.phase12 import Phase12Service
from app.services.reports import ReportService
from app.services.retirement import V2_RUNTIME_FLAG
from app.services.service_checks import ServiceCheckRunner, ServiceCheckService
from app.services.settings import SettingsService
from app.services.stats import StatsService
from app.services.targets import TargetService
from app.services.throttle import LoginThrottle
from app.services.tools import ToolService
from app.services.updates import UpdateService
from app.version import APP_VERSION

__all__ = ["APP_VERSION", "create_app"]

logger = logging.getLogger(__name__)
ALERT_LIFECYCLE_INTERVAL_SECONDS = 5.0
RETENTION_INTERVAL_SECONDS = 24 * 60 * 60
RETENTION_RETRY_SECONDS = 5 * 60

# The API lives under /api so the built web UI can own every other path.
API_PREFIX = "/api"


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Start the engine with the API and stop it when the API stops.

    A database that is not up yet must not take the dashboard with it: the engine retries in the
    background (see `EngineRunner.start`), so the login page is reachable while PostgreSQL starts,
    and `/healthz` reports `degraded` until the database answers.
    """
    runner: EngineRunner | None = getattr(application.state, "runner", None)
    target_runner: TargetProbeRunner | None = getattr(application.state, "target_runner", None)
    settings_service: SettingsService | None = getattr(application.state, "settings", None)
    v2_runtime = bool(getattr(application.state, "v2_runtime", False))

    if runner is None:
        yield
        return

    background_stop = asyncio.Event()
    delivery_task: asyncio.Task[None] | None = None
    lifecycle_task: asyncio.Task[None] | None = None
    retention_task: asyncio.Task[None] | None = None
    report_task: asyncio.Task[None] | None = None
    observability_task: asyncio.Task[None] | None = None
    phase8_task: asyncio.Task[None] | None = None
    phase12_task: asyncio.Task[None] | None = None
    observability_transports: tuple[object | None, object | None] = (None, None)
    service_check_runner: ServiceCheckRunner | None = getattr(
        application.state, "service_check_runner", None
    )
    try:
        if not v2_runtime:
            await runner.start()
        if target_runner is not None:
            await target_runner.start()
        if service_check_runner is not None:
            await service_check_runner.start()
        delivery_service: AlertDeliveryService | None = getattr(
            application.state, "alert_delivery", None
        )
        incident_service: IncidentService | None = getattr(application.state, "incidents", None)
        if delivery_service is not None:
            delivery_task = asyncio.create_task(
                delivery_service.run_forever(background_stop),
                name="notification-delivery",
            )
        report_service: ReportService | None = getattr(application.state, "reports", None)
        if report_service is not None:
            report_task = asyncio.create_task(
                report_service.run_forever(background_stop),
                name="scheduled-sla-reports",
            )
        observability_service: ObservabilityService | None = getattr(
            application.state, "observability", None
        )
        if observability_service is not None:
            observability_task = asyncio.create_task(
                observability_service.run_forever(background_stop),
                name="snmp-observability",
            )
            observability_transports = await observability_service.start_receivers()
        phase8_service: Phase8Service | None = getattr(application.state, "phase8", None)
        if phase8_service is not None:
            phase8_task = asyncio.create_task(
                phase8_service.run_forever(background_stop),
                name="configuration-backups",
            )
        phase12_service: Phase12Service | None = getattr(application.state, "phase12", None)
        if phase12_service is not None:
            phase12_task = asyncio.create_task(
                phase12_service.run_forever(background_stop),
                name="database-backups",
            )
        if incident_service is not None:
            lifecycle_task = asyncio.create_task(
                _run_incident_lifecycle(incident_service, background_stop),
                name="incident-lifecycle",
            )
        maintenance_service: MaintenanceService | None = getattr(
            application.state, "maintenance", None
        )
        maintenance_status: dict[str, object] | None = getattr(
            application.state, "maintenance_status", None
        )
        if maintenance_service is not None and maintenance_status is not None:
            retention_task = asyncio.create_task(
                _run_retention(
                    maintenance_service,
                    maintenance_status,
                    background_stop,
                    getattr(application.state, "service_checks", None),
                ),
                name="telemetry-retention",
            )

        # Apply saved settings after the engine starts so restart preserves its configuration.
        if settings_service is not None:
            try:
                stored = await settings_service.read()
            except Exception as error:  # a database that is down must not stop the dashboard
                logger.warning("the stored settings could not be read at start up: %s", error)
            else:
                application.state.public_status_enabled = getattr(
                    stored, "public_status_enabled", True
                )
                if not v2_runtime:
                    runner.apply_settings(
                        interval_seconds=stored.interval_seconds,
                        retry_seconds=stored.retry_seconds,
                        timeout_ms=stored.timeout_ms,
                        failure_threshold=stored.failure_threshold,
                    )
                tool_service: ToolService | None = getattr(application.state, "tools", None)
                if tool_service is not None:
                    tool_service.apply_lookup_settings(
                        external_lookups=stored.external_lookups,
                        rdap_lookups=stored.rdap_lookups,
                        port_scan_remote=stored.port_scan_remote,
                        sntp_server=stored.sntp_server,
                        dns_resolver=stored.dns_resolver,
                        dns_resolver_secondary=stored.dns_resolver_secondary,
                    )
                service_check_service: ServiceCheckService | None = getattr(
                    application.state, "service_checks", None
                )
                if service_check_service is not None:
                    external_http_checks = stored.external_http_checks
                    if "PINGMONITOR_EXTERNAL_LOOKUPS" in os.environ:
                        external_http_checks = stored.external_lookups
                    service_check_service.apply_service_check_settings(
                        external_http_checks=external_http_checks,
                        external_lookups=stored.external_lookups,
                        dns_resolver=stored.dns_resolver,
                        dns_resolver_secondary=stored.dns_resolver_secondary,
                    )
        yield
    finally:
        background_stop.set()
        for task in (
            delivery_task,
            lifecycle_task,
            retention_task,
            report_task,
            observability_task,
            phase8_task,
            phase12_task,
        ):
            if task is not None:
                with contextlib.suppress(asyncio.CancelledError):
                    await task
        for transport in observability_transports:
            if transport is not None:
                close = getattr(transport, "close", None)
                if callable(close):
                    close()
        if target_runner is not None:
            await target_runner.stop()
        if service_check_runner is not None:
            await service_check_runner.stop()
        diagnostics = getattr(application.state, "diagnostics", None)
        if diagnostics is not None:
            await diagnostics.stop()
        await runner.stop()


async def _run_incident_lifecycle(service: IncidentService, stop: asyncio.Event) -> None:
    """Advance durable escalation timers independently of alert evaluation."""
    while not stop.is_set():
        try:
            await service.process_escalations()
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("incident lifecycle pass failed")
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=ALERT_LIFECYCLE_INTERVAL_SECONDS)


async def _run_retention(
    service: MaintenanceService,
    status_state: dict[str, object],
    stop: asyncio.Event,
    service_check_service: ServiceCheckService | None = None,
) -> None:
    while not stop.is_set():
        status_state["last_run_at"] = datetime.now(UTC)
        try:
            report = await service.run()
            service_check_results_deleted, service_check_rollups_deleted = (
                (0, 0)
                if service_check_service is None
                else await service_check_service.delete_expired_data()
            )
        except asyncio.CancelledError:
            raise
        except Exception as error:
            status_state["last_error"] = str(error)
            logger.exception("scheduled telemetry retention failed")
            delay = RETENTION_RETRY_SECONDS
        else:
            status_state["last_success_at"] = datetime.now(UTC)
            status_state["last_error"] = None
            status_state["last_report"] = {
                "created": len(report.created),
                "dropped": len(report.dropped),
                "skipped": len(report.skipped),
                "health_events_deleted": report.health_events_deleted,
                "incidents_deleted": report.incidents_deleted,
                "service_check_results_deleted": service_check_results_deleted,
                "service_check_rollups_deleted": service_check_rollups_deleted,
            }
            delay = RETENTION_INTERVAL_SECONDS
        with contextlib.suppress(TimeoutError):
            await asyncio.wait_for(stop.wait(), timeout=delay)


def create_app(
    authenticator: Authenticator | None = None,
    throttle: LoginThrottle | None = None,
    runner: EngineRunner | None = None,
    host_service: HostService | None = None,
    import_service: HostImportService | None = None,
    history_service: HistoryService | None = None,
    settings_service: SettingsService | None = None,
    stats_service: StatsService | None = None,
    live_hub: LiveHub | None = None,
    tools: ToolService | None = None,
    target_service: TargetService | None = None,
    alert_service: AlertQueryService | None = None,
    alert_config_service: AlertConfigService | None = None,
    diagnostics_service: PathDiagnosticsService | None = None,
    incident_service: IncidentService | None = None,
    target_runner: TargetProbeRunner | None = None,
    alert_delivery: AlertDeliveryService | None = None,
    service_check_service: ServiceCheckService | None = None,
    inventory_service: InventoryService | None = None,
    report_service: ReportService | None = None,
    phase6_service: Phase6Service | None = None,
    observability_service: ObservabilityService | None = None,
    phase8_service: Phase8Service | None = None,
    phase9_service: Phase9Service | None = None,
    phase10_service: Phase10Service | None = None,
    phase11_service: Phase11Service | None = None,
    phase12_service: Phase12Service | None = None,
    ipam_service: IpamService | None = None,
) -> FastAPI:
    """Build the application.

    A factory keeps importing this module free of side effects, and lets a test pass its own
    authenticator, services and hub instead of talking to a real database or sending packets.
    """
    application = FastAPI(
        title="PulseMonitor",
        version=APP_VERSION,
        # SECURITY.md: the API documentation is a development aid, not a production surface.
        docs_url=f"{API_PREFIX}/docs" if get_settings().enable_docs else None,
        openapi_url=f"{API_PREFIX}/openapi.json" if get_settings().enable_docs else None,
        lifespan=lifespan,
    )
    install_middleware(application)

    @application.exception_handler(SiteScopeDeniedError)
    async def site_scope_denied(_request: Request, error: SiteScopeDeniedError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"detail": str(error)},
        )

    session_factory = get_session_factory()
    application.state.session_factory = session_factory
    hub = live_hub if live_hub is not None else LiveHub()
    v2_runtime = os.environ.get(V2_RUNTIME_FLAG) == "1"
    resolved_runner = runner if runner is not None else EngineRunner(session_factory)
    resolved_diagnostics = (
        diagnostics_service
        if diagnostics_service is not None
        else PathDiagnosticsService(session_factory)
    )
    resolved_target_runner = target_runner
    if resolved_target_runner is None and runner is None:
        resolved_target_runner = TargetProbeRunner(
            session_factory,
            diagnostics=resolved_diagnostics,
            hub=hub,
            eval_interval_seconds=get_settings().evaluation_interval_seconds,
        )

    application.state.v2_runtime = v2_runtime
    application.state.public_status_enabled = True
    application.state.auth = (
        authenticator if authenticator is not None else AuthService(session_factory)
    )
    application.state.throttle = throttle if throttle is not None else LoginThrottle()
    application.state.runner = resolved_runner
    application.state.target_runner = resolved_target_runner
    resolved_service_checks = (
        service_check_service
        if service_check_service is not None
        else ServiceCheckService(session_factory)
    )
    application.state.service_checks = resolved_service_checks
    application.state.service_check_runner = ServiceCheckRunner(resolved_service_checks)
    application.state.live = hub
    resolved_tools = (
        tools if tools is not None else ToolService(IcmpPinger(), hub=hub, resolver=DnsCache())
    )
    application.state.tools = resolved_tools
    application.state.hosts = (
        host_service
        if host_service is not None
        else HostService(
            session_factory,
            monitor=None if v2_runtime else resolved_runner,
            target_monitor=resolved_target_runner,
            dual_write_legacy=True,
        )
    )
    application.state.imports = (
        import_service
        if import_service is not None
        else HostImportService(
            session_factory,
            monitor=None if v2_runtime else resolved_runner,
            target_monitor=resolved_target_runner,
        )
    )
    application.state.stats = (
        stats_service
        if stats_service is not None
        else StatsService(
            session_factory,
            monitor=resolved_runner,
            target_monitor=resolved_target_runner,
        )
    )
    application.state.history = (
        history_service if history_service is not None else HistoryService(session_factory)
    )
    application.state.settings = (
        settings_service
        if settings_service is not None
        else SettingsService(
            session_factory,
            runner=resolved_runner,
            tools=resolved_tools,
            service_checks=resolved_service_checks,
        )
    )
    application.state.targets = (
        target_service
        if target_service is not None
        else TargetService(session_factory, dual_write_legacy=True)
    )
    application.state.inventory = (
        inventory_service if inventory_service is not None else InventoryService(session_factory)
    )
    application.state.reports = (
        report_service if report_service is not None else ReportService(session_factory)
    )
    application.state.phase6 = (
        phase6_service if phase6_service is not None else Phase6Service(session_factory)
    )
    application.state.ipam = (
        ipam_service if ipam_service is not None else IpamService(session_factory)
    )
    application.state.observability = (
        observability_service
        if observability_service is not None
        else ObservabilityService(session_factory)
    )
    application.state.phase8 = (
        phase8_service if phase8_service is not None else Phase8Service(session_factory)
    )
    application.state.phase9 = (
        phase9_service if phase9_service is not None else Phase9Service(session_factory)
    )
    application.state.phase10 = (
        phase10_service if phase10_service is not None else Phase10Service(session_factory)
    )
    application.state.phase11 = (
        phase11_service if phase11_service is not None else Phase11Service(session_factory)
    )
    application.state.phase12 = (
        phase12_service if phase12_service is not None else Phase12Service(session_factory)
    )
    application.state.alerts = (
        alert_service if alert_service is not None else AlertQueryService(session_factory)
    )
    application.state.alert_config = (
        alert_config_service
        if alert_config_service is not None
        else AlertConfigService(session_factory)
    )
    resolved_incidents = (
        incident_service if incident_service is not None else IncidentService(session_factory)
    )
    application.state.incidents = resolved_incidents
    application.state.alert_delivery = (
        alert_delivery if alert_delivery is not None else AlertDeliveryService(session_factory)
    )
    application.state.maintenance = MaintenanceService(session_factory)
    application.state.maintenance_status = {
        "last_run_at": None,
        "last_success_at": None,
        "last_error": None,
        "last_report": None,
    }
    application.state.diagnostics = resolved_diagnostics
    application.state.updates = UpdateService()

    application.include_router(auth_router, prefix=API_PREFIX)
    application.include_router(live_router, prefix=API_PREFIX)
    # The operational probe is loopback-only and unauthenticated, so an installer or a service
    # manager can ask whether the database and engine are up. It is registered before the UI
    # catch-all.
    application.include_router(probe_router)
    # Health is behind the session too: ARCHITECTURE.md allows only signing in without one.
    application.include_router(
        health_router, prefix=API_PREFIX, dependencies=[Depends(get_current_user)]
    )
    application.include_router(hosts_router, prefix=API_PREFIX)
    application.include_router(inventory_router, prefix=API_PREFIX)
    application.include_router(ipam_router, prefix=API_PREFIX)
    application.include_router(targets_router, prefix=API_PREFIX)
    application.include_router(service_checks_router, prefix=API_PREFIX)
    application.include_router(workers_router, prefix=API_PREFIX)
    application.include_router(alerts_router, prefix=API_PREFIX)
    application.include_router(reports_router, prefix=API_PREFIX)
    application.include_router(phase6_router, prefix=API_PREFIX)
    application.include_router(observability_router, prefix=API_PREFIX)
    application.include_router(phase8_router, prefix=API_PREFIX)
    application.include_router(phase8_agent_router, prefix=API_PREFIX)
    application.include_router(phase9_router, prefix=API_PREFIX)
    application.include_router(phase9_remote_router, prefix=API_PREFIX)
    application.include_router(phase10_router, prefix=API_PREFIX)
    application.include_router(phase10_metrics_router, prefix=API_PREFIX)
    application.include_router(phase10_export_router, prefix=API_PREFIX)
    application.include_router(phase11_router, prefix=API_PREFIX)
    application.include_router(phase12_router, prefix=API_PREFIX)
    application.include_router(diagnostics_router, prefix=API_PREFIX)
    application.include_router(diagnostics_target_router, prefix=API_PREFIX)
    application.include_router(monitoring_router, prefix=API_PREFIX)
    application.include_router(tools_router, prefix=API_PREFIX)
    # The read-only status page is public; it is registered here, without the session dependency.
    application.include_router(view_router, prefix=API_PREFIX, tags=["view"])
    _mount_web_ui(application, get_settings().static_dir)
    return application


def _mount_web_ui(application: FastAPI, static_dir: Path | None) -> None:
    """Serve the built web UI, if it is there.

    The API routes are registered first, so /api is matched before this catch-all, and the UI itself
    is public: the login page has to load before anyone can sign in.
    """
    if static_dir is None:
        return

    assets = static_dir / "assets"
    if assets.is_dir():
        application.mount("/assets", StaticFiles(directory=assets), name="assets")

    index = static_dir / "index.html"
    static_root = static_dir.resolve()

    @application.get("/{path:path}", include_in_schema=False)
    async def serve_ui(path: str) -> FileResponse:
        """Serve a real static file, or let the single-page app answer the route.

        The built UI has more than `assets/`: documentation screenshots live under `/docs/` and
        other small files may sit at the root. Returning `index.html` for those paths made the
        browser show broken images. A path under `/api` is never a screen.
        """
        if path == API_PREFIX.strip("/") or path.startswith(f"{API_PREFIX.strip('/')}/"):
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")

        candidate = (static_dir / path).resolve()
        if candidate.is_file() and candidate.is_relative_to(static_root):
            return FileResponse(candidate)
        return FileResponse(index)


def __getattr__(name: str) -> object:
    """Build the ASGI application only when something asks for `app`.

    `uvicorn app.main:app` still works, but importing this module for `create_app` (the tests, the
    service host, the setup modes) no longer reads the installed configuration. That read is denied
    to a standard user, and it used to make even `PulseMonitor.exe --version` crash on an installed
    machine.
    """
    if name == "app":
        application = create_app()
        globals()["app"] = application
        return application
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
