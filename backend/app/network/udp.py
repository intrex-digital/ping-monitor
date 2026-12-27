"""Bounded UDP probing.

The probe sends a fixed, bounded payload and waits for a reply within the target timeout. This is a
strict reply-expected implementation: a target that never answers a UDP packet is reported as a
timeout. The design document leaves the alternative (send-only success) as an open question; until
that is decided, strict is the safer default for alerting.
"""

from __future__ import annotations

import errno
import ipaddress
import select
import socket
import time

from app.network.base import DEFAULT_TIMEOUT_MS
from app.network.results import PingResult

_MAX_PAYLOAD = 65507
_PAYLOAD = b"PulseMonitor"


def _payload(size: int) -> bytes:
    if size <= 0:
        return b""
    if size <= len(_PAYLOAD):
        return _PAYLOAD[:size]
    repeats = (size + len(_PAYLOAD) - 1) // len(_PAYLOAD)
    return (_PAYLOAD * repeats)[:size]


class UdpProbe:
    """Send one UDP datagram and wait for a reply."""

    def probe(
        self,
        address: str,
        *,
        port: int,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
        payload_bytes: int = len(_PAYLOAD),
    ) -> PingResult:
        if not 1 <= port <= 65535:
            return PingResult.failed("the UDP port must be between 1 and 65535")
        if not 0 <= payload_bytes <= _MAX_PAYLOAD:
            return PingResult.failed(f"the UDP payload must be between 0 and {_MAX_PAYLOAD} bytes")
        if timeout_ms < 1:
            return PingResult.failed("the timeout must be at least 1 millisecond")

        try:
            parsed = ipaddress.ip_address(address)
            family = (
                socket.AF_INET6
                if isinstance(parsed, ipaddress.IPv6Address)
                else socket.AF_INET
            )
        except ValueError:
            family = socket.AF_INET
        sock = socket.socket(family, socket.SOCK_DGRAM)
        sock.setblocking(False)
        started = time.perf_counter()
        try:
            sock.sendto(_payload(payload_bytes), (address, port))
            remaining = max(timeout_ms / 1000.0 - (time.perf_counter() - started), 0.0)
            readable, _, exceptional = select.select([sock], [], [sock], remaining)
            if exceptional:
                return PingResult.failed("the UDP probe raised an exception")
            if not readable:
                return PingResult.timeout()

            try:
                _data, peer = sock.recvfrom(65535)
            except ConnectionResetError:
                # Windows surfaces ICMP port-unreachable as a connection reset.
                return PingResult.failed("UDP port unreachable")
            except OSError as error:
                unreachable = getattr(errno, "WSAECONNRESET", errno.ECONNREFUSED)
                if error.errno in (errno.ECONNREFUSED, unreachable):
                    return PingResult.failed("UDP port unreachable")
                return PingResult.failed(f"UDP receive failed: {error}")

            return PingResult.reply(
                (time.perf_counter() - started) * 1000.0,
                address=peer[0] if peer else address,
                status=0,
            )
        except OSError as error:
            return PingResult.failed(f"UDP probe failed: {error}")
        finally:
            sock.close()


__all__ = ["UdpProbe"]
