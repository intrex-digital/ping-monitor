"""The live status WebSocket.

The browser gets a complete snapshot once a second rather than a stream of deltas, so a missed
message only means a second of staleness. Access needs the session cookie, and the Origin header is
checked as well: a page on another site must not be able to open this socket even if a browser
somehow sent the cookie (ARCHITECTURE.md).
"""

import contextlib
import logging
from urllib.parse import urlparse

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.api.deps import SESSION_COOKIE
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


@router.websocket("/live")
async def live(websocket: WebSocket) -> None:
    """Send the current state of every host once a second."""
    token = websocket.cookies.get(SESSION_COOKIE)
    authenticator = getattr(websocket.app.state, "auth", None)
    hub: LiveHub | None = getattr(websocket.app.state, "live", None)

    if authenticator is None or hub is None:
        await websocket.close(code=POLICY_VIOLATION)
        return

    user = await authenticator.resolve(token) if token else None
    if user is None:
        logger.info("refused a live connection without a session")
        await websocket.close(code=POLICY_VIOLATION)
        return

    if not origin_is_allowed(websocket.headers.get("origin"), websocket.headers.get("host")):
        logger.warning("refused a live connection from another origin")
        await websocket.close(code=POLICY_VIOLATION)
        return

    await websocket.accept()
    subscription = hub.subscribe()

    try:
        async for snapshot in subscription:
            await websocket.send_json(snapshot.as_message())
    except WebSocketDisconnect:
        pass
    finally:
        with contextlib.suppress(Exception):
            await subscription.aclose()


__all__ = ["origin_is_allowed", "router"]
