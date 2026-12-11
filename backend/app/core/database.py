"""The database engine and session factory.

Only `repositories/` may take a session from here; routes and services never touch SQLAlchemy.
Nothing connects at import time, so importing the application works whether or not a database is
running.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings

#: How long a caller waits for a free pooled connection before giving up.
POOL_TIMEOUT_SECONDS: Final = 10


def create_engine(url: str | None = None, *, echo: bool = False) -> AsyncEngine:
    """Create an engine for `url`, or for the configured database.

    `pool_pre_ping` makes a connection that died with the server transparently reconnect instead of
    failing the first query after a database restart.
    """
    return create_async_engine(
        url or get_settings().database_url,
        echo=echo,
        pool_pre_ping=True,
        pool_timeout=POOL_TIMEOUT_SECONDS,
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """A session factory that keeps loaded values usable after the transaction commits."""
    return async_sessionmaker(engine, expire_on_commit=False)


@asynccontextmanager
async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    """Give one session, commit on success and roll back on failure."""
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()


_engine: AsyncEngine | None = None


def get_engine() -> AsyncEngine:
    """The process-wide engine, created on first use."""
    global _engine
    if _engine is None:
        _engine = create_engine()
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    """The process-wide session factory."""
    return create_session_factory(get_engine())


async def dispose_engine() -> None:
    """Close every pooled connection, for shutdown and for tests."""
    global _engine
    if _engine is not None:
        await _engine.dispose()
        _engine = None
