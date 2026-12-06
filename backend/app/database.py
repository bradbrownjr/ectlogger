from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
import logging
import os

from sqlalchemy import MetaData, inspect, text
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from app.config import settings


def normalize_database_url(url: str) -> str:
    """Ensure the URL names its async driver, without double-inserting one
    that is already there.

    "sqlite:///" is a substring of "sqlite+aiosqlite:///", so a plain
    .replace() on a URL that already names the async driver re-inserts it,
    producing "sqlite+aiosqlite+aiosqlite:///" and a dialect-loader crash.
    """
    if url.startswith("sqlite") and "+aiosqlite" not in url:
        return url.replace("sqlite:///", "sqlite+aiosqlite:///")
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+asyncpg://", 1)
    if url.startswith("mysql://"):
        return url.replace("mysql://", "mysql+aiomysql://", 1)
    return url


# Convert database URL to async version if needed
database_url = normalize_database_url(settings.database_url)

engine = create_async_engine(database_url, echo=True if settings.app_env == "development" else False)

AsyncSessionLocal = sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)

# Names for constraints the models leave unnamed, so a later migration can
# drop one by name (https://alembic.sqlalchemy.org/en/latest/naming.html).
# "ix" is SQLAlchemy's own default, so existing index names do not change.
# Unique constraints ("uq") are left out on purpose: production's are
# unnamed, and naming them here would make every unique=True column look
# like a missing constraint to Alembic until each table was rebuilt.
NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}

Base = declarative_base(metadata=MetaData(naming_convention=NAMING_CONVENTION))


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        finally:
            await session.close()


# ---- Alembic ----
# The schema is changed by Alembic revisions in backend/alembic/versions/
# since 2026-12-06 (docs/DEVELOPMENT.md "Database migrations"). The numbered
# scripts in backend/migrations/ stop at 111; revision 0001 stands for a
# database that has had all of them.
ALEMBIC_INI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "alembic.ini")
BASELINE_REVISION = "0001"
# Migration 111's table: a database without it has not had every numbered
# migration, and is not at the baseline.
BASELINE_MARKER_TABLE = "calendar_feeds"


def alembic_config(sync_conn=None):
    """Alembic's Config, optionally sharing an open connection (see env.py)."""
    from alembic.config import Config
    config = Config(ALEMBIC_INI)
    if sync_conn is not None:
        config.attributes["connection"] = sync_conn
    return config


def schema_state(sync_conn) -> str:
    """'empty' (no tables), 'unstamped' (tables, no Alembic) or 'alembic'."""
    tables = set(inspect(sync_conn).get_table_names())
    if "alembic_version" in tables:
        return "alembic"
    return "unstamped" if tables else "empty"


def create_and_stamp(sync_conn) -> None:
    """Build a new database from the models and mark it at the newest revision.

    The models are the current schema, so a new database needs no revision
    run; stamping records that (https://alembic.sqlalchemy.org/en/latest/
    cookbook.html, "Building an Up to Date Database from Scratch").
    """
    from alembic import command
    Base.metadata.create_all(sync_conn)
    command.stamp(alembic_config(sync_conn), "head")


def current_and_head(sync_conn) -> tuple:
    from alembic.migration import MigrationContext
    from alembic.script import ScriptDirectory
    current = MigrationContext.configure(sync_conn).get_current_revision()
    return current, ScriptDirectory.from_config(alembic_config()).get_current_head()


async def init_db():
    """Prepare the database at startup.

    - A new, empty database is built from the models and stamped.
    - A database Alembic manages is left alone: only revisions change it,
      run by backend/scripts/upgrade_db.py. A warning is logged if it is
      behind the code.
    - A database from before Alembic gets what startup always did (the
      fifth-week column patch, then create_all for any missing table) until
      upgrade_db.py stamps it.
    """
    async with engine.begin() as conn:
        state = await conn.run_sync(schema_state)

        if state == "empty":
            await conn.run_sync(create_and_stamp)
            return

        if state == "alembic":
            current, head = await conn.run_sync(current_and_head)
            if current != head:
                logging.getLogger(__name__).warning(
                    "Database is at revision %s and this code expects %s: "
                    "run backend/scripts/upgrade_db.py", current, head)
            return

        # Backward-compatible schema patch: some deployments update code
        # before running migrations, which can break template queries.
        # Ensure the fifth-week override column exists before ORM queries run.
        if database_url.startswith("sqlite"):
            def ensure_sqlite_columns(sync_conn):
                col_result = sync_conn.execute(text("PRAGMA table_info(net_templates)"))
                columns = {row[1] for row in col_result.fetchall()}
                # No columns means no table yet (a fresh install): create_all
                # below builds it with the column. Patching it here crashed
                # the very first start of every new SQLite install.
                if columns and "fifth_week_user_id" not in columns:
                    sync_conn.execute(text("ALTER TABLE net_templates ADD COLUMN fifth_week_user_id INTEGER NULL"))

            await conn.run_sync(ensure_sqlite_columns)

        await conn.run_sync(Base.metadata.create_all)
