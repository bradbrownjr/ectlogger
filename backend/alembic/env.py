"""Alembic environment for ECTLogger.

Started from Alembic 1.20's async template (`alembic init -t async`). Two
additions:

- The database address is the app's own (app.database.database_url, from
  backend/.env), never a value in alembic.ini.
- A caller that already holds a connection passes it in
  config.attributes["connection"], and it is used as is. This is the
  "Programmatic API use (connection sharing) With Asyncio" recipe
  (https://alembic.sqlalchemy.org/en/latest/cookbook.html). app.database's
  init_db uses it to stamp a new database from inside the app's event loop,
  where asyncio.run would fail.

See docs/DEVELOPMENT.md "Database migrations" for how migrations are written
and run, and app/schema_compare.py for the differences that do not count.
"""
import asyncio
from logging.config import fileConfig

from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from alembic import context

from app.database import Base, database_url
from app import models  # noqa: F401  (registers every table on Base.metadata)
from app.schema_compare import compare_type, drop_sqlite_rowid_nullable, make_include_object

config = context.config

# Logging setup from alembic.ini, only when run from the command line: the
# app has its own logging and stamping from init_db must not replace it.
if config.config_file_name is not None and "connection" not in config.attributes:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata


def _configure(connection: Connection | None, **extra) -> None:
    dialect = connection.dialect.name if connection is not None else database_url.split(":", 1)[0].split("+", 1)[0]

    def process_revision_directives(ctx, revision, directives):
        # Rowid nullability is not a real difference on SQLite (see
        # app/schema_compare.py), so it never lands in a written migration.
        for script in directives:
            drop_sqlite_rowid_nullable(dialect, script.upgrade_ops, target_metadata)

    context.configure(
        target_metadata=target_metadata,
        # SQLite cannot ALTER most things in place; batch mode copies the
        # table instead (https://alembic.sqlalchemy.org/en/latest/batch.html).
        render_as_batch=dialect == "sqlite",
        compare_type=compare_type,
        include_object=make_include_object(dialect),
        process_revision_directives=process_revision_directives,
        **({"connection": connection} if connection is not None else {}),
        **extra,
    )


def run_migrations_offline() -> None:
    """Write the SQL to standard output instead of running it (`--sql`)."""
    _configure(None, url=database_url, literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    _configure(connection)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(database_url, poolclass=pool.NullPool)
    async with engine.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await engine.dispose()


def run_migrations_online() -> None:
    connection = config.attributes.get("connection")
    if connection is None:
        asyncio.run(run_async_migrations())
    else:
        do_run_migrations(connection)


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
