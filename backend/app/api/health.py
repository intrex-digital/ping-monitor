"""Health check routes.

There are two, for two different readers:

* `GET /api/health` is behind the session and exists so a signed-in person can confirm the API
  answers. It deliberately says nothing about the database.
* `GET /healthz` is the operational probe. It is reachable **only from the loopback address**, so it
  cannot be used from the LAN to learn whether a database is running, and it reports whether the
  database and the monitor engine are working. `install-service.ps1` calls it before it declares the
  installation healthy.
"""

import asyncio
import logging

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.core.database import get_engine
from app.schemas.health import HealthResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["health"])
probe_router = APIRouter(tags=["health"], include_in_schema=False)

PROBE_TIMEOUT_SECONDS = 3.0
PROBE_CLIENTS = frozenset({"127.0.0.1", "::1", "testclient"})


@router.get("/health", response_model=HealthResponse, summary="Report that the API is running")
async def read_health() -> HealthResponse:
    """Return a fixed body so callers can tell the API apart from an unreachable port."""
    return HealthResponse(status="ok")


@router.get("/operational", summary="Report monitor and retention status")
async def read_operational(request: Request) -> dict[str, object]:
    target_runner = getattr(request.app.state, "target_runner", None)
    service_check_runner = getattr(request.app.state, "service_check_runner", None)
    maintenance = getattr(request.app.state, "maintenance_status", None)
    status_reader = getattr(target_runner, "operational_status", None)
    service_status_reader = getattr(service_check_runner, "operational_status", None)
    probe = status_reader() if callable(status_reader) else {"running": False, "available": False}
    return {
        "probe": probe,
        "service_checks": service_status_reader()
        if callable(service_status_reader)
        else {"running": False, "available": False},
        "retention": maintenance
        if isinstance(maintenance, dict)
        else {"last_error": "Retention service is not configured"},
    }


async def _database_ready() -> bool:
    """True when a trivial query completes inside the timeout."""
    try:
        async with asyncio.timeout(PROBE_TIMEOUT_SECONDS):
            async with get_engine().connect() as connection:
                await connection.execute(text("SELECT 1"))
    except Exception as error:  # a stopped database is an expected answer here, not a crash
        logger.warning("health probe: the database is not ready: %s", error)
        return False

    return True


@probe_router.get("/healthz", summary="Report database and engine readiness")
async def read_probe(request: Request) -> JSONResponse:
    """Report readiness to a local caller; answer 404 everywhere else."""
    client = request.client.host if request.client is not None else "unknown"
    if client not in PROBE_CLIENTS:
        return JSONResponse(status_code=404, content={"detail": "Not Found"})

    database = await _database_ready()
    runner = getattr(request.app.state, "runner", None)
    target_runner = getattr(request.app.state, "target_runner", None)
    v2_runtime = bool(getattr(request.app.state, "v2_runtime", False))
    engine = bool(
        getattr(
            target_runner if v2_runtime else runner,
            "running" if v2_runtime else "is_running",
            False,
        )
    )

    ready = database and engine
    return JSONResponse(
        status_code=200 if ready else 503,
        content={
            "status": "ready" if ready else "degraded",
            "database": database,
            "engine": engine,
        },
    )


__all__ = ["PROBE_CLIENTS", "probe_router", "router"]
