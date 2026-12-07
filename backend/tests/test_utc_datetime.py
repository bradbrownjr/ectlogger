"""app.types.UTCDateTime: aware in, UTC stored, aware UTC out; naive refused."""
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import Column, Integer, MetaData, Table, create_engine, insert, select, text
from sqlalchemy.exc import StatementError

from app.schema_compare import compare_type
from app.types import UTCDateTime

EASTERN = timezone(timedelta(hours=-5))


@pytest.fixture()
def table():
    engine = create_engine("sqlite://")
    meta = MetaData()
    t = Table("t", meta, Column("id", Integer, primary_key=True), Column("at", UTCDateTime, nullable=True))
    meta.create_all(engine)
    return engine, t


def test_stores_utc_and_returns_aware_utc(table):
    engine, t = table
    with engine.begin() as conn:
        conn.execute(insert(t).values(id=1, at=datetime(2026, 12, 18, 19, 0, tzinfo=EASTERN)))
        raw = conn.execute(text("SELECT at FROM t")).scalar()
        back = conn.execute(select(t.c.at)).scalar()
    assert raw.startswith("2026-12-19 00:00:00")
    assert back == datetime(2026, 12, 19, 0, 0, tzinfo=timezone.utc)
    assert back.tzinfo is timezone.utc


def test_naive_datetime_is_refused(table):
    engine, t = table
    with engine.begin() as conn, pytest.raises(StatementError, match="timezone-aware"):
        conn.execute(insert(t).values(id=1, at=datetime(2026, 12, 18, 19, 0)))


def test_null_stays_null(table):
    engine, t = table
    with engine.begin() as conn:
        conn.execute(insert(t).values(id=1, at=None))
        assert conn.execute(select(t.c.at)).scalar() is None


def test_alembic_sees_it_as_a_datetime_column():
    class Ctx:
        class dialect:
            name = "sqlite"
    from sqlalchemy import DateTime
    assert compare_type(Ctx, None, None, DateTime(), UTCDateTime()) is False
