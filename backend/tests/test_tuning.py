"""Unit tests for profile defaults and target overrides."""

from decimal import Decimal

from app.models import AlertRule, Target
from app.monitor.tuning import auto_trace_cooldown, effective_trigger


def make_rule(**values: object) -> AlertRule:
    defaults: dict[str, object] = {
        "name": "Loss",
        "metric": "loss_pct",
        "operator": "gt",
        "threshold_value": Decimal("3"),
        "window_seconds": 60,
        "min_samples": 10,
        "clear_window_seconds": 60,
        "severity": "warning",
    }
    defaults.update(values)
    return AlertRule(**defaults)


def test_noisy_profile_raises_loss_floor_and_sample_minimum() -> None:
    target = Target(name="noisy", host_or_ip="10.0.0.1", auto_trace_profile="noisy")
    rule = make_rule()

    effective = effective_trigger(target, rule)

    assert effective.threshold == 10
    assert effective.window_seconds == 120
    assert effective.min_samples == 30


def test_target_override_wins_over_profile() -> None:
    target = Target(
        name="override",
        host_or_ip="10.0.0.2",
        auto_trace_profile="noisy",
        alert_overrides_json={
            "loss_pct": {"threshold": 50, "window_seconds": 300, "min_samples": 5}
        },
    )
    rule = make_rule()

    effective = effective_trigger(target, rule)

    assert effective.threshold == 50
    assert effective.window_seconds == 300
    assert effective.min_samples == 5


def test_auto_trace_cooldown_is_clamped() -> None:
    target = Target(
        name="cooldown",
        host_or_ip="10.0.0.3",
        alert_overrides_json={"auto_trace_cooldown_s": 60},
    )
    assert auto_trace_cooldown(target) == 300
    target.alert_overrides_json = {"auto_trace_cooldown_s": 5000}
    assert auto_trace_cooldown(target) == 900
