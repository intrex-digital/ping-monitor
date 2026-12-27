"""Validation and graph-safety tests for alert configuration."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.schemas.alert_config import AlertRuleWrite, MaintenanceWindowWrite
from app.services.alert_config import _would_create_dependency_cycle


def test_dependency_graph_rejects_only_edges_that_close_a_cycle() -> None:
    edges = [(2, 1), (3, 2)]

    assert _would_create_dependency_cycle(1, 3, edges)
    assert not _would_create_dependency_cycle(4, 3, edges)


def test_alert_rule_rejects_a_blank_name() -> None:
    with pytest.raises(ValidationError, match="Enter a name for the rule"):
        AlertRuleWrite(
            name=" ",
            metric="loss_pct",
            operator="gt",
            threshold_value=10,
            window_seconds=60,
            min_samples=5,
            clear_window_seconds=60,
            severity="warning",
        )


def test_maintenance_window_requires_timezone_and_valid_scope() -> None:
    starts = datetime.now(UTC)
    with pytest.raises(ValidationError, match="timezone"):
        MaintenanceWindowWrite(
            name="maintenance",
            starts_at=starts.replace(tzinfo=None),
            ends_at=starts + timedelta(minutes=1),
        )
    with pytest.raises(ValidationError, match="Choose a target"):
        MaintenanceWindowWrite(
            name="maintenance",
            starts_at=starts,
            ends_at=starts + timedelta(minutes=1),
            target_id=1,
            site="lab",
        )
