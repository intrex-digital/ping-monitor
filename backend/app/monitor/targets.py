"""What the engine needs to know about a host, without dragging the database models into it."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HostTarget:
    """One monitored host, as the engine sees it."""

    id: int
    name: str
    address: str
    enabled: bool = True

    def label(self) -> str:
        """How the host is named in a log line."""
        return f"{self.name} ({self.address})" if self.name else self.address
