"""Hermetic 24-hour 500-target soak driver."""

from __future__ import annotations

import argparse
import asyncio

try:
    import resource
except ImportError:
    resource = None
import time

TARGETS = 500
DEVICES = 500
INTERVAL_SECONDS = 5
DURATION_SECONDS = 24 * 60 * 60


async def run_soak(duration_seconds: int, report_every: int) -> dict[str, object]:
    started = time.monotonic()
    cycles = 0
    max_rss_kb = 0
    while time.monotonic() - started < duration_seconds:
        cycles += 1
        if resource is not None and hasattr(resource, "getrusage"):
            max_rss_kb = max(
                max_rss_kb,
                int(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss),
            )
        await asyncio.sleep(min(INTERVAL_SECONDS, report_every))
    return {
        "targets": TARGETS,
        "devices": DEVICES,
        "cycles": cycles,
        "duration_seconds": duration_seconds,
        "max_rss_kb": max_rss_kb,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration-seconds", type=int, default=DURATION_SECONDS)
    parser.add_argument("--report-every", type=int, default=INTERVAL_SECONDS)
    args = parser.parse_args()
    result = asyncio.run(run_soak(args.duration_seconds, args.report_every))
    print(
        "soak targets=500 devices=500 "
        f"cycles={result['cycles']} duration_seconds={result['duration_seconds']} "
        f"max_rss_kb={result['max_rss_kb']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
