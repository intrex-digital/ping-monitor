"""The packaged server process.

One process runs the API, the engine started by its lifespan, and the built web UI (ADR-004). WinSW
runs this as the Windows service, and the installer uses the same executable for its setup steps.

The environment is how the service and the installer configure it:

    PINGMONITOR_DATABASE_URL    normally read from the encrypted config instead
    PINGMONITOR_HOST            address to listen on, default 0.0.0.0
    PINGMONITOR_PORT            port to listen on, default 59698
    PINGMONITOR_STATIC_DIR      the built web UI, default the bundled copy
    PINGMONITOR_LOG_FILE        optional file to write logs to as well

Three setup modes run and exit, so the installer needs no Python on the target:

    PingMonitor.exe --store-database-url --url-file <path>
    PingMonitor.exe --migrate
    PingMonitor.exe --set-admin-password --password-file <path>
"""

import asyncio
import logging
import sys
from pathlib import Path

import uvicorn

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.main import create_app

logger = logging.getLogger("pingmonitor.server")


def _read_password(path: str) -> str:
    """Read the administrator password from the file the installer wrote and deletes afterwards."""
    password = Path(path).read_text(encoding="utf-8").strip()
    if not password:
        raise ValueError("the password file is empty")
    return password


async def _set_admin_password(password: str) -> None:
    from app.core.database import dispose_engine, get_session_factory
    from app.services.auth import AuthService

    try:
        await AuthService(get_session_factory()).configure_admin(password)
    finally:
        await dispose_engine()


def store_database_url(path: str) -> int:
    """Store the connection string the installer generated, protected, and exit."""
    from app.core.credentials import CredentialError, write_database_url

    url = Path(path).read_text(encoding="utf-8").strip()
    if not url.startswith("postgresql+asyncpg://"):
        print("refused: the URL must start with postgresql+asyncpg://")
        return 2

    try:
        stored = write_database_url(url)
    except CredentialError as error:
        print(f"refused: {error}")
        return 1

    print(f"stored the protected connection string in {stored}")
    return 0


def migrate() -> int:
    """Bring the database schema up to date, then exit."""
    from alembic import command
    from alembic.config import Config as AlembicConfig

    frozen_root = getattr(sys, "_MEIPASS", None)
    if isinstance(frozen_root, str):
        location = Path(frozen_root) / "migrations"
    else:
        location = Path(__file__).resolve().parents[1] / "migrations"

    if not (location / "env.py").is_file():
        print(f"refused: the migrations were not found in {location}")
        return 1

    config = AlembicConfig()
    config.set_main_option("script_location", str(location))

    # Every failure here is something the person running the installer has to act on: a database
    # that is not running, or credentials that cannot be read. A traceback would tell them nothing.
    try:
        command.upgrade(config, "head")
    except Exception as error:
        message = str(error).strip().splitlines()[0] if str(error).strip() else type(error).__name__
        print(f"refused: the database schema could not be updated: {message}")
        return 1

    print("the database schema is up to date")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the server, or one of the setup modes, and exit."""
    arguments = sys.argv[1:] if argv is None else argv
    configure_logging()

    if "--print-database-url" in arguments:
        print(get_settings().database_url)
        return 0

    if "--migrate" in arguments:
        return migrate()

    if "--store-database-url" in arguments:
        try:
            index = arguments.index("--url-file")
            path = arguments[index + 1]
        except (ValueError, IndexError) as error:
            print(f"refused: {error}")
            return 2

        return store_database_url(path)

    if "--set-admin-password" in arguments:
        try:
            index = arguments.index("--password-file")
            password = _read_password(arguments[index + 1])
        except (ValueError, IndexError) as error:
            print(f"refused: {error}")
            return 2

        try:
            asyncio.run(_set_admin_password(password))
        except Exception as error:
            print(f"refused: {error}")
            return 1

        print("the administrator account is ready")
        return 0

    settings = get_settings()
    application = create_app()

    logger.info(
        "PingMonitor starting on http://%s:%d (web UI: %s)",
        settings.host,
        settings.port,
        "bundled" if settings.static_dir is not None else "not found",
    )

    uvicorn.run(
        application,
        host=settings.host,
        port=settings.port,
        log_config=None,
        access_log=False,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
