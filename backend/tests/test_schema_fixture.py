"""The copied test schema (conftest.py) is exactly what the models create."""
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import StaticPool

from app.database import Base

SCHEMA = text("SELECT type, name, tbl_name, sql FROM sqlite_master ORDER BY type, name")


async def test_copied_schema_matches_the_models(engine):
    direct = create_async_engine("sqlite+aiosqlite:///:memory:", poolclass=StaticPool)
    async with direct.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        expected = (await conn.execute(SCHEMA)).all()
    await direct.dispose()
    async with engine.connect() as conn:
        assert (await conn.execute(SCHEMA)).all() == expected
        assert len(expected) > len(Base.metadata.tables)
        for table in Base.metadata.sorted_tables:
            assert (await conn.execute(text(f'SELECT count(*) FROM "{table.name}"'))).scalar() == 0
