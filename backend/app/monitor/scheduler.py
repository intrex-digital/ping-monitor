"""Deciding which hosts are due to be pinged.

The scheduler spreads the first round across the interval, so 500 hosts do not fire at the same
moment, and it hands each host back to the caller afterwards. The caller decides when that host is
due again, because the state tracker is what knows whether a host is being retried quickly after a
failure or is on the normal interval.

Time is passed in rather than read, which keeps the tests free of sleeping.
"""

from collections.abc import Iterable

from app.monitor.targets import HostTarget

DEFAULT_INTERVAL_SECONDS = 5.0


class Scheduler:
    """Holds the next due time for every enabled host."""

    def __init__(self) -> None:
        self._targets: dict[int, HostTarget] = {}
        self._due_at: dict[int, float] = {}

    def __len__(self) -> int:
        return len(self._targets)

    def due_at(self, host_id: int) -> float | None:
        """When the host is next due, or None when it is not scheduled."""
        return self._due_at.get(host_id)

    def set_targets(
        self,
        targets: Iterable[HostTarget],
        *,
        now: float,
        interval_seconds: float = DEFAULT_INTERVAL_SECONDS,
    ) -> None:
        """Replace the set of hosts without restarting the engine.

        Hosts that were already scheduled keep their place, so refreshing the list does not cause a
        burst. New hosts are spread evenly across one interval, which is the whole point of the
        scheduler.
        """
        if interval_seconds <= 0:
            raise ValueError("the interval must be positive")

        wanted = [target for target in targets if target.enabled]
        wanted_ids = {target.id for target in wanted}

        for host_id in list(self._targets):
            if host_id not in wanted_ids:
                self.remove(host_id)

        new_targets = [target for target in wanted if target.id not in self._targets]
        for target in wanted:
            self._targets[target.id] = target

        if not new_targets:
            return

        # Spread the newcomers across one interval instead of pinging them all at once.
        count = len(self._targets)
        spacing = interval_seconds / max(count, 1)
        start_index = count - len(new_targets)
        for offset, target in enumerate(new_targets):
            self._due_at[target.id] = now + (start_index + offset) * spacing

    def due(self, now: float) -> list[HostTarget]:
        """The hosts that are due, removed from the schedule so they cannot be dispatched twice.

        The caller must schedule each host again once its result is in, which is what makes a slow
        ping harmless: the host is not queued a second time while the first request is still out.
        """
        ready = [
            self._targets[host_id]
            for host_id, due_at in self._due_at.items()
            if due_at <= now and host_id in self._targets
        ]
        for target in ready:
            del self._due_at[target.id]
        return ready

    def schedule(self, host_id: int, *, now: float, delay_seconds: float) -> None:
        """Make `host_id` due again in `delay_seconds`."""
        if host_id in self._targets:
            self._due_at[host_id] = now + max(delay_seconds, 0)

    def remove(self, host_id: int) -> None:
        """Forget a host, for when it is deleted or disabled."""
        self._targets.pop(host_id, None)
        self._due_at.pop(host_id, None)

    def has(self, host_id: int) -> bool:
        """True when the host is scheduled."""
        return host_id in self._targets


__all__ = ["DEFAULT_INTERVAL_SECONDS", "Scheduler"]
