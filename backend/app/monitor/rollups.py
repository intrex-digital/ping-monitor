"""Exact 1-minute and 1-hour rollups.

Rollups are recomputed from raw samples rather than maintained incrementally, because a minute at a
5-second interval holds only about 12 rows and exact p95/p99 are cheap. A late sample therefore
recomputes its 1-minute bucket and, while the hour is open, the 1-hour bucket. A closed hour is
sealed once and never rewritten; a later sample still corrects the 1-minute bucket.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

MINUTE = timedelta(minutes=1)
HOUR = timedelta(hours=1)
#: An hour is sealed one minute after it closes, so its last samples can arrive first.
SEAL_GRACE = timedelta(seconds=60)


@dataclass(frozen=True, slots=True)
class Bucket:
    """One target/worker/bucket to recompute."""

    target_id: int
    worker_id: int
    bucket_start: datetime


def minute_bucket(moment: datetime) -> datetime:
    """Floor a timestamp to its UTC minute."""
    return moment.astimezone(UTC).replace(second=0, microsecond=0)


def hour_bucket(moment: datetime) -> datetime:
    """Floor a timestamp to its UTC hour."""
    return moment.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


class RollupBuilder:
    """Recompute exact aggregates from `probe_samples`."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def rebuild_minutes(self, buckets: Sequence[Bucket]) -> None:
        await self._rebuild(buckets, size="1 minute")

    async def rebuild_hours(self, buckets: Sequence[Bucket], *, seal: bool) -> None:
        if not buckets:
            return
        await self._rebuild(
            buckets,
            size="1 hour",
            seal=seal,
        )

    async def seal_due(
        self, *, now: datetime, lookback: timedelta = timedelta(hours=2)
    ) -> list[Bucket]:
        """Seal closed, unsealed hours that still have raw samples in the lookback."""
        moment = now.astimezone(UTC)
        rows = (
            await self._session.execute(
                text(
                    """
                    SELECT DISTINCT p.target_id, p.worker_id, date_trunc('hour', p.ts)
                    FROM probe_samples p
                    WHERE p.ts >= :since AND p.ts < :now
                      AND NOT EXISTS (
                          SELECT 1 FROM probe_rollups_1h r
                          WHERE r.target_id = p.target_id
                            AND r.worker_id = p.worker_id
                            AND r.bucket_start = date_trunc('hour', p.ts)
                            AND r.sealed_at IS NOT NULL
                      )
                    """
                ),
                {"since": moment - lookback, "now": moment},
            )
        ).all()
        due = [
            Bucket(row[0], row[1], row[2]) for row in rows if row[2] + HOUR + SEAL_GRACE <= moment
        ]
        if due:
            await self.rebuild_hours(due, seal=True)
        return due

    async def _rebuild(
        self,
        buckets: Sequence[Bucket],
        *,
        size: str,
        seal: bool = False,
    ) -> None:
        if not buckets:
            return

        targets = [bucket.target_id for bucket in buckets]
        workers = [bucket.worker_id for bucket in buckets]
        starts = [bucket.bucket_start for bucket in buckets]
        parameters = {"targets": targets, "workers": workers, "buckets": starts}

        if size == "1 minute":
            statement = _MINUTE_SQL
        else:
            statement = _HOUR_SQL
            parameters["seal"] = seal

        await self._session.execute(text(statement), parameters)


def _in_clause(column: str, size: str) -> str:
    """The raw-sample window for a bucket; `size` is a trusted internal constant."""
    return f"{column} >= b.bucket_start AND {column} < b.bucket_start + interval '{size}'"


_MINUTE_SQL = f"""
WITH buckets AS (
    SELECT * FROM unnest(
        CAST(:targets AS bigint[]),
        CAST(:workers AS integer[]),
        CAST(:buckets AS timestamptz[])
    ) AS b(target_id, worker_id, bucket_start)
),
raw AS (
    SELECT b.target_id, b.worker_id, b.bucket_start, p.ts, p.status, p.rtt_us
    FROM buckets b
    JOIN probe_samples p
      ON p.target_id = b.target_id
     AND p.worker_id = b.worker_id
     AND {_in_clause("p.ts", "1 minute")}
),
jitter AS (
    SELECT target_id, worker_id, bucket_start,
           round(avg(abs(rtt_us - previous))::numeric)::integer AS value
    FROM (
        SELECT target_id, worker_id, bucket_start, rtt_us,
               lag(rtt_us) OVER (
                   PARTITION BY target_id, worker_id, bucket_start ORDER BY ts
               ) AS previous
        FROM raw
        WHERE status = 0
    ) AS ok
    WHERE previous IS NOT NULL
    GROUP BY target_id, worker_id, bucket_start
),
marked AS (
    SELECT target_id, worker_id, bucket_start, status,
           row_number() OVER (
               PARTITION BY target_id, worker_id, bucket_start ORDER BY ts
           ) AS rn
    FROM raw
),
grouped AS (
    SELECT target_id, worker_id, bucket_start, status,
           rn - row_number() OVER (
               PARTITION BY target_id, worker_id, bucket_start, status ORDER BY rn
           ) AS grp
    FROM marked
),
runs AS (
    SELECT target_id, worker_id, bucket_start, count(*) AS length
    FROM grouped
    WHERE status <> 0
    GROUP BY target_id, worker_id, bucket_start, grp
),
longest AS (
    SELECT target_id, worker_id, bucket_start, max(length) AS value
    FROM runs
    GROUP BY target_id, worker_id, bucket_start
)
INSERT INTO probe_rollups_1m
    (target_id, worker_id, bucket_start, sent_count, ok_count, loss_pct,
     rtt_min_us, rtt_avg_us, rtt_p95_us, rtt_p99_us, rtt_max_us, jitter_us,
     consecutive_loss_max)
SELECT
    b.target_id, b.worker_id, b.bucket_start,
    count(raw.status),
    count(*) FILTER (WHERE raw.status = 0),
    COALESCE(round(
        (count(raw.status) - count(*) FILTER (WHERE raw.status = 0))::numeric
        / NULLIF(count(raw.status), 0) * 100, 3
    ), 0),
    min(raw.rtt_us) FILTER (WHERE raw.status = 0),
    round((avg(raw.rtt_us) FILTER (WHERE raw.status = 0))::numeric, 2),
    (percentile_cont(0.95) WITHIN GROUP (ORDER BY raw.rtt_us)
        FILTER (WHERE raw.status = 0))::integer,
    (percentile_cont(0.99) WITHIN GROUP (ORDER BY raw.rtt_us)
        FILTER (WHERE raw.status = 0))::integer,
    max(raw.rtt_us) FILTER (WHERE raw.status = 0),
    j.value,
    COALESCE(l.value, 0)
FROM buckets b
LEFT JOIN raw ON raw.target_id = b.target_id
             AND raw.worker_id = b.worker_id
             AND raw.bucket_start = b.bucket_start
LEFT JOIN jitter j ON j.target_id = b.target_id
                   AND j.worker_id = b.worker_id
                   AND j.bucket_start = b.bucket_start
LEFT JOIN longest l ON l.target_id = b.target_id
                    AND l.worker_id = b.worker_id
                    AND l.bucket_start = b.bucket_start
GROUP BY b.target_id, b.worker_id, b.bucket_start, j.value, l.value
ON CONFLICT (target_id, worker_id, bucket_start) DO UPDATE SET
    sent_count = EXCLUDED.sent_count,
    ok_count = EXCLUDED.ok_count,
    loss_pct = EXCLUDED.loss_pct,
    rtt_min_us = EXCLUDED.rtt_min_us,
    rtt_avg_us = EXCLUDED.rtt_avg_us,
    rtt_p95_us = EXCLUDED.rtt_p95_us,
    rtt_p99_us = EXCLUDED.rtt_p99_us,
    rtt_max_us = EXCLUDED.rtt_max_us,
    jitter_us = EXCLUDED.jitter_us,
    consecutive_loss_max = EXCLUDED.consecutive_loss_max
"""


_HOUR_SQL = f"""
WITH buckets AS (
    SELECT * FROM unnest(
        CAST(:targets AS bigint[]),
        CAST(:workers AS integer[]),
        CAST(:buckets AS timestamptz[])
    ) AS b(target_id, worker_id, bucket_start)
),
raw AS (
    SELECT b.target_id, b.worker_id, b.bucket_start, p.ts, p.status, p.rtt_us
    FROM buckets b
    JOIN probe_samples p
      ON p.target_id = b.target_id
     AND p.worker_id = b.worker_id
     AND {_in_clause("p.ts", "1 hour")}
),
jitter AS (
    SELECT target_id, worker_id, bucket_start,
           round(avg(abs(rtt_us - previous))::numeric)::integer AS value
    FROM (
        SELECT target_id, worker_id, bucket_start, rtt_us,
               lag(rtt_us) OVER (
                   PARTITION BY target_id, worker_id, bucket_start ORDER BY ts
               ) AS previous
        FROM raw
        WHERE status = 0
    ) AS ok
    WHERE previous IS NOT NULL
    GROUP BY target_id, worker_id, bucket_start
),
marked AS (
    SELECT target_id, worker_id, bucket_start, status,
           row_number() OVER (
               PARTITION BY target_id, worker_id, bucket_start ORDER BY ts
           ) AS rn
    FROM raw
),
grouped AS (
    SELECT target_id, worker_id, bucket_start, status,
           rn - row_number() OVER (
               PARTITION BY target_id, worker_id, bucket_start, status ORDER BY rn
           ) AS grp
    FROM marked
),
runs AS (
    SELECT target_id, worker_id, bucket_start, count(*) AS length
    FROM grouped
    WHERE status <> 0
    GROUP BY target_id, worker_id, bucket_start, grp
),
longest AS (
    SELECT target_id, worker_id, bucket_start, max(length) AS value
    FROM runs
    GROUP BY target_id, worker_id, bucket_start
)
INSERT INTO probe_rollups_1h
    (target_id, worker_id, bucket_start, sent_count, ok_count, loss_pct,
     rtt_min_us, rtt_avg_us, rtt_p95_us, rtt_p99_us, rtt_max_us, jitter_us,
     consecutive_loss_max, sealed_at)
SELECT
    b.target_id, b.worker_id, b.bucket_start,
    count(raw.status),
    count(*) FILTER (WHERE raw.status = 0),
    COALESCE(round(
        (count(raw.status) - count(*) FILTER (WHERE raw.status = 0))::numeric
        / NULLIF(count(raw.status), 0) * 100, 3
    ), 0),
    min(raw.rtt_us) FILTER (WHERE raw.status = 0),
    round((avg(raw.rtt_us) FILTER (WHERE raw.status = 0))::numeric, 2),
    (percentile_cont(0.95) WITHIN GROUP (ORDER BY raw.rtt_us)
        FILTER (WHERE raw.status = 0))::integer,
    (percentile_cont(0.99) WITHIN GROUP (ORDER BY raw.rtt_us)
        FILTER (WHERE raw.status = 0))::integer,
    max(raw.rtt_us) FILTER (WHERE raw.status = 0),
    j.value,
    COALESCE(l.value, 0),
    CASE WHEN :seal THEN now() ELSE NULL END
FROM buckets b
LEFT JOIN raw ON raw.target_id = b.target_id
             AND raw.worker_id = b.worker_id
             AND raw.bucket_start = b.bucket_start
LEFT JOIN jitter j ON j.target_id = b.target_id
                   AND j.worker_id = b.worker_id
                   AND j.bucket_start = b.bucket_start
LEFT JOIN longest l ON l.target_id = b.target_id
                    AND l.worker_id = b.worker_id
                    AND l.bucket_start = b.bucket_start
GROUP BY b.target_id, b.worker_id, b.bucket_start, j.value, l.value
ON CONFLICT (target_id, worker_id, bucket_start) DO UPDATE SET
    sent_count = EXCLUDED.sent_count,
    ok_count = EXCLUDED.ok_count,
    loss_pct = EXCLUDED.loss_pct,
    rtt_min_us = EXCLUDED.rtt_min_us,
    rtt_avg_us = EXCLUDED.rtt_avg_us,
    rtt_p95_us = EXCLUDED.rtt_p95_us,
    rtt_p99_us = EXCLUDED.rtt_p99_us,
    rtt_max_us = EXCLUDED.rtt_max_us,
    jitter_us = EXCLUDED.jitter_us,
    consecutive_loss_max = EXCLUDED.consecutive_loss_max,
    sealed_at = CASE WHEN :seal THEN now() ELSE probe_rollups_1h.sealed_at END
WHERE probe_rollups_1h.sealed_at IS NULL
"""


__all__ = [
    "HOUR",
    "MINUTE",
    "SEAL_GRACE",
    "Bucket",
    "RollupBuilder",
    "hour_bucket",
    "minute_bucket",
]
