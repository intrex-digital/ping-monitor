"""Loopback tests for the TCP and UDP probe implementations."""

from __future__ import annotations

import socket
import threading
import time

from app.network.tcp import TcpProbe
from app.network.udp import UdpProbe


def _tcp_server() -> tuple[socket.socket, int, threading.Thread]:
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    port = listener.getsockname()[1]

    def accept_once() -> None:
        try:
            connection, _ = listener.accept()
            connection.close()
        finally:
            listener.close()

    thread = threading.Thread(target=accept_once, daemon=True)
    thread.start()
    return listener, port, thread


def test_tcp_connect_to_a_listening_port_is_a_reply() -> None:
    _listener, port, thread = _tcp_server()

    result = TcpProbe().probe("127.0.0.1", port=port, timeout_ms=1000)

    thread.join(timeout=2)
    assert result.is_reply
    assert result.rtt_ms is not None
    assert result.rtt_ms >= 0


def test_tcp_closed_port_is_not_a_reply() -> None:
    # Bind and close to obtain a port that is almost certainly closed.
    probe_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe_socket.bind(("127.0.0.1", 0))
    port = probe_socket.getsockname()[1]
    probe_socket.close()

    result = TcpProbe().probe("127.0.0.1", port=port, timeout_ms=200)

    assert not result.is_reply


def test_tcp_rejects_an_invalid_port() -> None:
    result = TcpProbe().probe("127.0.0.1", port=0, timeout_ms=100)
    assert not result.is_reply


def test_udp_reply_is_a_reply_and_the_payload_is_bounded() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    port = server.getsockname()[1]
    received: list[bytes] = []

    def echo_once() -> None:
        try:
            data, peer = server.recvfrom(65535)
            received.append(data)
            server.sendto(b"pong", peer)
        finally:
            server.close()

    thread = threading.Thread(target=echo_once, daemon=True)
    thread.start()

    result = UdpProbe().probe("127.0.0.1", port=port, timeout_ms=1000, payload_bytes=32)

    thread.join(timeout=2)
    assert result.is_reply
    assert received
    assert len(received[0]) == 32


def test_udp_silence_is_a_timeout() -> None:
    server = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    server.bind(("127.0.0.1", 0))
    port = server.getsockname()[1]
    try:
        started = time.monotonic()
        result = UdpProbe().probe("127.0.0.1", port=port, timeout_ms=100)
        elapsed = time.monotonic() - started
    finally:
        server.close()

    assert not result.is_reply
    assert elapsed >= 0.09
