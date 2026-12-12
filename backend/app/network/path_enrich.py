"""Best-effort reverse DNS and ASN enrichment for path hops."""

from __future__ import annotations

import ipaddress
import os
import socket
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HopIdentity:
    hostname: str | None = None
    asn: int | None = None
    as_org: str | None = None


class HopEnricher:
    """Cache reverse DNS and ASN lookups; never raise for a missing answer."""

    def __init__(
        self,
        *,
        ttl_seconds: float = 3600.0,
        asn_enabled: bool | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._asn_enabled = (
            os.environ.get("PINGMONITOR_ASN_LOOKUP", "1") != "0"
            if asn_enabled is None
            else asn_enabled
        )
        self._cache: dict[str, tuple[HopIdentity, float]] = {}
        self._lock = threading.Lock()

    def resolve(self, address: str) -> HopIdentity:
        try:
            ip = ipaddress.ip_address(address)
        except ValueError:
            return HopIdentity()
        if ip.is_private or ip.is_loopback or ip.is_link_local:
            label = (
                "loopback" if ip.is_loopback else "link-local" if ip.is_link_local else "private"
            )
            return HopIdentity(hostname=label)

        now = self._clock()
        with self._lock:
            cached = self._cache.get(address)
            if cached is not None and cached[1] > now:
                return cached[0]

        identity = HopIdentity(hostname=self._reverse(address))
        if self._asn_enabled and ip.is_global:
            asn, org = self._asn(address)
            identity = HopIdentity(identity.hostname, asn, org)

        with self._lock:
            self._cache[address] = (identity, now + self._ttl)
        return identity

    @staticmethod
    def _reverse(address: str) -> str | None:
        try:
            hostname, _aliases, _addresses = socket.gethostbyaddr(address)
        except (OSError, socket.herror):
            return None
        return hostname.rstrip(".") or None

    @staticmethod
    def _asn(address: str) -> tuple[int | None, str | None]:
        """Ask Team Cymru's WHOIS service; any failure is simply missing enrichment."""
        try:
            with socket.create_connection(("whois.cymru.com", 43), timeout=2.0) as sock:
                sock.settimeout(2.0)
                sock.sendall(f" -v {address}\r\n".encode("ascii"))
                chunks: list[bytes] = []
                while True:
                    chunk = sock.recv(4096)
                    if not chunk:
                        break
                    chunks.append(chunk)
                    if sum(len(part) for part in chunks) > 8192:
                        break
        except OSError:
            return None, None

        text = b"".join(chunks).decode("utf-8", "replace")
        for line in text.splitlines():
            if line.startswith("AS") or "|" not in line:
                continue
            fields = [field.strip() for field in line.split("|")]
            if len(fields) >= 7:
                try:
                    return int(fields[0]), fields[6] or None
                except ValueError:
                    continue
        return None, None


__all__ = ["HopEnricher", "HopIdentity"]
