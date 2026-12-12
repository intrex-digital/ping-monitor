"""Detailed system DNS lookup for the on-demand nslookup tool."""

from __future__ import annotations

import socket
import time
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class NameLookup:
    query: str
    addresses: tuple[str, ...]
    duration_ms: float
    error: str | None = None

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.addresses)


def lookup_name(host: str) -> NameLookup:
    """Return every IPv4 address the system reports for `host`, with the lookup time."""
    started = time.perf_counter()
    try:
        infos = socket.getaddrinfo(host, None, family=socket.AF_INET, type=socket.SOCK_DGRAM)
    except socket.gaierror as error:
        return NameLookup(
            query=host,
            addresses=(),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            error=error.strerror or str(error),
        )
    except OSError as error:
        return NameLookup(
            query=host,
            addresses=(),
            duration_ms=round((time.perf_counter() - started) * 1000, 2),
            error=str(error),
        )

    addresses = tuple(dict.fromkeys(str(info[4][0]) for info in infos))
    return NameLookup(
        query=host,
        addresses=addresses,
        duration_ms=round((time.perf_counter() - started) * 1000, 2),
        error=None if addresses else "the resolver returned no IPv4 address",
    )


__all__ = ["NameLookup", "lookup_name"]
