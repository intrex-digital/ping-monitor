"""Set the administrator password.

The installer calls the same service (TASK-035), so the two cannot drift apart.
Running it again replaces the password, which is also the way to reset a forgotten one on the host
machine (ADR-009).

Usage, from the backend folder:

    python -m scripts.create_admin
    python -m scripts.create_admin --password 'a long passphrase'
    python -m scripts.create_admin --username netops
"""

import argparse
import asyncio
import getpass
import sys
from collections.abc import Sequence

from app.core.database import create_engine, create_session_factory
from app.services.auth import AuthError, AuthService


async def set_password(password: str, username: str = "admin") -> int:
    sa_engine = create_engine()
    factory = create_session_factory(sa_engine)
    try:
        service = AuthService(factory, username=username)
        existed = await service.is_configured()
        await service.configure_admin(password, username=username)

        if existed:
            print("the administrator password was replaced, and every session was signed out")
        else:
            print(f"the administrator account '{username}' was created")
        return 0
    except AuthError as error:
        print(f"refused: {error}")
        return 1
    finally:
        await sa_engine.dispose()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set the PulseMonitor administrator password.")
    parser.add_argument(
        "--password",
        help="the new password; omit it to be asked, which keeps it out of the shell history",
    )
    parser.add_argument(
        "--username",
        default="admin",
        help="the initial administrator username (default: admin)",
    )
    args = parser.parse_args(argv)

    password = args.password if args.password else getpass.getpass("New administrator password: ")

    return asyncio.run(set_password(password, args.username))


if __name__ == "__main__":
    sys.exit(main())
