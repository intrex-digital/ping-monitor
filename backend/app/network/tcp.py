"""TCP connect probing with a strict deadline.

The TCP probe measures the time to establish a connection and closes it immediately. The socket has
a blocking timeout, so a firewall that silently drops SYN packets cannot hold the worker past
`timeout_ms`; the call itself runs in the worker's thread pool. A refused port is a clear failure
rather than a timeout.
"""

from __future__ import annotations

import contextlib
import ipaddress
import socket
import time

from app.network.base import DEFAULT_TIMEOUT_MS
from app.network.results import PingResult


class TcpProbe:
    """Connect to one TCP port and report how long the handshake took."""

    def probe(
        self,
        address: str,
        *,
        port: int,
        timeout_ms: int = DEFAULT_TIMEOUT_MS,
    ) -> PingResult:
        if not 1 <= port <= 65535:
            return PingResult.failed("the TCP port must be between 1 and 65535")
        if timeout_ms < 1:
            return PingResult.failed("the timeout must be at least 1 millisecond")

        parsed = None
        with contextlib.suppress(ValueError):
            parsed = ipaddress.ip_address(address)
        sock = socket.socket(
            socket.AF_INET6 if isinstance(parsed, ipaddress.IPv6Address) else socket.AF_INET,
            socket.SOCK_STREAM,
        )
        sock.settimeout(max(timeout_ms / 1000.0, 0.001))
        started = time.perf_counter()
        try:
            sock.connect((address, port))
            return PingResult.reply(
                (time.perf_counter() - started) * 1000.0,
                address=address,
                status=0,
            )
        except TimeoutError:
            return PingResult.timeout()
        except OSError as error:
            return PingResult.failed(f"TCP connect failed: {error}")
        finally:
            sock.close()


__all__ = ["TcpProbe"]
