"""Store the database connection string, protected, for the installed application.

The installer creates the database and then calls this, so the password never sits in a file
The installer creates the database and then calls this, so the password is never in a
password rotation is applied.

    python -m scripts.provision_database --database-url "postgresql+asyncpg://user:secret@host/db"
    python -m scripts.provision_database --generate-password
"""

import argparse
import secrets
import sys
from collections.abc import Sequence
from pathlib import Path

from app.core.credentials import CredentialError, config_path, write_database_url

PASSWORD_BYTES = 24


def make_password() -> str:
    """A password with no characters that need quoting in a connection string."""
    return secrets.token_urlsafe(PASSWORD_BYTES)


def store(url: str, *, directory: Path | None = None) -> int:
    if not url.startswith("postgresql+asyncpg://"):
        print("refused: the URL must start with postgresql+asyncpg://")
        return 1

    try:
        path = write_database_url(url, directory=directory)
    except CredentialError as error:
        print(f"refused: {error}")
        return 1

    print(f"stored the protected connection string in {path}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Store the PulseMonitor database connection string."
    )
    parser.add_argument("--database-url", help="the connection string to protect and store")
    parser.add_argument(
        "--generate-password",
        action="store_true",
        help="print a fresh random password and do nothing else",
    )
    parser.add_argument(
        "--config-dir",
        type=Path,
        default=None,
        help="where to write the file; the installer's location is used by default",
    )
    args = parser.parse_args(argv)

    if args.generate_password:
        print(make_password())
        return 0

    if not args.database_url:
        parser.print_usage()
        print("either --database-url or --generate-password is needed")
        return 2

    print(f"target: {config_path(args.config_dir)}")
    return store(args.database_url, directory=args.config_dir)


if __name__ == "__main__":
    sys.exit(main())
