"""Request guards and security headers.

`SECURITY.md` asks for four things at the HTTP edge: only expected `Host` values (so a DNS-rebinding
attack cannot reach the dashboard through a name the browser resolves to this machine), an `Origin`
check on state-changing requests, a small set of response headers, and no API documentation exposed
by an installed copy. They live here rather than in every route because they apply to every request.

The middleware is a plain ASGI class instead of `BaseHTTPMiddleware`: it needs to wrap both HTTP and
the WebSocket handshake, and it must not buffer request or response bodies (the live channel
streams).
"""

from __future__ import annotations

import ipaddress
import logging
import socket
from urllib.parse import urlparse

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import get_settings

logger = logging.getLogger(__name__)

#: Methods a browser can use to change state, and therefore the ones an `Origin` check matters for.
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

#: Headers every response carries. The CSP allows the inline `style` attributes Recharts writes and
#: the bundled stylesheet, but no third-party origin: the UI loads nothing from the internet.
SECURITY_HEADERS: tuple[tuple[bytes, bytes], ...] = (
    (
        b"content-security-policy",
        b"default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        b"script-src 'self'; connect-src 'self' ws: wss:; font-src 'self'; object-src 'none'; "
        b"base-uri 'self'; form-action 'self'; frame-ancestors 'none'",
    ),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"permissions-policy", b"geolocation=(), microphone=(), camera=()"),
)

LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


def _machine_names() -> frozenset[str]:
    """The names this machine answers to, computed once.

    An installed copy is reached by address, by `localhost` or by the Windows computer name. Those
    are the only non-IP names a browser should put in `Host`.
    """
    names = {"localhost"}
    for getter in (socket.gethostname, socket.getfqdn):
        try:
            name = getter()
        except OSError:
            continue
        if name:
            names.add(name.lower())
            short = name.split(".")[0]
            names.add(short.lower())
    return frozenset(names)


_MACHINE_NAMES: frozenset[str] | None = None


def machine_names() -> frozenset[str]:
    """The cached machine names."""
    global _MACHINE_NAMES
    if _MACHINE_NAMES is None:
        _MACHINE_NAMES = _machine_names()
    return _MACHINE_NAMES


def split_host_header(value: str | None) -> tuple[str, int | None]:
    """Split a `Host` header into a lowercase name and an optional port.

    IPv6 literals arrive bracketed (`[::1]:59698`), which `urlparse` handles when given a scheme, so
    it is reused rather than hand-parsed.
    """
    if not value:
        return "", None

    parsed = urlparse(f"//{value}")
    name = (parsed.hostname or "").lower()
    return name, parsed.port


def _is_ip_literal(name: str) -> bool:
    try:
        ipaddress.ip_address(name)
    except ValueError:
        return False
    return True


def host_is_allowed(host_header: str | None, *, port: int) -> bool:
    """True when `Host` names this machine and the port the dashboard listens on.

    An IP literal is accepted because DNS rebinding needs a name; a request that reaches the socket
    through an address is talking to this machine directly. Names are limited to the machine's own.
    """
    name, requested_port = split_host_header(host_header)
    if not name:
        return False

    if requested_port is not None and requested_port != port:
        return False

    if _is_ip_literal(name):
        return True

    configured = get_settings().host.lower()
    if configured not in {"0.0.0.0", "::"} and configured == name:
        return True

    if name in get_settings().extra_hosts:
        return True

    return name in machine_names()


def origin_is_same_site(origin: str | None, host_header: str | None) -> bool:
    """True when `Origin` names the same site as `Host`, or when there is no `Origin`.

    A missing `Origin` is allowed: only browsers send one, and a non-browser client has already had
    to send the session cookie. Browsers do send it on every state-changing request, so a page on
    another site cannot drive the API even if a cookie were attached.
    """
    if origin is None:
        return True

    origin_name, _ = split_host_header(urlparse(origin).netloc)
    host_name, _ = split_host_header(host_header)

    if not origin_name or not host_name:
        return False
    if origin_name == host_name:
        return True

    # `localhost` and the loopback literals are the same site to a person, and the installer points
    # the shortcuts at `localhost`.
    return origin_name in LOOPBACK_HOSTS and host_name in LOOPBACK_HOSTS


class RequestGuardMiddleware:
    """Refuse a request whose `Host` or `Origin` is not this application, and add headers."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in {"http", "websocket"}:
            await self._app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        port = get_settings().port
        host = headers.get("host")

        if not host_is_allowed(host, port=port):
            logger.warning("refused a request with an unexpected Host header: %r", host)
            await self._refuse(scope, receive, send, 400, "unexpected Host header")
            return

        method = scope.get("method", "GET").upper()
        if scope["type"] == "http" and method in UNSAFE_METHODS:
            origin = headers.get("origin")
            if not origin_is_same_site(origin, host):
                logger.warning("refused a cross-origin %s from %r", method, origin)
                await self._refuse(scope, receive, send, 403, "cross-origin request refused")
                return

        if scope["type"] == "websocket":
            await self._app(scope, receive, send)
            return

        is_https = scope.get("scheme") == "https"

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                existing = message.get("headers", [])
                extra = (
                    (*SECURITY_HEADERS, (b"strict-transport-security", b"max-age=31536000"))
                    if is_https
                    else SECURITY_HEADERS
                )
                message["headers"] = [*existing, *extra]
            await send(message)

        await self._app(scope, receive, send_with_headers)

    async def _refuse(
        self, scope: Scope, receive: Receive, send: Send, status: int, reason: str
    ) -> None:
        """Answer a refused HTTP request, or close a refused socket."""
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return

        body = f'{{"detail":"{reason}"}}'.encode()
        await send(
            {
                "type": "http.response.start",
                "status": status,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode()),
                    *SECURITY_HEADERS,
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


def install_middleware(app: object) -> None:
    """Add the guard to a Starlette application, kept as a function for readability."""
    app.add_middleware(RequestGuardMiddleware)  # type: ignore[attr-defined]


__all__ = [
    "LOOPBACK_HOSTS",
    "SECURITY_HEADERS",
    "UNSAFE_METHODS",
    "RequestGuardMiddleware",
    "host_is_allowed",
    "install_middleware",
    "machine_names",
    "origin_is_same_site",
    "split_host_header",
]
