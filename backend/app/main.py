"""FastAPI application entry point."""

from fastapi import FastAPI

from app.api.health import router as health_router

__all__ = ["app", "create_app"]

# The API lives under /api so the built web UI can own every other path.
API_PREFIX = "/api"


def create_app() -> FastAPI:
    """Build the application.

    A factory keeps importing this module free of side effects, which the tests rely on.
    """
    application = FastAPI(
        title="PingMonitor",
        version="0.1.0",
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    application.include_router(health_router, prefix=API_PREFIX)
    return application


app = create_app()
