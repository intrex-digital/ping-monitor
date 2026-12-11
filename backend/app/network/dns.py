"""Name resolution with a cache.

Hostnames are resolved before pinging and cached for five minutes (ARCHITECTURE.md), so a
hostname is not looked up again for every echo request. A lookup failure is reported as an
error result with its reason rather than raising, because it is just another way a host can

This module is part of the network layer: it is the only place that asks the operating system to
resolve a name.
"""

import ipaddress
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final, Protocol, runtime_checkable

#: ARCHITECTURE.md: resolve a hostname and cache it for five minutes.
DEFAULT_TTL_SECONDS: Final = 300.0


@dataclass(frozen=True, slots=True)
class Resolution:
    """The outcome of resolving a name to an address."""

    address: str | None = None
    error: str | None = None

    @property
    def ok(self) -> bool:
        """True when an address was found."""
        return self.address is not None


@runtime_checkable
class Resolver(Protocol):
    """Anything that can turn a name into an IPv4 address."""

    def resolve(self, host: str) -> Resolution:
        """Resolve `host`, reporting a failure instead of raising."""
        ...


class SystemResolver:
    """Resolves through the operating system, IPv4 only."""

    def resolve(self, host: str) -> Resolution:
        """Ask the operating system for the first IPv4 address of `host`."""
        try:
            infos = socket.getaddrinfo(host, None, family=socket.AF_INET, type=socket.SOCK_DGRAM)
        except socket.gaierror as error:
            reason = error.strerror or str(error)
            return Resolution(error=f"could not resolve {host}: {reason}")

        if not infos:
            return Resolution(error=f"could not resolve {host}: no address returned")

        sockaddr = infos[0][4]
        return Resolution(address=str(sockaddr[0]))


class DnsCache:
    """Caches successful lookups for a fixed time.

    Failures are not cached: a name that starts resolving again should recover on the next ping, not
    after the cache expires. IPv4 literals bypass the resolver entirely, which is the usual case for
    a monitored address.
    """

    def __init__(
        self,
        resolver: Resolver | None = None,
        *,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if ttl_seconds <= 0:
            raise ValueError("the cache lifetime must be positive")

        self._resolver = resolver if resolver is not None else SystemResolver()
        self._ttl_seconds = ttl_seconds
        self._clock = clock
        self._entries: dict[str, tuple[str, float]] = {}
        self._lock = threading.Lock()

    def resolve(self, host: str) -> Resolution:
        """Return the address for `host`, from the cache when it is still fresh."""
        candidate = host.strip()
        if not candidate:
            return Resolution(error="the address is empty")

        try:
            return Resolution(address=str(ipaddress.IPv4Address(candidate)))
        except ValueError:
            pass

        now = self._clock()
        with self._lock:
            entry = self._entries.get(candidate)
            if entry is not None and entry[1] > now:
                return Resolution(address=entry[0])

        resolution = self._resolver.resolve(candidate)
        if resolution.address is None:
            return resolution

        with self._lock:
            self._entries[candidate] = (resolution.address, now + self._ttl_seconds)
        return resolution

    def forget(self, host: str) -> None:
        """Drop a cached entry, for when a host's address changes."""
        with self._lock:
            self._entries.pop(host.strip(), None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._entries)


__all__ = [
    "DEFAULT_TTL_SECONDS",
    "DnsCache",
    "Resolution",
    "Resolver",
    "SystemResolver",
]
