"""Add a few hosts to the development database so the engine has something to ping.

The host API arrives with TASK-019; until then this is the quickest way to try the engine out. It is
idempotent: an address that already exists is left alone.

Usage, from the backend folder:

    python -m scripts.add_demo_hosts
"""

import asyncio
import sys
from collections.abc import Sequence

from app.core.database import create_engine, create_session_factory, session_scope
from app.repositories import HostRepository

DEMO_HOSTS = (
    ("loopback", "127.0.0.1"),
    ("public-dns", "8.8.8.8"),
    # RFC 5737 documentation range: never answers, so it exercises the outage path.
    ("blackhole", "192.0.2.1"),
)


async def add_hosts() -> int:
    """Insert the demo hosts that are not already there."""
    sa_engine = create_engine()
    factory = create_session_factory(sa_engine)
    try:
        async with session_scope(factory) as session:
            hosts = HostRepository(session)
            added = 0
            for name, address in DEMO_HOSTS:
                if await hosts.get_by_address(address) is not None:
                    print(f"already there: {name} ({address})")
                    continue
                await hosts.add(name=name, address=address)
                added += 1
                print(f"added: {name} ({address})")
        return added
    finally:
        await sa_engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    asyncio.run(add_hosts())
    return 0


if __name__ == "__main__":
    sys.exit(main())
