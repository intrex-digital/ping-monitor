"""Signing in, signing out and asking who is signed in."""

import asyncio
import math

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field

from app.api.deps import (
    SESSION_COOKIE,
    clear_session_cookie,
    client_key,
    get_authenticator,
    get_current_user,
    get_throttle,
    set_session_cookie,
)
from app.core.audit import audit
from app.models import User
from app.services.auth import Authenticator, InvalidCredentialsError
from app.services.throttle import LoginThrottle

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    """The only thing the login form sends."""

    password: str = Field(min_length=1, max_length=1024)


class SessionResponse(BaseModel):
    """Who is signed in."""

    username: str


@router.post(
    "/login",
    response_model=SessionResponse,
    summary="Sign in with the administrator password",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    authenticator: Authenticator = Depends(get_authenticator),
    throttle: LoginThrottle = Depends(get_throttle),
) -> SessionResponse:
    """Check the password and start a session.

    Repeated failures are slowed down and then refused, so a script cannot guess its way in at full
    speed. The delay is applied before the password is checked, which is the point of it.
    """
    key = client_key(request)
    decision = throttle.check(key)

    if decision.blocked:
        audit("login.blocked", client=key, retry_after=round(decision.retry_after_seconds))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed attempts. Try again in a few minutes.",
            headers={"Retry-After": str(max(1, math.ceil(decision.retry_after_seconds)))},
        )

    if decision.delay_seconds > 0:
        await asyncio.sleep(decision.delay_seconds)

    try:
        grant = await authenticator.login(payload.password)
    except InvalidCredentialsError as error:
        throttle.record_failure(key)
        audit("login.failed", client=key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The password is not correct.",
        ) from error

    throttle.record_success(key)
    set_session_cookie(
        response, grant.token, grant.expires_at, secure=request.url.scheme == "https"
    )
    audit("login.succeeded", client=key, username=grant.username)
    return SessionResponse(username=grant.username)


@router.post(
    "/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="End the session",
)
async def logout(
    request: Request,
    response: Response,
    authenticator: Authenticator = Depends(get_authenticator),
) -> None:
    """End the session, whether or not the token was still valid."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        await authenticator.logout(token)

    clear_session_cookie(response, secure=request.url.scheme == "https")
    audit("logout", client=client_key(request))


@router.get(
    "/session",
    response_model=SessionResponse,
    summary="Report who is signed in",
)
async def read_session(user: User = Depends(get_current_user)) -> SessionResponse:
    """The account behind the current session."""
    return SessionResponse(username=user.username)
