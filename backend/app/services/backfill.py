"""Backfill the version 2 tables from legacy host and ping data.

The command runs in one database transaction. With `freeze=True` it first takes a
`SHARE ROW EXCLUSIVE` lock on the legacy tables (and ping partitions), blocking legacy writes during
the copy and checksum verification. This does not lock v2 telemetry; stop the service for a
consistent backfill and verification. The lock is released when the transaction commits or
rolls back.

The backfill is additive and idempotent:
- targets map to legacy hosts through `legacy_host_id`; samples use the natural
  `(target, worker, ts)` key and `DO NOTHING`;
- hourly rollups are upserted from `ping_hourly`; 1-minute rollups are recomputed from raw samples;
- legacy health events are replaced by the rows derived from `status_events`, marked `legacy-v1`.

The 1-minute and 1-hour rollups created from legacy data are intentionally partial: p95/p99 are
exact for 1-minute rollups, but jitter and the consecutive-loss maximum are not recomputed. 1-hour
p95/p99/jitter stay null because `ping_hourly` does not contain the samples needed to derive them.
New samples written after the cutover are handled by the ingestion task, not this backfill.
"""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, timedelta
from typing import Any, cast

from sqlalchemy import Table, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import ProbeSample

LEGACY_REASON = "legacy-v1"
DEFAULT_BATCH_SIZE = 5000
START_OF_DATA = datetime(1970, 1, 1, tzinfo=UTC)
_PARTITION_NAME = re.compile(r"^[A-Za-z0-9_]+$")


class BackfillError(RuntimeError):
    """The schema is missing or the verification did not match."""

    def __init__(self, message: str, report: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.report = report


class BackfillService:
    """Copy legacy rows and prove the copy with counts and checksums."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def run(
        self,
        *,
        batch_size: int = DEFAULT_BATCH_SIZE,
        freeze: bool = True,
        verify_only: bool = False,
    ) -> dict[str, Any]:
        """Backfill (or only verify) and return the report."""
        if batch_size < 1:
            raise ValueError("the batch size must be at least 1")

        await self._require_schema()
        if freeze:
            await self._freeze()

        if not verify_only:
            await self._copy_targets()
            await self._ensure_partitions()
            await self._copy_samples(batch_size=batch_size)
            await self._copy_rollups_1m()
            await self._copy_rollups_1h()
            await self._rebuild_health_events()
            await self._rebuild_states()

        report = await self._verify()
        if not report["ok"]:
            raise BackfillError("the backfill verification did not match the legacy data", report)
        return report

    async def _require_schema(self) -> None:
        tables = (
            "targets",
            "probe_workers",
            "probe_samples",
            "probe_rollups_1m",
            "probe_rollups_1h",
            "target_states",
            "target_health_events",
        )
        missing = []
        for table in tables:
            exists = await self._session.scalar(
                text("SELECT to_regclass(:name) IS NOT NULL"),
                {"name": f"public.{table}"},
            )
            if not exists:
                missing.append(table)
        if missing:
            raise BackfillError(
                "the version 2 schema is missing; run --migrate first: " + ", ".join(missing)
            )
        has_mapping = await self._session.scalar(
            text(
                "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = 'public' AND table_name = 'targets' "
                "AND column_name = 'legacy_host_id')"
            )
        )
        if not has_mapping:
            raise BackfillError(
                "the host-target mapping is missing; run --migrate to revision 0009"
            )

    async def _freeze(self) -> None:
        """Block writes to the legacy tables for the duration of this transaction."""
        await self._session.execute(
            text("LOCK TABLE hosts, ping_hourly, status_events IN SHARE ROW EXCLUSIVE MODE")
        )
        await self._session.execute(text("LOCK TABLE ping_results IN SHARE ROW EXCLUSIVE MODE"))
        partitions = (
            await self._session.execute(
                text(
                    "SELECT child.relname "
                    "FROM pg_inherits i "
                    "JOIN pg_class child ON child.oid = i.inhrelid "
                    "WHERE i.inhparent = 'ping_results'::regclass"
                )
            )
        ).scalars()
        for name in partitions:
            if not _PARTITION_NAME.match(name):
                raise BackfillError(f"unexpected ping partition name: {name!r}")
            await self._session.execute(text(f'LOCK TABLE "{name}" IN SHARE ROW EXCLUSIVE MODE'))

    async def _copy_targets(self) -> None:
        await self._session.execute(
            text(
                """
                UPDATE targets AS t
                SET legacy_host_id = h.id
                FROM hosts AS h
                WHERE t.legacy_host_id IS NULL
                  AND t.protocol = 'icmp'
                  AND t.host_or_ip = h.address
                  AND NOT EXISTS (
                      SELECT 1 FROM targets AS linked
                      WHERE linked.legacy_host_id = h.id
                  )
                """
            )
        )
        await self._session.execute(
            text(
                """
                UPDATE targets AS t
                SET name = h.name,
                    host_or_ip = h.address,
                    site = h.group_name,
                    notes = h.notes,
                    enabled = h.enabled,
                    updated_at = now()
                FROM hosts AS h
                WHERE t.legacy_host_id = h.id
                """
            )
        )
        await self._session.execute(
            text(
                """
                INSERT INTO targets
                    (name, host_or_ip, site, notes, protocol, port, interval_ms, timeout_ms,
                     payload_bytes, df_flag, dscp, dns_check_enabled, enabled, created_at,
                     updated_at, legacy_host_id)
                SELECT h.name, h.address, h.group_name, h.notes, 'icmp', NULL, 5000, 1000,
                       56, false, 0, false, h.enabled, h.created_at, h.updated_at, h.id
                FROM hosts AS h
                WHERE NOT EXISTS (
                    SELECT 1 FROM targets AS t WHERE t.legacy_host_id = h.id
                )
                """
            )
        )
        await self._session.execute(
            text(
                "SELECT setval("
                "pg_get_serial_sequence('targets', 'id'), "
                "GREATEST(COALESCE((SELECT max(id) FROM targets), 0), 1), "
                "(SELECT count(*) > 0 FROM targets))"
            )
        )

    async def _ensure_partitions(self) -> None:
        raw_range = (
            await self._session.execute(
                text(
                    "SELECT min(sent_at)::date AS first_day, max(sent_at)::date AS last_day "
                    "FROM ping_results"
                )
            )
        ).one()
        if raw_range.first_day is not None:
            day = raw_range.first_day
            while day <= raw_range.last_day:
                await self._session.execute(
                    text("SELECT create_probe_samples_partition(:day)"),
                    {"day": day},
                )
                await self._session.execute(
                    text("SELECT create_probe_rollups_1m_partition(:day)"),
                    {"day": day},
                )
                day += timedelta(days=1)

        hourly_range = (
            await self._session.execute(
                text(
                    "SELECT min(bucket_start)::date AS first_day, "
                    "max(bucket_start)::date AS last_day FROM ping_hourly"
                )
            )
        ).one()
        if hourly_range.first_day is not None:
            month = hourly_range.first_day.replace(day=1)
            last_month = hourly_range.last_day.replace(day=1)
            while month <= last_month:
                await self._session.execute(
                    text("SELECT create_probe_rollups_1h_partition(:month_start)"),
                    {"month_start": month},
                )
                month = _add_month(month)

    async def _copy_samples(self, *, batch_size: int) -> None:
        last_ts = START_OF_DATA
        last_id = 0
        while True:
            rows = (
                await self._session.execute(
                    text(
                        """
                        SELECT p.id, p.host_id, t.id AS target_id, p.sent_at,
                               p.outcome, p.rtt_ms, p.error
                        FROM ping_results AS p
                        JOIN targets AS t ON t.legacy_host_id = p.host_id
                        WHERE (p.sent_at, p.id) > (
                            CAST(:last_ts AS timestamptz),
                            CAST(:last_id AS bigint)
                        )
                        ORDER BY p.sent_at, p.id
                        LIMIT :batch
                        """
                    ),
                    {"last_ts": last_ts, "last_id": last_id, "batch": batch_size},
                )
            ).all()
            if not rows:
                return

            values = [self._sample_value(row) for row in rows]
            if values:
                statement = pg_insert(cast(Table, ProbeSample.__table__)).values(values)
                await self._session.execute(
                    statement.on_conflict_do_nothing(
                        index_elements=["target_id", "worker_id", "ts"]
                    )
                )

            last_ts = rows[-1].sent_at
            last_id = rows[-1].id

    @staticmethod
    def _sample_value(row: Any) -> dict[str, Any]:
        outcome = row.outcome
        if outcome == "reply" and row.rtt_ms is not None:
            status = 0
            rtt_us: int | None = int(float(row.rtt_ms) * 1000 + 0.5)
        elif outcome == "reply":
            # A reply without a measured RTT cannot satisfy the schema's ok/RTT rule.
            status = 2
            rtt_us = None
        elif outcome == "timeout":
            status = 1
            rtt_us = None
        else:
            status = 2
            rtt_us = None

        return {
            "target_id": row.target_id,
            "worker_id": 1,
            "ts": row.sent_at,
            "status": status,
            "rtt_us": rtt_us,
            "dns_lookup_us": None,
            "ttl": None,
            "icmp_type": None,
            "icmp_code": None,
            "error_detail": None if row.error is None else row.error[:128],
        }

    async def _copy_rollups_1m(self) -> None:
        await self._session.execute(
            text(
                """
                INSERT INTO probe_rollups_1m
                    (target_id, worker_id, bucket_start, sent_count, ok_count, loss_pct,
                     rtt_min_us, rtt_avg_us, rtt_p95_us, rtt_p99_us, rtt_max_us,
                     jitter_us, consecutive_loss_max)
                SELECT target_id, worker_id, date_trunc('minute', ts),
                       count(*),
                       count(*) FILTER (WHERE status = 0),
                       round(
                           ((count(*) - count(*) FILTER (WHERE status = 0))::numeric
                            / count(*) * 100),
                           3
                       ),
                       min(rtt_us) FILTER (WHERE status = 0),
                       round(
                           (avg(rtt_us) FILTER (WHERE status = 0))::numeric,
                           2
                       ),
                       (percentile_cont(0.95) WITHIN GROUP (ORDER BY rtt_us)
                           FILTER (WHERE status = 0))::integer,
                       (percentile_cont(0.99) WITHIN GROUP (ORDER BY rtt_us)
                           FILTER (WHERE status = 0))::integer,
                       max(rtt_us) FILTER (WHERE status = 0),
                       NULL,
                       0
                FROM probe_samples
                WHERE worker_id = 1
                  AND target_id IN (SELECT id FROM targets WHERE legacy_host_id IS NOT NULL)
                GROUP BY target_id, worker_id, date_trunc('minute', ts)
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
            )
        )

    async def _copy_rollups_1h(self) -> None:
        await self._session.execute(
            text(
                """
                INSERT INTO probe_rollups_1h
                    (target_id, worker_id, bucket_start, sent_count, ok_count, loss_pct,
                     rtt_min_us, rtt_avg_us, rtt_p95_us, rtt_p99_us, rtt_max_us,
                     jitter_us, consecutive_loss_max)
                SELECT t.id, 1, h.bucket_start, h.sent, h.received,
                       round(
                           ((h.sent - h.received)::numeric / NULLIF(h.sent, 0) * 100),
                           3
                       ),
                       round(h.min_rtt_ms * 1000)::integer,
                       CASE WHEN h.received > 0
                            THEN round((h.sum_rtt_ms * 1000 / h.received)::numeric, 2)
                            ELSE NULL END,
                       NULL, NULL,
                       round(h.max_rtt_ms * 1000)::integer,
                       NULL, 0
                FROM ping_hourly AS h
                JOIN targets AS t ON t.legacy_host_id = h.host_id
                WHERE h.sent > 0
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
            )
        )

    async def _rebuild_health_events(self) -> None:
        await self._session.execute(
            text("DELETE FROM target_health_events WHERE reason = :reason"),
            {"reason": LEGACY_REASON},
        )
        await self._session.execute(
            text(
                """
                INSERT INTO target_health_events
                    (target_id, worker_id, from_state, to_state, at, reason)
                SELECT t.id, 1, 'up', 'down', e.down_at, :reason
                FROM status_events AS e
                JOIN targets AS t ON t.legacy_host_id = e.host_id
                UNION ALL
                SELECT t.id, 1, 'down', 'up', e.up_at, :reason
                FROM status_events AS e
                JOIN targets AS t ON t.legacy_host_id = e.host_id
                WHERE e.up_at IS NOT NULL
                """
            ),
            {"reason": LEGACY_REASON},
        )

    async def _rebuild_states(self) -> None:
        await self._session.execute(
            text(
                """
                INSERT INTO target_states
                    (target_id, worker_id, health_state, state_since, last_rtt_us,
                     current_loss_streak, flap_count_1h, last_sample_at, updated_at)
                SELECT
                    t.id,
                    1,
                    CASE
                        WHEN NOT t.enabled THEN 'unknown'
                        WHEN EXISTS (
                            SELECT 1 FROM status_events e
                            WHERE e.host_id = t.legacy_host_id AND e.up_at IS NULL
                        ) THEN 'down'
                        ELSE 'up'
                    END,
                    COALESCE(
                        (
                            SELECT e.down_at FROM status_events e
                            WHERE e.host_id = t.legacy_host_id AND e.up_at IS NULL
                            ORDER BY e.down_at DESC LIMIT 1
                        ),
                        (
                            SELECT max(s.ts) FROM probe_samples s
                            WHERE s.target_id = t.id AND s.worker_id = 1
                        ),
                        now()
                    ),
                    (
                        SELECT s.rtt_us FROM probe_samples s
                        WHERE s.target_id = t.id AND s.worker_id = 1
                        ORDER BY s.ts DESC LIMIT 1
                    ),
                    0,
                    (
                        SELECT count(*) FROM target_health_events h
                        WHERE h.target_id = t.id
                          AND h.at >= now() - interval '1 hour'
                    ),
                    (
                        SELECT max(s.ts) FROM probe_samples s
                        WHERE s.target_id = t.id AND s.worker_id = 1
                    ),
                    now()
                FROM targets t
                WHERE t.legacy_host_id IS NOT NULL
                ON CONFLICT (target_id, worker_id) DO UPDATE SET
                    health_state = EXCLUDED.health_state,
                    state_since = EXCLUDED.state_since,
                    last_rtt_us = EXCLUDED.last_rtt_us,
                    current_loss_streak = EXCLUDED.current_loss_streak,
                    flap_count_1h = EXCLUDED.flap_count_1h,
                    last_sample_at = EXCLUDED.last_sample_at,
                    updated_at = EXCLUDED.updated_at
                """
            )
        )

    async def _verify(self) -> dict[str, Any]:
        counts = {
            "targets": await self._pair(
                "SELECT count(*) FROM hosts",
                "SELECT count(*) FROM targets WHERE legacy_host_id IS NOT NULL",
            ),
            "samples": await self._pair(
                "SELECT count(*) FROM ping_results",
                "SELECT count(*) FROM probe_samples s JOIN targets t ON t.id = s.target_id "
                "WHERE s.worker_id = 1 AND t.legacy_host_id IS NOT NULL",
            ),
            "rollups_1m": await self._pair(
                "SELECT count(*) FROM ("
                "SELECT DISTINCT host_id, date_trunc('minute', sent_at) "
                "FROM ping_results) AS legacy_buckets",
                "SELECT count(*) FROM probe_rollups_1m r JOIN targets t ON t.id = r.target_id "
                "WHERE r.worker_id = 1 AND t.legacy_host_id IS NOT NULL",
            ),
            "rollups_1h": await self._pair(
                "SELECT count(*) FROM ping_hourly WHERE sent > 0",
                "SELECT count(*) FROM probe_rollups_1h r JOIN targets t ON t.id = r.target_id "
                "WHERE r.worker_id = 1 AND t.legacy_host_id IS NOT NULL",
            ),
            "health_events": await self._pair(
                "SELECT count(*) + count(up_at) FROM status_events",
                "SELECT count(*) FROM target_health_events "
                "WHERE worker_id = 1 AND reason = 'legacy-v1' "
                "AND target_id IN (SELECT id FROM targets WHERE legacy_host_id IS NOT NULL)",
            ),
            "target_states": await self._pair(
                "SELECT count(*) FROM hosts",
                "SELECT count(*) FROM target_states s JOIN targets t ON t.id = s.target_id "
                "WHERE s.worker_id = 1 AND t.legacy_host_id IS NOT NULL",
            ),
        }

        checksums = {
            "addresses": await self._checksum_pair(
                """
                SELECT md5(COALESCE(string_agg(md5(
                    id::text || '|' || address
                ), '' ORDER BY id), ''))
                FROM hosts
                """,
                """
                SELECT md5(COALESCE(string_agg(md5(
                    legacy_host_id::text || '|' || host_or_ip
                ), '' ORDER BY legacy_host_id), ''))
                FROM targets
                WHERE legacy_host_id IS NOT NULL
                """,
            ),
            "settings": await self._checksum_pair(
                """
                SELECT md5(COALESCE(string_agg(md5(
                    id::text || '|' || name || '|' || COALESCE(group_name, '') || '|' ||
                    COALESCE(notes, '') || '|' || enabled::text
                ), '' ORDER BY id), ''))
                FROM hosts
                """,
                """
                SELECT md5(COALESCE(string_agg(md5(
                    legacy_host_id::text || '|' || name || '|' || COALESCE(site, '') || '|' ||
                    COALESCE(notes, '') || '|' || enabled::text
                ), '' ORDER BY legacy_host_id), ''))
                FROM targets
                WHERE legacy_host_id IS NOT NULL
                """,
            ),
            "states": await self._checksum_pair(
                """
                SELECT md5(COALESCE(string_agg(md5(
                    h.id::text || '|' ||
                    CASE WHEN NOT h.enabled THEN 'unknown'
                         WHEN EXISTS (
                             SELECT 1 FROM status_events e
                             WHERE e.host_id = h.id AND e.up_at IS NULL
                         ) THEN 'down'
                         ELSE 'up' END
                ), '' ORDER BY h.id), ''))
                FROM hosts h
                """,
                """
                SELECT md5(COALESCE(string_agg(md5(
                    t.legacy_host_id::text || '|' || s.health_state
                ), '' ORDER BY t.legacy_host_id), ''))
                FROM targets t
                JOIN target_states s ON s.target_id = t.id AND s.worker_id = 1
                WHERE t.legacy_host_id IS NOT NULL
                """,
            ),
            "samples": await self._checksum_pair(
                _SAMPLE_LEGACY_CHECKSUM,
                _SAMPLE_V2_CHECKSUM,
            ),
            "rollups_1h": await self._checksum_pair(
                _HOURLY_LEGACY_CHECKSUM,
                _HOURLY_V2_CHECKSUM,
            ),
            "health_events": await self._checksum_pair(
                _EVENTS_LEGACY_CHECKSUM,
                _EVENTS_V2_CHECKSUM,
            ),
        }

        ok = all(pair[0] == pair[1] for pair in counts.values()) and all(
            pair[0] == pair[1] for pair in checksums.values()
        )
        return {
            "ok": ok,
            "counts": {name: {"legacy": pair[0], "v2": pair[1]} for name, pair in counts.items()},
            "checksums": {
                name: {"legacy": pair[0], "v2": pair[1]} for name, pair in checksums.items()
            },
        }

    async def _pair(self, legacy_sql: str, v2_sql: str) -> tuple[int, int]:
        legacy = await self._session.scalar(text(legacy_sql))
        v2 = await self._session.scalar(text(v2_sql))
        return int(legacy or 0), int(v2 or 0)

    async def _checksum_pair(self, legacy_sql: str, v2_sql: str) -> tuple[str, str]:
        legacy = await self._session.scalar(text(legacy_sql))
        v2 = await self._session.scalar(text(v2_sql))
        return str(legacy or ""), str(v2 or "")


def _add_month(day: date) -> date:
    year = day.year + (1 if day.month == 12 else 0)
    month = 1 if day.month == 12 else day.month + 1
    return date(year, month, 1)


_SAMPLE_LEGACY_CHECKSUM = """
SELECT md5(COALESCE(string_agg(md5(
    host_id::text || '|' ||
    to_char(sent_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    (CASE
        WHEN outcome = 'reply' AND rtt_ms IS NOT NULL THEN 0
        WHEN outcome = 'timeout' THEN 1
        ELSE 2
    END)::text || '|' ||
    COALESCE(
        (CASE WHEN outcome = 'reply' AND rtt_ms IS NOT NULL
              THEN round(rtt_ms * 1000)::bigint END)::text,
        ''
    ) || '|' ||
    COALESCE(left(error, 128), '')
), '' ORDER BY host_id, sent_at), ''))
FROM ping_results
"""


_SAMPLE_V2_CHECKSUM = """
SELECT md5(COALESCE(string_agg(md5(
    t.legacy_host_id::text || '|' ||
    to_char(ts AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    status::text || '|' ||
    COALESCE(rtt_us::text, '') || '|' ||
    COALESCE(error_detail, '')
), '' ORDER BY t.legacy_host_id, ts), ''))
FROM probe_samples s
JOIN targets t ON t.id = s.target_id
WHERE s.worker_id = 1 AND t.legacy_host_id IS NOT NULL
"""


_HOURLY_LEGACY_CHECKSUM = """
SELECT md5(COALESCE(string_agg(md5(
    host_id::text || '|' ||
    to_char(bucket_start AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    sent::text || '|' || received::text || '|' ||
    round((sent - received)::numeric / NULLIF(sent, 0) * 100, 3)::text || '|' ||
    round(min_rtt_ms * 1000)::integer::text || '|' ||
    round(max_rtt_ms * 1000)::integer::text || '|' ||
    COALESCE(
        (CASE WHEN received > 0
              THEN round((sum_rtt_ms * 1000 / received)::numeric, 2) END)::text,
        ''
    )
), '' ORDER BY host_id, bucket_start), ''))
FROM ping_hourly
WHERE sent > 0
"""


_HOURLY_V2_CHECKSUM = """
SELECT md5(COALESCE(string_agg(md5(
    t.legacy_host_id::text || '|' ||
    to_char(bucket_start AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    sent_count::text || '|' || ok_count::text || '|' ||
    loss_pct::text || '|' ||
    rtt_min_us::text || '|' || rtt_max_us::text || '|' ||
    COALESCE(rtt_avg_us::text, '')
), '' ORDER BY t.legacy_host_id, bucket_start), ''))
FROM probe_rollups_1h r
JOIN targets t ON t.id = r.target_id
WHERE r.worker_id = 1 AND t.legacy_host_id IS NOT NULL
"""


_EVENTS_LEGACY_CHECKSUM = """
SELECT md5(COALESCE(string_agg(md5(
    host_id::text || '|' ||
    to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    from_state || '|' || to_state
), '' ORDER BY host_id, at), ''))
FROM (
    SELECT host_id, down_at AS at, 'up'::text AS from_state, 'down'::text AS to_state
    FROM status_events
    UNION ALL
    SELECT host_id, up_at AS at, 'down'::text, 'up'::text
    FROM status_events
    WHERE up_at IS NOT NULL
) AS legacy_events
"""


_EVENTS_V2_CHECKSUM = """
SELECT md5(COALESCE(string_agg(md5(
    t.legacy_host_id::text || '|' ||
    to_char(at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US') || '|' ||
    from_state || '|' || to_state
), '' ORDER BY t.legacy_host_id, at), ''))
FROM target_health_events e
JOIN targets t ON t.id = e.target_id
WHERE e.worker_id = 1 AND e.reason = 'legacy-v1' AND t.legacy_host_id IS NOT NULL
"""


__all__ = [
    "DEFAULT_BATCH_SIZE",
    "LEGACY_REASON",
    "BackfillError",
    "BackfillService",
]
