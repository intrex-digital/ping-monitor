"""The application factory.

The API lives under /api so the built web UI can own every other path. Everything under /api needs a
session except signing in, which is the rule ARCHITECTURE.md sets.

The monitor engine is started here too, in the lifespan, because ADR-004 puts the API and the engine
in one process: there is no separate service to start, and the engine stops when the API does.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI

from app.api.auth import router as auth_router
from app.api.deps import get_current_user
from app.api.health import router as health_router
from app.api.hosts import router as hosts_router
from app.core.database import get_session_factory
from app.monitor.runner import EngineRunner
from app.services.auth import Authenticator, AuthService
from app.services.hosts import HostService
from app.services.importing import HostImportService
from app.services.throttle import LoginThrottle

__all__ = ["app", "create_app"]

# The API lives under /api so the built web UI can own every other path.
API_PREFIX = "/api"


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Start the engine with the API and stop it when the API stops."""
    runner: EngineRunner | None = getattr(application.state, "runner", None)

    if runner is None:
        yield
        return

    await runner.start()
    try:
        yield
    finally:
        await runner.stop()


def create_app(
    authenticator: Authenticator | None = None,
    throttle: LoginThrottle | None = None,
    runner: EngineRunner | None = None,
    host_service: HostService | None = None,
    import_service: HostImportService | None = None,
) -> FastAPI:
    """Build the application.

    A factory keeps importing this module free of side effects, and lets a test pass its own
    authenticator, services and runner instead of talking to a real database or sending packets.
    """
    application = FastAPI(
        title="PingMonitor",
        version="0.1.0",
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
        lifespan=lifespan,
    )

    session_factory = get_session_factory()
    resolved_runner = runner if runner is not None else EngineRunner(session_factory)

    application.state.auth = (
        authenticator if authenticator is not None else AuthService(session_factory)
    )
    application.state.throttle = throttle if throttle is not None else LoginThrottle()
    application.state.runner = resolved_runner
    application.state.hosts = (
        host_service
        if host_service is not None
        else HostService(session_factory, monitor=resolved_runner)
    )
    application.state.imports = (
        import_service
        if import_service is not None
        else HostImportService(session_factory, monitor=resolved_runner)
    )

    application.include_router(auth_router, prefix=API_PREFIX)
    # Health is behind the session too: ARCHITECTURE.md allows only signing in without one.
    application.include_router(
        health_router, prefix=API_PREFIX, dependencies=[Depends(get_current_user)]
    )
    application.include_router(hosts_router, prefix=API_PREFIX)
    return application


app = create_app()
