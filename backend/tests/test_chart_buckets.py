"""Tests for the chart bucket arithmetic.

The chart must cover the whole selected window. Before the aggregation was introduced it took the
newest 300 raw rows, which for a 24-hour range was about 25 minutes at the default interval.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, cast

import pytest
from sqlalchemy.dialects import postgresql

from app.repositories.ping_results import (
    DEFAULT_BUCKETS,
    bucket_width_seconds,
    latency_bucket_statement,
)

START = datetime(2026, 12, 11, 0, 0, tzinfo=UTC)


def test_the_chart_statement_compiles_for_postgresql() -> None:
    # The previous implementation called func.make_interval(secs=...), which raised before any SQL
    # was sent; this compiles the statement the repository actually executes.
    statement = latency_bucket_statement(
        1, start=START, end=START + timedelta(days=1), limit=DEFAULT_BUCKETS
    )
    compiled = cast(Any, statement).compile(
        dialect=cast(Any, postgresql.dialect)(), compile_kwargs={"literal_binds": True}
    )
    sql = str(compiled)

    assert "date_bin(" in sql
    assert "make_interval(" in sql
    assert "GROUP BY" in sql.upper()


def test_a_day_is_divided_into_the_requested_number_of_buckets() -> None:
    width = bucket_width_seconds(START, START + timedelta(hours=24), DEFAULT_BUCKETS)

    assert width == pytest.approx(24 * 60 * 60 / DEFAULT_BUCKETS)


def test_a_week_covers_the_whole_week() -> None:
    width = bucket_width_seconds(START, START + timedelta(days=7), DEFAULT_BUCKETS)

    assert width * DEFAULT_BUCKETS == pytest.approx(7 * 24 * 60 * 60)


def test_a_window_shorter_than_the_bucket_count_never_asks_for_zero_width() -> None:
    assert bucket_width_seconds(START, START + timedelta(seconds=10), 300) == 1.0


def test_a_bucket_count_below_one_is_refused() -> None:
    with pytest.raises(ValueError, match="at least one bucket"):
        bucket_width_seconds(START, START + timedelta(hours=1), 0)
