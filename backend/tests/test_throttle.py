"""Tests for the failed sign-in slowdown."""

import pytest

from app.services.throttle import LoginThrottle, ThrottlePolicy


class Clock:
    def __init__(self) -> None:
        self.now = 1_000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


def make_throttle(**overrides: object) -> tuple[LoginThrottle, Clock]:
    clock = Clock()
    policy = ThrottlePolicy(**overrides)  # type: ignore[arg-type]
    return LoginThrottle(policy, clock=clock), clock


def fail(throttle: LoginThrottle, key: str, times: int) -> None:
    for _ in range(times):
        throttle.record_failure(key)


def test_the_first_few_attempts_are_not_delayed() -> None:
    throttle, _ = make_throttle()

    decision = throttle.check("10.0.0.9")

    assert decision.blocked is False
    assert decision.delay_seconds == 0.0


def test_failures_up_to_the_free_limit_stay_free() -> None:
    throttle, _ = make_throttle(free_attempts=3)

    fail(throttle, "10.0.0.9", 2)
    assert throttle.check("10.0.0.9").delay_seconds == 0.0

    # The third failure uses up the allowance, so the next attempt waits.
    fail(throttle, "10.0.0.9", 1)
    assert throttle.check("10.0.0.9").delay_seconds == 1.0


def test_the_delay_grows_after_the_free_attempts() -> None:
    throttle, _ = make_throttle(free_attempts=2, base_delay_seconds=1.0, block_after=20)

    fail(throttle, "10.0.0.9", 2)
    assert throttle.check("10.0.0.9").delay_seconds == 1.0

    fail(throttle, "10.0.0.9", 1)
    assert throttle.check("10.0.0.9").delay_seconds == 2.0

    fail(throttle, "10.0.0.9", 1)
    assert throttle.check("10.0.0.9").delay_seconds == 4.0


def test_the_delay_stops_at_the_maximum() -> None:
    throttle, _ = make_throttle(
        free_attempts=0,
        base_delay_seconds=1.0,
        max_delay_seconds=4.0,
        block_after=20,
    )

    fail(throttle, "10.0.0.9", 4)

    assert throttle.check("10.0.0.9").delay_seconds == 4.0


def test_a_client_that_keeps_going_is_blocked() -> None:
    throttle, _ = make_throttle(free_attempts=1, block_after=3)

    fail(throttle, "10.0.0.9", 3)

    decision = throttle.check("10.0.0.9")
    assert decision.blocked is True
    assert decision.retry_after_seconds > 0


def test_a_block_lifts_after_its_time() -> None:
    throttle, clock = make_throttle(free_attempts=1, block_after=2)
    fail(throttle, "10.0.0.9", 2)

    clock.advance(throttle.policy.block_for.total_seconds() + 1)

    assert throttle.check("10.0.0.9").blocked is False


def test_a_correct_password_clears_the_record() -> None:
    throttle, _ = make_throttle(free_attempts=1, block_after=3)
    fail(throttle, "10.0.0.9", 2)

    throttle.record_success("10.0.0.9")

    assert throttle.check("10.0.0.9").delay_seconds == 0.0
    assert len(throttle) == 0


def test_old_failures_are_forgotten() -> None:
    throttle, clock = make_throttle(free_attempts=1, block_after=3)
    fail(throttle, "10.0.0.9", 2)

    clock.advance(throttle.policy.window.total_seconds() + 1)

    assert throttle.check("10.0.0.9").delay_seconds == 0.0


def test_each_client_is_counted_separately() -> None:
    throttle, _ = make_throttle(free_attempts=1, block_after=3)
    fail(throttle, "10.0.0.9", 3)

    assert throttle.check("10.0.0.9").blocked is True
    assert throttle.check("10.0.0.10").blocked is False


def test_forgetting_a_client_clears_it() -> None:
    throttle, _ = make_throttle(free_attempts=1, block_after=3)
    fail(throttle, "10.0.0.9", 3)

    throttle.forget("10.0.0.9")

    assert throttle.check("10.0.0.9").blocked is False


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"free_attempts": -1}, "cannot be negative"),
        ({"block_after": 2, "free_attempts": 5}, "blocked after the free attempts"),
        ({"max_delay_seconds": 0.5, "base_delay_seconds": 1.0}, "delays must increase"),
        ({"base_delay_seconds": -1}, "delays must increase"),
    ],
)
def test_an_unsafe_policy_is_refused(overrides: dict[str, object], message: str) -> None:
    with pytest.raises(ValueError, match=message):
        ThrottlePolicy(**overrides)  # type: ignore[arg-type]
