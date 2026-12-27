"""Unit tests for the evaluator's metric calculations."""

from datetime import UTC, datetime, timedelta

from app.models import AlertRule, ProbeSample
from app.monitor.alerts import _metric


def sample(now: datetime, seconds_ago: int, status: int, rtt_us: int | None = None) -> ProbeSample:
    return ProbeSample(
        target_id=1,
        worker_id=1,
        ts=now - timedelta(seconds=seconds_ago),
        status=status,
        rtt_us=rtt_us,
    )


def rule(metric: str, *, window: int = 180, minimum: int = 1) -> AlertRule:
    return AlertRule(
        name=f"rule-{metric}",
        metric=metric,
        operator="gt",
        threshold_value=1,
        window_seconds=window,
        min_samples=minimum,
        clear_window_seconds=60,
        severity="warning",
    )


def test_p95_and_jitter_are_exact_with_interpolation() -> None:
    now = datetime.now(UTC)
    samples = [
        sample(now, 40, 0, 10_000),
        sample(now, 30, 0, 20_000),
        sample(now, 20, 0, 30_000),
        sample(now, 10, 0, 40_000),
    ]

    p95 = _metric(rule("rtt_p95_us", minimum=4), samples, flap_count=0, now=now)
    jitter = _metric(rule("jitter_us", minimum=4), samples, flap_count=0, now=now)

    assert p95.value == 38_500
    assert p95.eligible is True
    assert jitter.value == 10_000


def test_loss_and_trailing_count_ignore_other_windows() -> None:
    now = datetime.now(UTC)
    samples = [
        sample(now, 30, 0, 10_000),
        sample(now, 20, 1),
        sample(now, 10, 1),
        sample(now, 0, 1),
    ]

    down = _metric(
        rule("consecutive_timeouts", window=30, minimum=3), samples, flap_count=0, now=now
    )
    loss = _metric(rule("loss_pct", window=120, minimum=4), samples, flap_count=0, now=now)

    assert down.value == 3
    assert down.eligible is True
    assert loss.value == 75


def test_flap_metric_uses_the_event_count_and_is_clearable_at_zero() -> None:
    now = datetime.now(UTC)
    samples = [sample(now, 10, 0, 1_000)]

    flapping = _metric(rule("flap_count_1h", window=3600), samples, flap_count=6, now=now)
    clear = _metric(rule("flap_count_1h", window=3600), samples, flap_count=0, now=now)

    assert (flapping.value, flapping.eligible) == (6, True)
    assert (clear.value, clear.eligible) == (0, True)
