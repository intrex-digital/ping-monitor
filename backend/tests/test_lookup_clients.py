"""Bounded clients: all sockets and HTTP openers are faked, so no test touches the network."""

import select
import socket
import urllib.request
from typing import Any

import pytest

from app.network.lookup import client
from app.network.lookup.client import (
    MAX_RESPONSE_BYTES,
    TextResponse,
    _BoundedRedirect,
    fetch_http,
    udp_query,
    validate_endpoint,
    whois_query,
)
from app.network.lookup.errors import LookupResponseError, LookupTransportError
from app.network.lookup.validation import InvalidLookupInputError


class FakeResponse:
    def __init__(
        self, body: bytes, status: int = 200, content_type: str = "application/json"
    ) -> None:
        self.body = body
        self.status = status
        self.headers = {"Content-Type": content_type}

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def read(self, amount: int) -> bytes:
        return self.body[:amount]

    def getcode(self) -> int:
        return self.status


class FakeOpener:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[str, float | None]] = []

    def open(self, request: urllib.request.Request, timeout: float | None = None) -> FakeResponse:
        self.calls.append((request.full_url, timeout))
        return self.response


def test_http_response_is_bounded_and_its_query_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    opener = FakeOpener(FakeResponse(b'{"ok": true}'))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: opener)

    response = fetch_http("https://rdap.example.org/domain/test?token=secret", timeout=2.0)

    assert response.endpoint == "https://rdap.example.org/domain/test"
    assert response.status_code == 200
    assert response.text() == '{"ok": true}'
    assert "token" not in response.endpoint
    assert opener.calls[0][1] == 2.0


def test_an_oversized_http_response_is_discarded(monkeypatch: pytest.MonkeyPatch) -> None:
    oversized = FakeResponse(b"x" * (MAX_RESPONSE_BYTES + 1))
    monkeypatch.setattr(urllib.request, "build_opener", lambda *args: FakeOpener(oversized))
    with pytest.raises(LookupResponseError, match="too large"):
        fetch_http("https://rdap.example.org/")


@pytest.mark.parametrize(
    "endpoint",
    ["ftp://example.org/", "https://user:pass@example.org/", "http://10.0.0.1/", "not a url"],
)
def test_an_unsafe_endpoint_is_refused(endpoint: str) -> None:
    with pytest.raises(InvalidLookupInputError):
        validate_endpoint(endpoint)


def test_a_private_literal_is_allowed_when_explicitly_requested() -> None:
    assert validate_endpoint("http://10.0.0.1:8080/x", require_public=False) == (
        "http://10.0.0.1:8080/x"
    )


def test_redirects_are_capped_and_revalidated() -> None:
    request = urllib.request.Request("https://example.org/")

    with pytest.raises(LookupResponseError, match="redirects"):
        _BoundedRedirect(0, True).redirect_request(
            request, None, 301, "moved", {}, "https://example.org/next"
        )
    with pytest.raises(InvalidLookupInputError):
        _BoundedRedirect(2, True).redirect_request(
            request, None, 301, "moved", {}, "http://127.0.0.1/next"
        )


class FakeSocket:
    def __init__(self, chunks: list[bytes]) -> None:
        self.chunks = chunks
        self.sent: list[bytes] = []
        self.timeouts: list[float] = []

    def __enter__(self) -> "FakeSocket":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def settimeout(self, timeout: float) -> None:
        self.timeouts.append(timeout)

    def sendall(self, data: bytes) -> None:
        self.sent.append(data)

    def recv(self, amount: int) -> bytes:
        return self.chunks.pop(0) if self.chunks else b""


def test_whois_sends_one_bounded_question(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = FakeSocket([b"first ", b"second"])
    addresses: list[tuple[str, int]] = []

    def create(address: tuple[str, int], timeout: float) -> FakeSocket:
        addresses.append(address)
        return sock

    monkeypatch.setattr(socket, "create_connection", create)

    response = whois_query("whois.example.org", " example.com ")

    assert sock.sent == [b"example.com\r\n"]
    assert addresses == [("whois.example.org", 43)]
    assert response.text() == "first second"
    assert response.source == "whois"


@pytest.mark.parametrize("query", ["", "a\r\ncommand", "nönascii"])
def test_an_invalid_whois_question_is_refused(monkeypatch: pytest.MonkeyPatch, query: str) -> None:
    monkeypatch.setattr(socket, "create_connection", lambda *args, **kwargs: FakeSocket([]))
    with pytest.raises(InvalidLookupInputError):
        whois_query("whois.example.org", query)


def test_an_oversized_whois_response_is_discarded(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = FakeSocket([b"x" * (MAX_RESPONSE_BYTES + 1)])
    monkeypatch.setattr(socket, "create_connection", lambda *args, **kwargs: sock)
    with pytest.raises(LookupResponseError, match="too large"):
        whois_query("whois.example.org", "example.com")


def test_a_whois_connection_failure_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(address: tuple[str, int], timeout: float) -> FakeSocket:
        raise OSError("refused")

    monkeypatch.setattr(socket, "create_connection", fail)
    with pytest.raises(LookupTransportError):
        whois_query("whois.example.org", "example.com")


class FakeUdpSocket:
    def __init__(self, replies: list[bytes]) -> None:
        self.replies = replies
        self.sent: list[tuple[bytes, object]] = []
        self.timeouts: list[float] = []

    def __enter__(self) -> "FakeUdpSocket":
        return self

    def __exit__(self, *args: object) -> None:
        return None

    def settimeout(self, timeout: float) -> None:
        self.timeouts.append(timeout)

    def sendto(self, payload: bytes, address: object) -> None:
        self.sent.append((payload, address))

    def recvfrom(self, amount: int) -> tuple[bytes, object]:
        return self.replies.pop(0), ("1.2.3.4", 123)


def _fake_resolver(*args: object, **kwargs: object) -> list[tuple[Any, ...]]:
    return [(socket.AF_INET, socket.SOCK_DGRAM, 17, "", ("1.2.3.4", 123))]


def test_a_udp_reply_is_matched_and_capped(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = FakeUdpSocket([b"wrong", b"right"])
    monkeypatch.setattr(socket, "getaddrinfo", _fake_resolver)
    monkeypatch.setattr(socket, "socket", lambda *args: sock)
    monkeypatch.setattr(select, "select", lambda ready, *args: (list(ready), [], []))

    response = udp_query("time.example.org", 123, b"payload", matcher=lambda data: data == b"right")

    assert response.body == b"right"
    assert sock.sent[0][0] == b"payload"
    assert len(sock.replies) == 0


def test_an_oversized_udp_reply_is_discarded(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = FakeUdpSocket([b"x" * 1025])
    monkeypatch.setattr(socket, "getaddrinfo", _fake_resolver)
    monkeypatch.setattr(socket, "socket", lambda *args: sock)
    monkeypatch.setattr(select, "select", lambda ready, *args: (list(ready), [], []))
    with pytest.raises(LookupResponseError, match="too large"):
        udp_query("time.example.org", 123, b"payload")


class FakeTime:
    def __init__(self, moments: list[float]) -> None:
        self.moments = iter(moments)

    def monotonic(self) -> float:
        return next(self.moments)


def test_a_silent_udp_server_times_out(monkeypatch: pytest.MonkeyPatch) -> None:
    sock = FakeUdpSocket([])
    monkeypatch.setattr(socket, "getaddrinfo", _fake_resolver)
    monkeypatch.setattr(socket, "socket", lambda *args: sock)
    monkeypatch.setattr(select, "select", lambda ready, *args: ([], [], []))
    monkeypatch.setattr(client, "time", FakeTime([0.0, 10.0]))
    with pytest.raises(LookupTransportError, match="timeout"):
        udp_query("time.example.org", 123, b"payload", timeout=1.0)


async def test_async_wrappers_run_the_bounded_clients_in_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    def fake_fetch(endpoint: str, **kwargs: object) -> TextResponse:
        calls.append((endpoint, dict(kwargs)))
        return TextResponse(source="http", endpoint=endpoint, body=b"ok")

    monkeypatch.setattr(client, "fetch_http", fake_fetch)

    response = await client.afetch_http("https://example.org/", timeout=1.0)

    assert response.text() == "ok"
    assert calls[0][1]["timeout"] == 1.0
