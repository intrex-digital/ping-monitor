"""Run the monitor engine against the hosts in the database.

This is the development harness for the engine: it uses the real scheduler, pinger, state tracker,
batch writer and event recorder, so what it does is what the application will do once a process
starts the engine.

Usage, from the backend folder:

    python -m scripts.run_engine --seconds 15 --interval 2

Add hosts with the API or the dashboard first; `scripts.add_demo_hosts` is a quick way to seed a
development database.
"""

import argparse
import asyncio
import sys
from collections.abc import Sequence

from app.core.config import get_settings
from app.core.database import create_engine, create_session_factory
from app.core.logging import configure_logging
from app.monitor.assembly import build_engine, load_targets
from app.monitor.engine import EngineConfig


async def run(seconds: float, config: EngineConfig) -> int:
    """Run the engine for a while and print what it believes about each host."""
    configure_logging()

    sa_engine = create_engine()
    factory = create_session_factory(sa_engine)
    try:
        monitor = await build_engine(factory, config=config)
        targets = await load_targets(factory)

        if monitor.scheduled_hosts == 0:
            print("no enabled hosts in the database; add some first")
            return 1

        print(f"monitoring {monitor.scheduled_hosts} host(s) for {seconds:g} s")

        stop = asyncio.Event()
        task = asyncio.create_task(monitor.run(stop))
        try:
            await asyncio.sleep(seconds)
        finally:
            stop.set()
            await task

        names = {target.id: target.label() for target in targets}
        print()
        print(f"{'host':<32} {'state':<8} {'failures':>8}  last rtt")
        for host_id in monitor.tracker.hosts():
            state = monitor.tracker.state_of(host_id)
            failures = monitor.tracker.failure_count(host_id)
            rtt = monitor.tracker.last_rtt_ms(host_id)
            last_rtt = "-" if rtt is None else f"{rtt:.0f} ms"
            print(
                f"{names.get(host_id, str(host_id)):<32} {state.value:<8} {failures:>8}  {last_rtt}"
            )

        if monitor.open_outages:
            open_names = sorted(
                names.get(host_id, str(host_id)) for host_id in monitor.open_outages
            )
            print()
            print("outages in progress: " + ", ".join(open_names))

        return 0
    finally:
        await sa_engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the monitor engine for a fixed time.")
    parser.add_argument("--seconds", type=float, default=15.0, help="how long to run for")
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between rounds")
    parser.add_argument(
        "--retry", type=float, default=2.0, help="seconds between retries while Suspect"
    )
    parser.add_argument("--timeout", type=int, default=1000, help="per-ping timeout in ms")
    args = parser.parse_args(argv)

    print(f"database: {get_settings().database_url.rsplit('@', 1)[-1]}")

    config = EngineConfig(
        interval_seconds=args.interval,
        retry_seconds=args.retry,
        timeout_ms=args.timeout,
    )
    return asyncio.run(run(args.seconds, config))


if __name__ == "__main__":
    sys.exit(main())
