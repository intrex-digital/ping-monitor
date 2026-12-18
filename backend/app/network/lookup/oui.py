"""Read the bundled IEEE OUI registry with longest-prefix matching (ADR-042).

MA-L assigns 24-bit prefixes, MA-M 28-bit and MA-S 36-bit. A MAC can match more than one, so the
longest match wins. Locally administered addresses have no registered vendor and are reported as
such by the tool rather than looked up.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.network.lookup.validation import clean_text, validate_mac

REGISTRY_BY_BITS = {24: "MA-L", 28: "MA-M", 36: "MA-S"}
_HEX = re.compile(r"[0-9a-f]+")


class OuiRegistryError(Exception):
    """The bundled registry is missing or unreadable."""


@dataclass(frozen=True, slots=True)
class OuiMatch:
    vendor: str
    prefix: str
    bits: int
    registry: str


def is_locally_administered(mac: str) -> bool:
    """Whether the normalised MAC has its locally-administered bit set."""
    normalised = validate_mac(mac)
    return normalised[1] in "26ae"


class OuiRegistry:
    """Lazy, in-memory reader for the compact TSV written by `scripts.build_oui_data`."""

    def __init__(
        self,
        path: Path | None = None,
        *,
        entries: dict[str, str] | None = None,
    ) -> None:
        self._path = path
        self._entries = entries

    def _load(self) -> dict[str, str]:
        if self._entries is not None:
            return self._entries
        if self._path is None:
            raise OuiRegistryError("No OUI registry is configured")
        try:
            text = self._path.read_text(encoding="utf-8")
        except OSError as error:
            raise OuiRegistryError("The OUI registry could not be read") from error

        entries: dict[str, str] = {}
        for line in text.splitlines():
            parts = line.split("\t", 2)
            if len(parts) != 3:
                continue
            prefix, bits_text, vendor = parts
            if _HEX.fullmatch(prefix) is None or not bits_text.isdigit():
                continue
            if len(prefix) != int(bits_text) // 4 or int(bits_text) not in REGISTRY_BY_BITS:
                continue
            entries[prefix] = clean_text(vendor, 100)
        self._entries = entries
        return entries

    def lookup(self, mac: str) -> OuiMatch | None:
        """Return the longest registered match, or `None` for local/unknown addresses."""
        normalised = validate_mac(mac)
        if is_locally_administered(normalised):
            return None
        hex_value = normalised.replace(":", "")
        entries = self._load()
        for bits in (36, 28, 24):
            prefix = hex_value[: bits // 4]
            vendor = entries.get(prefix)
            if vendor is not None:
                return OuiMatch(vendor, prefix, bits, REGISTRY_BY_BITS[bits])
        return None


__all__ = [
    "REGISTRY_BY_BITS",
    "OuiMatch",
    "OuiRegistry",
    "OuiRegistryError",
    "is_locally_administered",
]
