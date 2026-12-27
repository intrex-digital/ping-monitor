"""Bounded HTTP, WHOIS (port 43) and UDP clients.

All three are synchronous because they open sockets; `afetch_http`, `awhois_query` and `audp_query`
run them in a worker thread so the API event loop stays free. Every call has a deadline, a response
cap and a sanitised endpoint in its errors. A redirect is re-validated before it is followed.
"""

from __future__ import annotations

import asyncio
import ipaddress
import select
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import MAX_QUERY_LENGTH, InvalidLookupInputError, clean_text

MAX_RESPONSE_BYTES = 65536
MAX_ENDPOINT_LENGTH = 2048
DEFAULT_TIMEOUT_S = 5.0
WHOIS_TIMEOUT_S = 2.0
UDP_TIMEOUT_S = 3.0
MAX_REDIRECTS = 2
MAX_UDP_DATAGRAM = 65507
USER_AGENT = "PulseMonitorLookup/1.0"


@dataclass(frozen=True, slots=True)
class TextResponse:
    """A capped response. `endpoint` is sanitised and safe to log."""

    source: str
    endpoint: str
    body: bytes
    status_code: int | None = None
    content_type: str | None = None
    duration_ms: float = 0.0
    cached: bool = False

    def text(self) -> str:
        return clean_text(self.body.decode("utf-8", "replace"))


def validate_endpoint(endpoint: str, *, require_public: bool = True) -> str:
    """Return a URL without its query or fragment, or raise `InvalidLookupInputError`.

    Literal private addresses are refused when `require_public` is set. DNS names are not resolved
    here: callers classify a resolved address with `classify_address` before they call this.
    """
    candidate = endpoint.strip()
    if not candidate or len(candidate) > MAX_ENDPOINT_LENGTH:
        raise InvalidLookupInputError("Endpoint is unusable")
    parts = urllib.parse.urlsplit(candidate)
    if parts.scheme not in {"http", "https"}:
        raise InvalidLookupInputError("Only http and https endpoints are allowed")
    if parts.username is not None or parts.password is not None:
        raise InvalidLookupInputError("Endpoint must not contain credentials")
    try:
        host = parts.hostname
    except ValueError as error:
        raise InvalidLookupInputError("Endpoint has an invalid host") from error
    if not host:
        raise InvalidLookupInputError("Endpoint has no host")
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if require_public and literal is not None and not literal.is_global:
        raise InvalidLookupInputError("A public endpoint is required")
    netloc = parts.netloc.rsplit("@", 1)[-1]
    return f"{parts.scheme}://{netloc}{parts.path}"


class _BoundedRedirect(urllib.request.HTTPRedirectHandler):
    """Cap redirects and re-validate each target (ADR-040)."""

    def __init__(self, max_redirects: int, require_public: bool) -> None:
        self._remaining = max_redirects
        self._require_public = require_public

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        if self._remaining <= 0:
            raise LookupResponseError("Too many redirects")
        validate_endpoint(newurl, require_public=self._require_public)
        self._remaining -= 1
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is not None:
            old_host = urllib.parse.urlsplit(req.full_url).netloc.lower()
            new_host = urllib.parse.urlsplit(newurl).netloc.lower()
            if old_host != new_host:
                redirected.remove_header("Authorization")
        return redirected


def fetch_http(
    endpoint: str,
    *,
    params: Mapping[str, str] | None = None,
    headers: Mapping[str, str] | None = None,
    timeout: float = DEFAULT_TIMEOUT_S,
    max_bytes: int = MAX_RESPONSE_BYTES,
    require_public: bool = True,
    max_redirects: int = MAX_REDIRECTS,
) -> TextResponse:
    """Fetch a bounded HTTP/HTTPS body. No query string is kept in the response or errors."""
    safe = validate_endpoint(endpoint, require_public=require_public)
    request_url = f"{safe}?{urllib.parse.urlencode(params)}" if params else safe
    started = time.monotonic()
    opener = urllib.request.build_opener(_BoundedRedirect(max_redirects, require_public))
    request_headers = {"User-Agent": USER_AGENT}
    if headers:
        for key, value in headers.items():
            if key and value:
                request_headers[str(key)] = str(value)
    request = urllib.request.Request(request_url, headers=request_headers)
    try:
        with opener.open(request, timeout=timeout) as response:
            body = response.read(max_bytes + 1)
            if len(body) > max_bytes:
                raise LookupResponseError("Response is too large")
            status_code = response.getcode()
            content_type = response.headers.get("Content-Type")
    except LookupResponseError:
        raise
    except urllib.error.HTTPError as error:
        raise LookupTransportError(f"Endpoint returned HTTP {error.code}") from error
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise LookupTransportError("Endpoint could not be reached") from error

    return TextResponse(
        source="http",
        endpoint=safe,
        body=body,
        status_code=status_code,
        content_type=clean_text(content_type, 100) if content_type else None,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
    )


def _validate_server(value: str) -> str:
    host = value.strip()
    if not host or len(host) > 253 or any(character.isspace() for character in host):
        raise InvalidLookupInputError("Invalid server")
    if any(character in host for character in ("@", "/", "\\", "?", "#")):
        raise InvalidLookupInputError("Invalid server")
    return host


def whois_query(
    server: str,
    query: str,
    *,
    port: int = 43,
    timeout: float = WHOIS_TIMEOUT_S,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> TextResponse:
    """Ask a WHOIS server one question and read a capped reply."""
    host = _validate_server(server)
    question = clean_text(query, MAX_QUERY_LENGTH).strip()
    if not question or not question.isascii() or "\n" in question or "\r" in question:
        raise InvalidLookupInputError("Invalid WHOIS query")
    if not 1 <= port <= 65535:
        raise InvalidLookupInputError("Invalid WHOIS port")

    started = time.monotonic()
    chunks: list[bytes] = []
    try:
        with socket.create_connection((host, port), timeout=timeout) as sock:
            sock.settimeout(timeout)
            sock.sendall(f"{question}\r\n".encode("ascii"))
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                chunks.append(chunk)
                if sum(len(part) for part in chunks) > max_bytes:
                    raise LookupResponseError("WHOIS response is too large")
    except LookupResponseError:
        raise
    except (TimeoutError, OSError) as error:
        raise LookupTransportError("WHOIS server could not be reached") from error

    return TextResponse(
        source="whois",
        endpoint=host,
        body=b"".join(chunks),
        duration_ms=round((time.monotonic() - started) * 1000, 2),
    )


def udp_query(
    server: str,
    port: int,
    payload: bytes,
    *,
    timeout: float = UDP_TIMEOUT_S,
    max_bytes: int = 1024,
    matcher: Callable[[bytes], bool] | None = None,
) -> TextResponse:
    """Send one datagram and wait for a bounded reply, optionally filtered by `matcher`."""
    host = _validate_server(server)
    if not 1 <= port <= 65535:
        raise InvalidLookupInputError("Invalid UDP port")
    if not payload or len(payload) > MAX_UDP_DATAGRAM:
        raise InvalidLookupInputError("Invalid UDP payload")

    started = time.monotonic()
    deadline = started + timeout
    data = b""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_DGRAM)
        if not infos:
            raise LookupTransportError("Server name did not resolve")
        family, socktype, protocol, _canonical, address = infos[0]
        with socket.socket(family, socktype, protocol) as sock:
            sock.settimeout(timeout)
            sock.sendto(payload, address)
            while True:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise LookupTransportError("No reply before the timeout")
                ready, _, _ = select.select([sock], [], [], remaining)
                if not ready:
                    continue
                data, _sender = sock.recvfrom(max_bytes + 1)
                if len(data) > max_bytes:
                    raise LookupResponseError("Reply is too large")
                if matcher is not None and not matcher(data):
                    continue
                break
    except (LookupResponseError, LookupTransportError):
        raise
    except (TimeoutError, OSError) as error:
        raise LookupTransportError("Server did not reply") from error

    return TextResponse(
        source="udp",
        endpoint=host,
        body=data,
        duration_ms=round((time.monotonic() - started) * 1000, 2),
    )


async def afetch_http(endpoint: str, **kwargs: Any) -> TextResponse:
    """Threaded wrapper for `fetch_http`."""
    return await asyncio.to_thread(fetch_http, endpoint, **kwargs)


async def awhois_query(server: str, query: str, **kwargs: Any) -> TextResponse:
    """Threaded wrapper for `whois_query`."""
    return await asyncio.to_thread(whois_query, server, query, **kwargs)


async def audp_query(
    server: str,
    port: int,
    payload: bytes,
    **kwargs: Any,
) -> TextResponse:
    """Threaded wrapper for `udp_query`."""
    return await asyncio.to_thread(udp_query, server, port, payload, **kwargs)


__all__ = [
    "MAX_RESPONSE_BYTES",
    "TextResponse",
    "afetch_http",
    "audp_query",
    "awhois_query",
    "fetch_http",
    "udp_query",
    "validate_endpoint",
    "whois_query",
]
