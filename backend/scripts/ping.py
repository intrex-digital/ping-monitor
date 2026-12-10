"""Ping addresses from the command line.

Usage, from the backend folder:

    python -m scripts.ping 127.0.0.1 8.8.8.8 --timeout 1000 --count 3

This is a development tool for checking the ICMP layer without the API or the database. It is also
the quickest way to confirm that a machine is allowed to send ICMP at all.
"""

import argparse
from collections.abc import Sequence

from app.network.base import DEFAULT_TIMEOUT_MS
from app.network.icmp import IcmpPinger
from app.network.results import PingOutcome


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send ICMP echo requests and report each result.")
    parser.add_argument("addresses", nargs="+", help="IPv4 addresses to ping")
    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_TIMEOUT_MS,
        help="timeout in milliseconds (default: %(default)s)",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="requests per address (default: %(default)s)",
    )
    args = parser.parse_args(argv)

    pinger = IcmpPinger()
    answered = True

    for address in args.addresses:
        for _ in range(args.count):
            result = pinger.ping(address, timeout_ms=args.timeout)
            print(f"{address:>15}  {result.describe()}")
            answered = answered and result.outcome is PingOutcome.REPLY

    return 0 if answered else 1


if __name__ == "__main__":
    raise SystemExit(main())
