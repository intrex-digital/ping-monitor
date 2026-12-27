"""Signing in, signing out and asking who is signed in."""

import asyncio
import math
from typing import Literal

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
from app.services.auth import Authenticator, InvalidCredentialsError, TwoFactorRequiredError
from app.services.throttle import LoginThrottle

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    """Credentials and, when prompted, the optional second-factor code."""

    password: str = Field(min_length=1, max_length=1024)
    username: str | None = Field(default=None, min_length=1, max_length=100)
    totp_code: str | None = Field(default=None, min_length=6, max_length=8)


class SessionResponse(BaseModel):
    """Who is signed in."""

    username: str
    role: str | None = None


class TwoFactorRequiredResponse(BaseModel):
    """The password matched; ask for the second factor before creating a session."""

    requires_two_factor: Literal[True] = True


@router.post(
    "/login",
    response_model=SessionResponse | TwoFactorRequiredResponse,
    response_model_exclude_none=True,
    summary="Sign in with a username and password, then a second factor if enabled",
)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    authenticator: Authenticator = Depends(get_authenticator),
    throttle: LoginThrottle = Depends(get_throttle),
) -> SessionResponse | TwoFactorRequiredResponse:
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
        if payload.username is not None or payload.totp_code is not None:
            grant = await authenticator.login(
                payload.password,
                username=payload.username,
                totp_code=payload.totp_code,
            )
        else:
            grant = await authenticator.login(payload.password)
    except TwoFactorRequiredError:
        return TwoFactorRequiredResponse()
    except InvalidCredentialsError as error:
        throttle.record_failure(key)
        audit("login.failed", client=key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="The username, password, or two-factor code is not correct.",
        ) from error

    throttle.record_success(key)
    set_session_cookie(
        response, grant.token, grant.expires_at, secure=request.url.scheme == "https"
    )
    audit("login.succeeded", client=key, username=grant.username)
    role = getattr(grant, "role", None)
    return SessionResponse(username=grant.username, role=None if role in {None, "admin"} else role)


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
    response_model_exclude_none=True,
    summary="Report who is signed in",
)
async def read_session(user: User = Depends(get_current_user)) -> SessionResponse:
    """The account behind the current session."""
    role = getattr(user, "role", None)
    return SessionResponse(username=user.username, role=None if role in {None, "admin"} else role)
