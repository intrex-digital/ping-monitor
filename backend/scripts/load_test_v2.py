"""Synthetic v2 load harness for the 500-target capacity test.

This does not send packets. It generates synthetic samples at a simulated timeline and runs the
real `IngestionService`, rollup builder and (optionally) `AlertEvaluator`, so the database and
aggregation cost can be measured without a 500-host network.

Examples:

    python scripts/load_test_v2.py --targets 500 --duration-hours 24 --speed 60
    python scripts/load_test_v2.py --targets 50 --duration-minutes 5 --no-evaluate

`--speed` is simulated seconds per real second; 1 is real time. A full 24-hour run at speed 1
takes a day, which is the point of the soak test. Use `--keep` to inspect the generated rows.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, text

from app.core.database import get_session_factory, session_scope
from app.models import Target
from app.monitor.alerts import AlertEvaluator
from app.monitor.ingest import IngestedSample, IngestionService


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]


async def run(args: argparse.Namespace) -> dict[str, object]:
    factory = get_session_factory()
    run_id = uuid.uuid4().hex[:8]
    duration = timedelta(hours=args.duration_hours, minutes=args.duration_minutes)
    interval = timedelta(seconds=args.interval)
    now = datetime.now(UTC)
    start = now - duration
    ticks = max(int(duration.total_seconds() / args.interval), 1)

    async with session_scope(factory) as session:
        targets = [
            Target(
                name=f"load-{run_id}-{index:04d}",
                host_or_ip=f"10.250.{index // 250}.{index % 250 + 1}",
                interval_ms=args.interval * 1000,
            )
            for index in range(args.targets)
        ]
        session.add_all(targets)
        await session.flush()
        target_ids = [target.id for target in targets]

    service = IngestionService()
    evaluator = AlertEvaluator()
    ingest_seconds: list[float] = []
    evaluate_seconds: list[float] = []
    sample_count = 0
    started_real = time.perf_counter()

    try:
        for tick in range(ticks):
            moment = start + interval * tick
            samples: list[IngestedSample] = []
            for target_id in target_ids:
                failed = random.random() < args.failure_rate
                samples.append(
                    IngestedSample(
                        target_id=target_id,
                        worker_id=1,
                        ts=moment,
                        status=1 if failed else 0,
                        rtt_us=None if failed else random.randint(1_000, 80_000),
                    )
                )
            begin = time.perf_counter()
            async with session_scope(factory) as session:
                await service.ingest(session, samples, now=moment)
            ingest_seconds.append(time.perf_counter() - begin)
            sample_count += len(samples)

            if args.evaluate and tick % max(args.evaluate_every // args.interval, 1) == 0:
                begin = time.perf_counter()
                async with session_scope(factory) as session:
                    await evaluator.evaluate(session, now=moment)
                evaluate_seconds.append(time.perf_counter() - begin)

            if args.speed > 0:
                await asyncio.sleep(max(1.0 / args.speed, 0.0))

        elapsed = time.perf_counter() - started_real
        return {
            "targets": args.targets,
            "samples": sample_count,
            "ticks": ticks,
            "simulated_hours": duration.total_seconds() / 3600,
            "real_seconds": round(elapsed, 2),
            "samples_per_second": round(sample_count / elapsed, 1) if elapsed else 0,
            "ingest_p95_seconds": round(_p95(ingest_seconds), 4),
            "ingest_max_seconds": round(max(ingest_seconds, default=0), 4),
            "evaluate_p95_seconds": round(_p95(evaluate_seconds), 4),
            "evaluate_max_seconds": round(max(evaluate_seconds, default=0), 4),
        }
    finally:
        if not args.keep:
            async with session_scope(factory) as session:
                await session.execute(
                    text(
                        "DELETE FROM alert_incidents WHERE target_id IN "
                        "(SELECT id FROM targets WHERE name LIKE :prefix)"
                    ),
                    {"prefix": f"load-{run_id}-%"},
                )
                await session.execute(delete(Target).where(Target.name.like(f"load-{run_id}-%")))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=int, default=500)
    parser.add_argument("--duration-hours", type=int, default=0)
    parser.add_argument("--duration-minutes", type=int, default=0)
    parser.add_argument("--interval", type=int, default=5)
    parser.add_argument(
        "--speed", type=float, default=1.0, help="simulated seconds per real second"
    )
    parser.add_argument("--failure-rate", type=float, default=0.01)
    parser.add_argument("--evaluate", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--evaluate-every", type=int, default=15)
    parser.add_argument("--keep", action="store_true")
    args = parser.parse_args()
    if args.duration_hours == 0 and args.duration_minutes == 0:
        args.duration_minutes = 60
    if args.speed < 0:
        parser.error("speed cannot be negative")
    if args.targets < 1 or args.interval < 1:
        parser.error("targets and interval must be positive")
    database_url = os.environ.get("PINGMONITOR_DATABASE_URL", "")
    if not database_url or "..." in database_url:
        parser.error(
            "set PINGMONITOR_DATABASE_URL to a real disposable PostgreSQL URL, "
            "for example postgresql+asyncpg://postgres@127.0.0.1:55480/postgres"
        )
    report = asyncio.run(run(args))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
