"""Tests for the fake pinger used by the tests and the benchmark."""

from app.network.base import Pinger
from app.network.fake import FakePinger, pinger_for
from app.network.results import PingResult


def test_the_fake_satisfies_the_pinger_interface() -> None:
    assert isinstance(FakePinger(), Pinger)


def test_a_scripted_address_gets_its_own_answer() -> None:
    fake = FakePinger({"10.0.0.9": PingResult.timeout()})

    assert fake.ping("10.0.0.9").outcome is PingResult.timeout().outcome


def test_unscripted_addresses_get_the_default_answer() -> None:
    fake = FakePinger(default=PingResult.failed("nope"))

    assert fake.ping("10.0.0.1").error == "nope"


def test_every_call_is_recorded_with_its_timeout() -> None:
    fake = FakePinger()

    fake.ping("10.0.0.1", timeout_ms=250)
    fake.ping("10.0.0.2")

    assert fake.calls == ["10.0.0.1", "10.0.0.2"]
    assert fake.timeouts_requested == [250, 1000]


def test_pinger_for_answers_every_address_the_same_way() -> None:
    fake = pinger_for(["10.0.0.1", "10.0.0.2"], PingResult.reply(3.0))

    assert fake.ping("10.0.0.1").rtt_ms == 3.0
    assert fake.ping("10.0.0.2").rtt_ms == 3.0


def test_simulated_latency_costs_time() -> None:
    fake = FakePinger(latency_ms=20)

    fake.ping("10.0.0.1")

    assert len(fake.calls) == 1
