"""Per-target trigger profiles and validated alert overrides."""

from __future__ import annotations

from dataclasses import dataclass

from app.models import AlertRule, Target

PROFILE_DEFAULTS: dict[str, dict[str, dict[str, float | int]]] = {
    "clean": {
        "warning": {
            "loss_pct": 3,
            "loss_window_s": 60,
            "loss_min_samples": 20,
            "consecutive_timeouts": 3,
            "rtt_baseline_multiplier": 2,
        },
        "critical": {
            "loss_pct": 15,
            "loss_window_s": 120,
            "loss_min_samples": 20,
            "consecutive_timeouts": 5,
        },
    },
    "noisy": {
        "warning": {
            "loss_pct": 10,
            "loss_window_s": 120,
            "loss_min_samples": 30,
            "consecutive_timeouts": 5,
            "rtt_baseline_multiplier": 3,
            "rtt_floor_us": 100_000,
        },
        "critical": {
            "loss_pct": 25,
            "loss_window_s": 180,
            "loss_min_samples": 30,
            "consecutive_timeouts": 10,
        },
    },
}


@dataclass(frozen=True, slots=True)
class EffectiveTrigger:
    threshold: float
    window_seconds: int
    min_samples: int
    baseline_multiplier: float | None


def effective_trigger(target: Target, rule: AlertRule) -> EffectiveTrigger:
    """Apply an explicit target override, else the target profile, else the rule."""
    metric = rule.metric
    threshold = float(rule.threshold_value)
    window = int(rule.window_seconds)
    minimum = int(rule.min_samples)
    baseline = float(rule.baseline_multiplier) if rule.baseline_multiplier is not None else None

    overrides = target.alert_overrides_json if isinstance(target.alert_overrides_json, dict) else {}
    explicit = overrides.get(metric)
    if isinstance(explicit, dict):
        threshold = _number(explicit.get("threshold"), threshold)
        window = int(_number(explicit.get("window_seconds"), window))
        minimum = int(_number(explicit.get("min_samples"), minimum))
        baseline = _optional_number(explicit.get("baseline_multiplier"), baseline)
        return EffectiveTrigger(threshold, max(window, 10), max(minimum, 1), baseline)

    profile = PROFILE_DEFAULTS.get(target.auto_trace_profile, {}).get(rule.severity, {})
    if metric == "loss_pct":
        threshold = _number(profile.get("loss_pct"), threshold)
        window = int(_number(profile.get("loss_window_s"), window))
        minimum = int(_number(profile.get("loss_min_samples"), minimum))
    elif metric == "consecutive_timeouts" and "consecutive_timeouts" in profile:
        threshold = _number(profile["consecutive_timeouts"], threshold)
    elif metric == "rtt_p95_us":
        baseline = _optional_number(profile.get("rtt_baseline_multiplier"), baseline)
        floor = _optional_number(profile.get("rtt_floor_us"), None)
        if floor is not None:
            threshold = max(threshold, floor)
    return EffectiveTrigger(threshold, window, minimum, baseline)


def auto_trace_cooldown(target: Target) -> int:
    overrides = target.alert_overrides_json if isinstance(target.alert_overrides_json, dict) else {}
    value = _number(overrides.get("auto_trace_cooldown_s"), 600)
    return min(max(int(value), 300), 900)


def _number(value: object, fallback: float | int) -> float:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return float(fallback)


def _optional_number(value: object, fallback: float | None) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return fallback


__all__ = ["EffectiveTrigger", "auto_trace_cooldown", "effective_trigger"]
