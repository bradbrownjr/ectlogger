"""Column types shared by the models.

UTCDateTime is the column type for every new date-and-time column (Teams
first). Nothing older uses it yet: the sweep that moves existing columns
follows (docs/ROADMAP.md "UTC-Aware Datetime Hardening").
"""
from datetime import datetime, timezone

from sqlalchemy.types import DateTime, TypeDecorator


class UTCDateTime(TypeDecorator):
    """A moment in time: accepts only timezone-aware datetimes, stores UTC,
    and always returns timezone-aware UTC.

    SQLite has no timezone type, and SQLAlchemy's DateTime(timezone=True)
    still hands back naive values from it, which is how naive and aware
    datetimes got mixed across the app. This follows SQLAlchemy's own
    recipe, "Store Timezone Aware Timestamps as Timezone Naive UTC"
    (https://docs.sqlalchemy.org/en/20/core/custom_types.html), with one
    change: a naive value is refused instead of being assumed to be UTC,
    so a missing timezone fails at the write rather than storing the wrong
    moment. Stored as naive UTC on every database, so the values read the
    same after a move to PostgreSQL.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if not isinstance(value, datetime):
            raise TypeError(f"UTCDateTime needs a datetime, got {type(value).__name__}")
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("UTCDateTime needs a timezone-aware datetime, e.g. datetime.now(timezone.utc)")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)
