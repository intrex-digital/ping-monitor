"""Dependencies shared by the routes.

Everything except signing in needs a session, which ARCHITECTURE.md states and which the router does
by depending on `get_current_user`.
"""

from collections.abc import AsyncIterator
from typing import cast

from fastapi import Depends, HTTPException, Request, Response, status

from app.core.site_access import load_site_access, reset_site_access, set_site_access
from app.models import User
from app.services.auth import Authenticator
from app.services.throttle import LoginThrottle

#: The cookie holding the session token. HttpOnly keeps it away from scripts, and SameSite=Strict
#: stops another site from causing a signed-in request.
SESSION_COOKIE = "pulsemonitor_session"


def get_authenticator(request: Request) -> Authenticator:
    """The authenticator the application was built with."""
    authenticator = getattr(request.app.state, "auth", None)
    if authenticator is None:
        raise RuntimeError("the application was built without an authenticator")
    return cast(Authenticator, authenticator)


def get_throttle(request: Request) -> LoginThrottle:
    """The failed-login guard the application was built with."""
    throttle = getattr(request.app.state, "throttle", None)
    if throttle is None:
        raise RuntimeError("the application was built without a login throttle")
    return cast(LoginThrottle, throttle)


def client_key(request: Request) -> str:
    """Who to count a failed sign-in against.

    The address is right for a tool used on a trusted network from a browser; there is no proxy in
    front of it to make a forwarded header trustworthy, and none is read.
    """
    return request.client.host if request.client is not None else "unknown"


async def get_current_user(
    request: Request,
    authenticator: Authenticator = Depends(get_authenticator),
) -> AsyncIterator[User]:
    """The signed-in user and their request-local resource scope."""
    token = request.cookies.get(SESSION_COOKIE)
    user = await authenticator.resolve(token) if token else None

    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="sign in first",
        )
    role = getattr(user, "role", None) or "admin"
    if getattr(user, "enabled", True) is False:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="account disabled")
    path = request.url.path
    if role != "admin" and "/phase11" in path:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="administrator access is required",
        )
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        if role == "viewer":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="viewer access is read-only",
            )
        if role == "operator" and (
            "/phase8/backups" in path or "/phase8/agents" in path or "/phase10/tokens" in path
        ):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="operators cannot manage service credentials",
            )

    scope_token = None
    if role in {"operator", "viewer"}:
        session_factory = getattr(request.app.state, "session_factory", None)
        if session_factory is None:
            raise RuntimeError("the application was built without a database session factory")
        scope = await load_site_access(session_factory, user.id)
        if scope is not None:
            scope_token = set_site_access(scope)

    try:
        yield user
    finally:
        if scope_token is not None:
            reset_site_access(scope_token)


async def require_admin(user: User = Depends(get_current_user)) -> User:
    """Require the administrator role for management endpoints."""
    if (getattr(user, "role", None) or "admin") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="administrator access is required",
        )
    return user


def set_session_cookie(
    response: Response, token: str, expires_at: object, *, secure: bool = False
) -> None:
    """Attach the session cookie to a response.

    `secure` is set when the request arrived over HTTPS (ADR-048) and omitted over plain HTTP
    such as local `PINGMONITOR_TLS=0` development or `TestClient`.
    """
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        samesite="strict",
        secure=secure,
        path="/",
        expires=expires_at,  # type: ignore[arg-type]
    )


def clear_session_cookie(response: Response, *, secure: bool = False) -> None:
    """Remove the session cookie."""
    response.delete_cookie(
        key=SESSION_COOKIE,
        path="/",
        httponly=True,
        samesite="strict",
        secure=secure,
    )


__all__ = [
    "SESSION_COOKIE",
    "clear_session_cookie",
    "client_key",
    "get_authenticator",
    "get_current_user",
    "get_throttle",
    "require_admin",
    "set_session_cookie",
]
