"""The live status WebSocket.

The browser gets a complete snapshot once a second rather than a stream of deltas, so a missed
message only means a second of staleness. Access needs the session cookie, and the Origin header is
checked as well: a page on another site must not be able to open this socket even if a browser
somehow sent the cookie (ARCHITECTURE.md).
"""

import contextlib
import logging
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy.exc import SQLAlchemyError

from app.api.deps import SESSION_COOKIE
from app.core.site_access import live_host_ids, load_site_access
from app.monitor.live import LiveHub

logger = logging.getLogger(__name__)

router = APIRouter(tags=["live"])

POLICY_VIOLATION = 1008


def origin_is_allowed(origin: str | None, host: str | None) -> bool:
    """True when the request came from the same host.

    A missing Origin is allowed: only browsers send one, and a tool talking to the API directly has
    already had to present the session cookie.
    """
    if origin is None:
        return True
    if host is None:
        return False

    return urlparse(origin).netloc == host


def filter_status_message(
    message: dict[str, Any], visible_host_ids: frozenset[int] | None
) -> dict[str, Any]:
    if visible_host_ids is None or message.get("type") != "status":
        return message
    hosts = message.get("hosts", [])
    return {
        **message,
        "hosts": [host for host in hosts if host.get("host_id") in visible_host_ids],
    }


def filter_tool_message(
    message: dict[str, Any], user_id: int, owns_run: Callable[[str, int], bool]
) -> dict[str, Any] | None:
    if message.get("type") != "tool":
        return message
    run_id = message.get("run_id")
    if not isinstance(run_id, str) or not owns_run(run_id, user_id):
        return None
    return message


@router.websocket("/live")
async def live(websocket: WebSocket) -> None:
    """Send only the status rows visible to the signed-in user."""
    token = websocket.cookies.get(SESSION_COOKIE)
    authenticator = getattr(websocket.app.state, "auth", None)
    hub: LiveHub | None = getattr(websocket.app.state, "live", None)
    tools = getattr(websocket.app.state, "tools", None)

    if authenticator is None or hub is None:
        await websocket.close(code=POLICY_VIOLATION)
        return
    if tools is None:
        logger.error("live connection is unavailable because the tool service is missing")
        await websocket.close(code=1011)
        return

    user = await authenticator.resolve(token) if token else None
    if user is None:
        logger.info("refused a live connection without a session")
        await websocket.close(code=POLICY_VIOLATION)
        return
    if getattr(user, "enabled", True) is False:
        logger.info("refused a live connection for a disabled account")
        await websocket.close(code=POLICY_VIOLATION)
        return

    if not origin_is_allowed(websocket.headers.get("origin"), websocket.headers.get("host")):
        logger.warning("refused a live connection from another origin")
        await websocket.close(code=POLICY_VIOLATION)
        return

    visible_host_ids: frozenset[int] | None = None
    if (getattr(user, "role", None) or "admin") in {"operator", "viewer"}:
        session_factory = getattr(websocket.app.state, "session_factory", None)
        if session_factory is None:
            await websocket.close(code=1011)
            return
        try:
            access = await load_site_access(session_factory, user.id)
            if access is not None:
                visible_host_ids = await live_host_ids(session_factory, access)
        except SQLAlchemyError:
            logger.exception("could not load live site scope for user %s", user.id)
            await websocket.close(code=1011)
            return

    await websocket.accept()
    subscription = hub.subscribe()

    try:
        async for message in subscription:
            tool_message = filter_tool_message(
                message,
                user.id,
                tools.owns_run,
            )
            if tool_message is None:
                continue
            await websocket.send_json(filter_status_message(tool_message, visible_host_ids))
    except WebSocketDisconnect:
        pass
    finally:
        with contextlib.suppress(Exception):
            await subscription.aclose()


__all__ = ["filter_status_message", "filter_tool_message", "origin_is_allowed", "router"]
