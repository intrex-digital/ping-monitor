"""The packaged server process.

One process runs the API, the engine started by its lifespan, and the built web UI (ADR-004). WinSW
runs this as the Windows service, and the installer uses the same executable for its setup steps.

The environment is how the service and the installer configure it:

    PINGMONITOR_DATABASE_URL    normally read from the encrypted config instead
    PINGMONITOR_HOST            address to listen on, default 0.0.0.0
    PINGMONITOR_PORT            port to listen on, default 59698
    PINGMONITOR_STATIC_DIR      the built web UI, default the bundled copy
    PINGMONITOR_LOG_FILE        optional file to write logs to as well

When a specific address is configured, the process also listens on `127.0.0.1`, which
ARCHITECTURE.md requires: the shortcuts and the person at the machine use `localhost`, and the LAN
uses the configured address. Both sockets share one server instance.

Setup modes run and exit, so the installer needs no Python on the target:

    PulseMonitor.exe --store-database-url --url-file <path>
    PulseMonitor.exe --migrate
    PulseMonitor.exe --backfill-v2 [--batch-size N] [--verify-only] [--no-freeze]
    PulseMonitor.exe --maintenance-v2 [--dry-run]
    PulseMonitor.exe --shadow-compare [--days N]
    PulseMonitor.exe --retire-legacy [--confirm]
    PulseMonitor.exe --set-admin-password --username <name> --password-file <path>
    PulseMonitor.exe --backup-database --pg-dump <pg_dump.exe> --output <file.dump>
"""

import asyncio
import json
import logging
import os
import socket
import subprocess
import sys
from pathlib import Path

import uvicorn
from sqlalchemy.engine import make_url

from app.core.config import Settings, get_settings
from app.core.credentials import CredentialError
from app.core.logging import configure_logging
from app.core.tls import TlsError, ensure_tls_certificate, resolve_tls_files
from app.version import APP_VERSION

logger = logging.getLogger("pulsemonitor.server")

#: Addresses that already receive every interface, so a second loopback socket would fail to bind.
WILDCARD_HOSTS = frozenset({"0.0.0.0", "::", ""})
LOOPBACK = "127.0.0.1"


def _read_password(path: str) -> str:
    """Read the administrator password from the file the installer wrote and deletes afterwards."""
    password = Path(path).read_text(encoding="utf-8").strip()
    if not password:
        raise ValueError("the password file is empty")
    return password


async def _set_admin_password(password: str, username: str) -> None:
    from app.core.database import dispose_engine, get_session_factory
    from app.services.auth import AuthService

    try:
        await AuthService(get_session_factory(), username=username).configure_admin(
            password, username=username
        )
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


def backup_database(pg_dump: str, output: str) -> int:
    """Dump the database with `pg_dump`, then exit.

    The password comes from the stored connection string and is passed through the child process
    environment, never on a command line and never printed. The installer runs this before it
    replaces the files of an existing installation.
    """
    if not Path(pg_dump).is_file():
        print(f"refused: pg_dump was not found at {pg_dump}")
        return 1

    url = make_url(get_settings().database_url)
    password = url.password or ""

    environment = {**os.environ, "PGPASSWORD": password}
    command = [
        pg_dump,
        "--host",
        url.host or LOOPBACK,
        "--port",
        str(url.port or 5432),
        "--username",
        url.username or "pingmonitor",
        "--format=custom",
        "--file",
        output,
        url.database or "pingmonitor",
    ]

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            env=environment,
            creationflags=creation_flags,
            check=False,
        )
    except OSError as error:
        print(f"refused: pg_dump could not be started: {error}")
        return 1

    if completed.returncode != 0:
        reason = (completed.stderr or completed.stdout or "").strip().splitlines()
        print(f"refused: pg_dump failed: {reason[-1] if reason else completed.returncode}")
        return 1

    print(f"backed the database up to {output}")
    return 0


def _listening_sockets(settings: Settings) -> list[socket.socket]:
    """Open the listening sockets, raising `OSError` with the address that failed."""
    hosts = [settings.host]
    if settings.host not in WILDCARD_HOSTS and settings.host not in {LOOPBACK, "::1"}:
        hosts.append(LOOPBACK)

    sockets: list[socket.socket] = []
    try:
        for host in hosts:
            family = socket.AF_INET6 if ":" in host else socket.AF_INET
            sock = socket.socket(family, socket.SOCK_STREAM)
            if os.name == "nt":
                # On Windows SO_REUSEADDR lets a second process bind a port that is already in use,
                # which would hide a conflict the installer must report. SO_EXCLUSIVEADDRUSE makes
                # the bind fail instead.
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            else:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, settings.port))
            except OSError as error:
                sock.close()
                message = f"cannot listen on {host}:{settings.port}: {error.strerror}"
                raise OSError(message) from error
            sock.listen(2048)
            sock.set_inheritable(True)
            sockets.append(sock)
    except OSError:
        for opened in sockets:
            opened.close()
        raise

    return sockets


def _serve(settings: Settings) -> int:
    """Run the API on every configured address until the process stops."""
    # Imported here so the setup and diagnostic modes do not build the application, which needs the
    # protected configuration. That is what lets a standard user run --version.
    from app.main import create_app

    try:
        tls_pair = resolve_tls_files(
            tls_enabled=settings.tls_enabled,
            ssl_certfile=settings.ssl_certfile,
            ssl_keyfile=settings.ssl_keyfile,
            host=settings.host,
        )
    except TlsError as error:
        print(f"refused: {error}")
        return 1

    application = create_app()

    try:
        sockets = _listening_sockets(settings)
    except OSError as error:
        print(f"refused: {error}")
        return 1

    scheme = "https" if tls_pair is not None else "http"
    logger.info(
        "PulseMonitor %s listening on %s://%s:%d (web UI: %s)",
        APP_VERSION,
        scheme,
        settings.host,
        settings.port,
        "bundled" if settings.static_dir is not None else "not found",
    )
    if len(sockets) > 1:
        logger.info(
            "also listening on %s://%s:%d for this machine", scheme, LOOPBACK, settings.port
        )

    config_kwargs: dict[str, object] = {
        "host": settings.host,
        "port": settings.port,
        "log_config": None,
        "access_log": False,
    }
    if tls_pair is not None:
        config_kwargs["ssl_certfile"] = str(tls_pair[0])
        config_kwargs["ssl_keyfile"] = str(tls_pair[1])

    config = uvicorn.Config(application, **config_kwargs)  # type: ignore[arg-type]
    server = uvicorn.Server(config)
    try:
        server.run(sockets=sockets)
    finally:
        for sock in sockets:
            sock.close()
    return 0


def backfill_v2(arguments: list[str]) -> int:
    """Backfill the version 2 tables from the legacy host/results tables."""
    from app.core.database import get_session_factory, session_scope
    from app.services.backfill import BackfillError, BackfillService

    try:
        index = arguments.index("--batch-size")
        batch_size = int(arguments[index + 1])
    except (ValueError, IndexError):
        batch_size = 5000
    if batch_size < 1:
        print("refused: the batch size must be at least 1")
        return 2

    freeze = "--no-freeze" not in arguments
    verify_only = "--verify-only" in arguments

    async def run() -> dict[str, object]:
        factory = get_session_factory()
        async with session_scope(factory) as session:
            return await BackfillService(session).run(
                batch_size=batch_size,
                freeze=freeze,
                verify_only=verify_only,
            )

    try:
        report = asyncio.run(run())
    except BackfillError as error:
        payload = error.report or {"ok": False, "error": str(error)}
        print(json.dumps(payload, indent=2, sort_keys=True))
        print(f"refused: {error}")
        return 1
    except Exception as error:  # a missing schema, lock timeout, or database failure
        print(f"refused: {error}")
        return 1

    print(json.dumps(report, indent=2, sort_keys=True, default=str))
    return 0


def maintenance_v2(arguments: list[str]) -> int:
    """Create future partitions, drop expired partitions and clean old rows."""
    from dataclasses import asdict

    from app.core.database import get_session_factory
    from app.services.maintenance import MaintenanceService

    async def run() -> dict[str, object]:
        report = await MaintenanceService(get_session_factory()).run(
            dry_run="--dry-run" in arguments
        )
        return asdict(report)

    try:
        report = asyncio.run(run())
    except Exception as error:
        print(f"refused: {error}")
        return 1
    print(json.dumps(report, indent=2, sort_keys=True, default=str))
    return 0


def shadow_compare(arguments: list[str]) -> int:
    """Compare legacy outages with v2 health history without writing anything."""
    from dataclasses import asdict

    from app.core.database import get_session_factory
    from app.services.shadow import ShadowComparisonService

    days = 7
    if "--days" in arguments:
        try:
            days = int(arguments[arguments.index("--days") + 1])
        except (ValueError, IndexError):
            print("refused: --days needs an integer")
            return 2
    if days < 1:
        print("refused: --days must be positive")
        return 2

    async def run() -> dict[str, object]:
        report = await ShadowComparisonService(get_session_factory()).compare(days=days)
        return asdict(report)

    try:
        report = asyncio.run(run())
    except Exception as error:
        print(f"refused: {error}")
        return 1
    print(json.dumps(report, indent=2, sort_keys=True, default=str))
    return 0


def retire_legacy(arguments: list[str]) -> int:
    """Inspect readiness, or archive the 1.1.x tables after a deliberate v2 cutover."""
    from dataclasses import asdict

    from app.core.database import get_session_factory
    from app.services.retirement import LegacyRetirementService, RetirementError

    async def run() -> dict[str, object]:
        service = LegacyRetirementService(get_session_factory())
        if "--confirm" not in arguments:
            return asdict(await service.readiness())
        result = await service.archive(confirmed=True)
        return asdict(result)

    try:
        report = asyncio.run(run())
    except RetirementError as error:
        print(f"refused: {error}")
        return 1
    except Exception as error:
        print(f"refused: {error}")
        return 1
    print(json.dumps(report, indent=2, sort_keys=True, default=str))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run the server, or one of the setup modes, and exit."""
    arguments = sys.argv[1:] if argv is None else argv
    configure_logging()

    if "--version" in arguments:
        print(APP_VERSION)
        return 0

    if "--ensure-tls-cert" in arguments:
        try:
            cert_file, _key_file = ensure_tls_certificate(host=get_settings().host)
        except TlsError as error:
            print(f"refused: {error}")
            return 1
        print(f"TLS certificate ready at {cert_file}")
        return 0

    if "--migrate" in arguments:
        return migrate()

    if "--backfill-v2" in arguments:
        return backfill_v2(arguments)

    if "--maintenance-v2" in arguments:
        return maintenance_v2(arguments)

    if "--shadow-compare" in arguments:
        return shadow_compare(arguments)

    if "--retire-legacy" in arguments:
        return retire_legacy(arguments)

    if "--backup-database" in arguments:
        try:
            pg_dump = arguments[arguments.index("--pg-dump") + 1]
            output = arguments[arguments.index("--output") + 1]
        except (ValueError, IndexError) as error:
            print(f"refused: {error}")
            return 2
        try:
            return backup_database(pg_dump, output)
        except (CredentialError, PermissionError, OSError) as error:
            print(f"refused: {error}")
            return 1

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

        username = "admin"
        if "--username" in arguments:
            try:
                username = arguments[arguments.index("--username") + 1]
            except IndexError as error:
                print(f"refused: {error}")
                return 2

        try:
            asyncio.run(_set_admin_password(password, username))
        except Exception as error:
            print(f"refused: {error}")
            return 1

        print("the administrator account is ready")
        return 0

    try:
        return _serve(get_settings())
    except CredentialError as error:
        print(f"refused: {error}")
        return 1
    except PermissionError as error:
        print(
            "refused: the configuration in %ProgramData%\\PulseMonitor\\config is not readable by "
            f"this account ({error}). Start the service or run this as an administrator."
        )
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
