"""Fixtures for the tests.

Unit tests never touch anything external. The tests that need PostgreSQL are marked `integration`
and skip themselves when the database is not reachable, so the whole suite still runs on a machine
that has no database.

The application refuses a request whose `Host` header is not this machine. Starlette's test client
uses `testserver`, so that name is added to the allowlist here, before any application module reads
its settings.
"""

import asyncio
import os
import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

# Set before app.core.config is imported anywhere: get_settings() reads the environment once.
# A test process must not read the installed product's protected configuration (it is unreadable to
# a standard user, and an installed machine would otherwise break the suite), so it gets its own
# empty config directory and a database URL.
os.environ.setdefault("PINGMONITOR_EXTRA_HOSTS", "testserver")
os.environ.setdefault(
    "PINGMONITOR_CONFIG_DIR",
    str(Path(__file__).resolve().parent / "_config"),
)
os.environ.setdefault(
    "PINGMONITOR_DATABASE_URL",
    "postgresql+asyncpg://pingmonitor:pingmonitor@127.0.0.1:15432/pingmonitor",
)

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import create_engine

TEST_DATABASE_URL_ENV = "PINGMONITOR_TEST_DATABASE_URL"
DEFAULT_TEST_DATABASE_URL = (
    "postgresql+asyncpg://pingmonitor:pingmonitor@127.0.0.1:15432/pingmonitor_test"
)
BACKEND_ROOT = Path(__file__).resolve().parent.parent


def test_database_url() -> str:
    return os.environ.get(TEST_DATABASE_URL_ENV) or DEFAULT_TEST_DATABASE_URL


async def _reachable(url: str) -> bool:
    engine = create_engine(url)
    try:
        async with engine.connect():
            return True
    except Exception:
        return False
    finally:
        await engine.dispose()


def _migrate(url: str) -> None:
    """Run the real migrations against the test database."""
    environment = {**os.environ, "PINGMONITOR_DATABASE_URL": url}
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_ROOT,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        pytest.fail(f"alembic upgrade head failed:\n{completed.stdout}\n{completed.stderr}")


@pytest.fixture(scope="session")
def database_url() -> str:
    """The test database, migrated with the real migrations.

    The migrations are run rather than `create_all`, so the schema under test is the migrated one:
    the partitioned table and its partitions only exist if the migration works.
    """
    url = test_database_url()

    if not asyncio.run(_reachable(url)):
        pytest.skip(f"no PostgreSQL at {url}; set {TEST_DATABASE_URL_ENV} to point at one")

    _migrate(url)
    return url


@pytest.fixture
async def session(database_url: str) -> AsyncIterator[AsyncSession]:
    """A session inside a transaction that is always rolled back.

    Each test starts from an empty schema without truncating anything, and no test can leave rows
    behind for the next one.
    """
    engine = create_engine(database_url)
    async with engine.connect() as connection:
        transaction = await connection.begin()
        factory = async_sessionmaker(bind=connection, expire_on_commit=False)

        async with factory() as test_session:
            try:
                yield test_session
            finally:
                await test_session.close()

        await transaction.rollback()

    await engine.dispose()
