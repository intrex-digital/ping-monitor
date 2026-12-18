"""The process-local TTL cache used for bootstrap, RDAP and DNS answers."""

import pytest

from app.network.lookup.cache import TtlCache


class FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def test_a_fresh_entry_is_returned() -> None:
    cache: TtlCache[str] = TtlCache()
    cache.set("key", "value", 60)
    assert cache.get("key") == "value"


def test_an_expired_entry_is_removed_on_read() -> None:
    clock = FakeClock()
    cache: TtlCache[str] = TtlCache(clock=clock)
    cache.set("key", "value", 10)
    clock.now += 11
    assert cache.get("key") is None
    assert cache.size == 0


def test_a_zero_ttl_disables_caching() -> None:
    cache: TtlCache[str] = TtlCache()
    cache.set("key", "value", 60)
    cache.set("key", "other", 0)
    assert cache.get("key") is None


def test_the_oldest_entry_is_evicted_at_the_cap() -> None:
    cache: TtlCache[str] = TtlCache(max_entries=2)
    cache.set("first", "1", 60)
    cache.set("second", "2", 60)
    cache.set("third", "3", 60)
    assert cache.get("first") is None
    assert cache.get("second") == "2"
    assert cache.get("third") == "3"


def test_prune_and_clear_remove_entries() -> None:
    clock = FakeClock()
    cache: TtlCache[str] = TtlCache(clock=clock)
    cache.set("old", "1", 1)
    cache.set("new", "2", 100)
    clock.now += 2
    cache.prune()
    assert cache.get("new") == "2"
    cache.clear()
    assert cache.size == 0


async def test_get_or_fetch_calls_the_producer_once_on_a_hit() -> None:
    cache: TtlCache[str] = TtlCache()
    calls: list[str] = []

    async def produce() -> str:
        calls.append("called")
        return "value"

    first = await cache.get_or_fetch("key", 60, produce)
    second = await cache.get_or_fetch("key", 60, produce)

    assert first == ("value", False)
    assert second == ("value", True)
    assert calls == ["called"]


def test_a_cache_needs_at_least_one_entry() -> None:
    with pytest.raises(ValueError, match="at least one"):
        TtlCache(max_entries=0)
