"""Tests for the DNS cache."""

import pytest

from app.network.dns import DnsCache, Resolution


class CountingResolver:
    """A resolver that answers from a script and counts how often it was asked."""

    def __init__(self, answers: dict[str, Resolution]) -> None:
        self.answers = answers
        self.calls: list[str] = []

    def resolve(self, host: str) -> Resolution:
        self.calls.append(host)
        return self.answers.get(host, Resolution(error=f"could not resolve {host}: not found"))


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_a_name_is_resolved_once_then_cached() -> None:
    resolver = CountingResolver({"router.lan": Resolution(address="10.0.0.1")})
    cache = DnsCache(resolver)

    first = cache.resolve("router.lan")
    second = cache.resolve("router.lan")

    assert first.address == "10.0.0.1"
    assert second.address == "10.0.0.1"
    assert resolver.calls == ["router.lan"]


def test_the_cache_expires_after_five_minutes_by_default() -> None:
    clock = Clock()
    resolver = CountingResolver({"router.lan": Resolution(address="10.0.0.1")})
    cache = DnsCache(resolver, clock=clock)
    cache.resolve("router.lan")

    clock.now += 299
    cache.resolve("router.lan")
    assert resolver.calls == ["router.lan"]

    clock.now += 2
    cache.resolve("router.lan")
    assert resolver.calls == ["router.lan", "router.lan"]


def test_a_literal_address_never_reaches_the_resolver() -> None:
    resolver = CountingResolver({})
    cache = DnsCache(resolver)

    assert cache.resolve("10.0.0.5").address == "10.0.0.5"
    assert cache.resolve("  10.0.0.5  ").address == "10.0.0.5"
    assert resolver.calls == []


def test_a_failure_is_reported_and_not_cached() -> None:
    clock = Clock()
    resolver = CountingResolver({})
    cache = DnsCache(resolver, clock=clock)

    first = cache.resolve("missing.lan")
    second = cache.resolve("missing.lan")

    assert first.ok is False
    assert first.error is not None
    assert "missing.lan" in first.error
    assert second.ok is False
    assert resolver.calls == ["missing.lan", "missing.lan"]


def test_an_empty_name_is_rejected_without_asking() -> None:
    resolver = CountingResolver({})
    cache = DnsCache(resolver)

    assert cache.resolve("   ").ok is False
    assert resolver.calls == []


def test_forget_drops_a_cached_entry() -> None:
    resolver = CountingResolver({"router.lan": Resolution(address="10.0.0.1")})
    cache = DnsCache(resolver)
    cache.resolve("router.lan")

    cache.forget("router.lan")
    cache.resolve("router.lan")

    assert resolver.calls == ["router.lan", "router.lan"]


def test_a_cache_lifetime_of_zero_is_refused() -> None:
    with pytest.raises(ValueError, match="lifetime must be positive"):
        DnsCache(CountingResolver({}), ttl_seconds=0)


def test_the_cache_reports_how_many_entries_it_holds() -> None:
    resolver = CountingResolver({"a.lan": Resolution(address="10.0.0.1")})
    cache = DnsCache(resolver)

    assert len(cache) == 0
    cache.resolve("a.lan")
    assert len(cache) == 1
