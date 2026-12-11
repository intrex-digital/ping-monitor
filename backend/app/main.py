"""The application factory.

The API lives under /api so the built web UI can own every other path. Everything under /api needs a
session except signing in, which is the rule ARCHITECTURE.md sets.
"""

from fastapi import Depends, FastAPI

from app.api.auth import router as auth_router
from app.api.deps import get_current_user
from app.api.health import router as health_router
from app.core.database import get_session_factory
from app.services.auth import Authenticator, AuthService
from app.services.throttle import LoginThrottle

__all__ = ["app", "create_app"]

# The API lives under /api so the built web UI can own every other path.
API_PREFIX = "/api"


def create_app(
    authenticator: Authenticator | None = None,
    throttle: LoginThrottle | None = None,
) -> FastAPI:
    """Build the application.

    A factory keeps importing this module free of side effects, and lets a test pass its own
    authenticator and throttle instead of talking to a database or waiting on a real delay.
    """
    application = FastAPI(
        title="PingMonitor",
        version="0.1.0",
        docs_url=f"{API_PREFIX}/docs",
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    application.state.auth = (
        authenticator if authenticator is not None else AuthService(get_session_factory())
    )
    application.state.throttle = throttle if throttle is not None else LoginThrottle()

    application.include_router(auth_router, prefix=API_PREFIX)
    # Health is behind the session too: ARCHITECTURE.md allows only signing in without one.
    application.include_router(
        health_router, prefix=API_PREFIX, dependencies=[Depends(get_current_user)]
    )
    return application


app = create_app()
