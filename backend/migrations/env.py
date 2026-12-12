"""Alembic environment.

Migrations run against the async engine, so the project has one driver (asyncpg) and no second,
synchronous URL to keep in step.
"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, pool
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.core.config import get_settings
from app.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The URL comes from the environment so credentials never live in a file. Escaping % stops
# configparser interpolation from mangling a password that contains one.
config.set_main_option("sqlalchemy.url", get_settings().database_url.replace("%", "%%"))

target_metadata = Base.metadata

#: Partitions are created by the partition functions, not declared as models. Autogenerate would
#: otherwise see them as tables it should drop, so they are hidden from it by name.
PARTITION_PREFIXES = (
    "ping_results_",
    "probe_samples_",
    "probe_rollups_1m_",
    "probe_rollups_1h_",
)


def include_name(name: str | None, type_: str, parent_names: dict[str, str | None]) -> bool:
    """Keep generated partitions out of autogenerate comparisons."""
    is_partition = type_ == "table" and name is not None and name.startswith(PARTITION_PREFIXES)
    return not is_partition


def run_migrations_offline() -> None:
    """Write the SQL to standard output instead of running it."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        include_name=include_name,
    )

    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    """Run the migrations on an open connection."""
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        include_name=include_name,
    )

    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    """Connect with the async driver and hand the connection to Alembic."""
    configuration = config.get_section(config.config_ini_section) or {}

    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


def run_migrations_online() -> None:
    """Run the migrations against the configured database."""
    asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
