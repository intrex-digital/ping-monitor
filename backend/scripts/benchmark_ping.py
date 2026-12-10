"""Measure how many hosts can be pinged at once.

TASK-006 asks whether 500 hosts fit inside a 5 second interval. This script answers that with real
ICMP, and can also run against a fake pinger that simulates latency, so the concurrency of the
engine can be measured on a machine that is not allowed to send packets.

Usage, from the backend folder:

    python -m scripts.benchmark_ping --hosts 500 --workers 256 --timeout 1000
    python -m scripts.benchmark_ping --hosts 500 --simulate-latency 250
"""

import argparse
import ctypes
import json
import statistics
import sys
import threading
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import asdict, dataclass
from itertools import cycle, islice

from app.network.base import Pinger
from app.network.fake import FakePinger
from app.network.icmp import IcmpPinger
from app.network.results import PingOutcome, PingResult

INTERVAL_SECONDS = 5.0


class _ProcessMemoryCounters(ctypes.Structure):
    _fields_ = (
        ("cb", wintypes.DWORD),
        ("page_fault_count", wintypes.DWORD),
        ("peak_working_set_size", ctypes.c_size_t),
        ("working_set_size", ctypes.c_size_t),
        ("quota_peak_paged_pool_usage", ctypes.c_size_t),
        ("quota_paged_pool_usage", ctypes.c_size_t),
        ("quota_peak_non_paged_pool_usage", ctypes.c_size_t),
        ("quota_non_paged_pool_usage", ctypes.c_size_t),
        ("pagefile_usage", ctypes.c_size_t),
        ("peak_pagefile_usage", ctypes.c_size_t),
    )


def peak_working_set_mb() -> float:
    """Peak working set of this process, so a run records what it cost in memory."""
    kernel32 = ctypes.WinDLL("kernel32.dll")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    process = kernel32.GetCurrentProcess()

    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(_ProcessMemoryCounters)

    psapi = ctypes.WinDLL("psapi.dll")
    psapi.GetProcessMemoryInfo.argtypes = (
        wintypes.HANDLE,
        ctypes.POINTER(_ProcessMemoryCounters),
        wintypes.DWORD,
    )
    psapi.GetProcessMemoryInfo.restype = wintypes.BOOL

    if not psapi.GetProcessMemoryInfo(process, ctypes.byref(counters), counters.cb):
        return 0.0
    return float(counters.peak_working_set_size) / (1024 * 1024)


def build_targets(hosts: int) -> list[str]:
    """A worst case mix: a few hosts that answer and many that stay quiet.

    The RFC 5737 documentation ranges never answer, which is the slowest case for a ping loop and
    therefore the honest one to measure.
    """
    reachable = ["127.0.0.1", "127.0.0.2"]
    silent = (
        [f"192.0.2.{host}" for host in range(1, 255)]
        + [f"198.51.100.{host}" for host in range(1, 255)]
        + [f"203.0.113.{host}" for host in range(1, 5)]
    )

    answering = min(max(2, hosts // 50), hosts)
    return [
        *islice(cycle(reachable), answering),
        *islice(cycle(silent), hosts - answering),
    ]


@dataclass(frozen=True)
class Report:
    hosts: int
    workers: int
    timeout_ms: int
    pinger: str
    wall_seconds: float
    cpu_seconds: float
    peak_threads: int
    peak_working_set_mb: float
    replies: int
    timeouts: int
    errors: int
    p50_rtt_ms: float | None
    p95_rtt_ms: float | None
    within_interval: bool


def run(pinger: Pinger, targets: list[str], workers: int, timeout_ms: int) -> Report:
    """Ping every target once and record what the run cost."""
    peak_threads = threading.active_count()
    cpu_before = time.process_time()
    start = time.perf_counter()

    def one(address: str) -> PingResult:
        return pinger.ping(address, timeout_ms=timeout_ms)

    results: list[PingResult] = []
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="ping") as pool:
        futures = [pool.submit(one, address) for address in targets]
        for future in futures:
            results.append(future.result())
            peak_threads = max(peak_threads, threading.active_count())

    wall = time.perf_counter() - start
    cpu = time.process_time() - cpu_before

    outcomes = [result.outcome for result in results]
    rtts = [result.rtt_ms for result in results if result.rtt_ms is not None]

    return Report(
        hosts=len(targets),
        workers=workers,
        timeout_ms=timeout_ms,
        pinger=type(pinger).__name__,
        wall_seconds=round(wall, 3),
        cpu_seconds=round(cpu, 3),
        peak_threads=peak_threads,
        peak_working_set_mb=round(peak_working_set_mb(), 1),
        replies=outcomes.count(PingOutcome.REPLY),
        timeouts=outcomes.count(PingOutcome.TIMEOUT),
        errors=outcomes.count(PingOutcome.ERROR),
        p50_rtt_ms=round(statistics.median(rtts), 2) if rtts else None,
        p95_rtt_ms=round(statistics.quantiles(rtts, n=20)[18], 2) if len(rtts) >= 20 else None,
        within_interval=wall < INTERVAL_SECONDS,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Measure how many hosts can be pinged at once.")
    parser.add_argument("--hosts", type=int, default=500, help="number of targets (default: 500)")
    parser.add_argument("--workers", type=int, default=256, help="threads (default: 256)")
    parser.add_argument("--timeout", type=int, default=1000, help="per-ping timeout in ms")
    parser.add_argument(
        "--simulate-latency",
        type=int,
        default=None,
        metavar="MS",
        help="use a fake pinger that waits MS per host instead of sending packets",
    )
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args(argv)

    pinger: Pinger
    if args.simulate_latency is None:
        pinger = IcmpPinger()
    else:
        pinger = FakePinger(
            default=PingResult.reply(float(args.simulate_latency)),
            latency_ms=args.simulate_latency,
        )

    report = run(pinger, build_targets(args.hosts), args.workers, args.timeout)

    if args.json:
        print(json.dumps(asdict(report), indent=2))
    else:
        print(f"hosts           {report.hosts}")
        print(f"workers         {report.workers}")
        print(f"pinger          {report.pinger}")
        print(f"wall            {report.wall_seconds:.2f} s (interval {INTERVAL_SECONDS:.0f} s)")
        print(f"cpu             {report.cpu_seconds:.2f} s")
        print(f"peak threads    {report.peak_threads}")
        print(f"peak memory     {report.peak_working_set_mb:.1f} MB")
        print(f"replies         {report.replies}")
        print(f"timeouts        {report.timeouts}")
        print(f"errors          {report.errors}")
        print(f"p50 rtt         {report.p50_rtt_ms} ms")
        print(f"within interval {report.within_interval}")

    return 0 if report.within_interval else 1


if __name__ == "__main__":
    sys.exit(main())
