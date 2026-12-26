"""Check-ins entered while the connection was down (frontend
utils/checkInQueue.ts), placed in the log when they were entered.

A queued check-in arrives minutes late, after others may have logged the same
station. It is placed as if it had arrived when it was made, under the rule
every check-in follows (routers/check_ins.py::create_check_in):

- still checked in, same frequency and place: one check-in, with the earlier
  of the two times. What the log says stays, blanks are filled in from the
  queued entry, and what differs goes back to whoever typed it.
- another place, another frequency, or checked out in between: a check-in of
  its own, checked out when the station is known to have left.

Pure functions over the station's rows (tests/test_queued_check_ins.py).
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import List, Optional

from app.models import CheckIn, Net, StationStatus
from app.services.station_place import place_key

# A move stamps the old row's check-out and the new row's check-in moments
# apart, and SQLite's own check-in time has no fraction of a second.
SAME_MOMENT = timedelta(seconds=2)

# Filled in on the row already in the log when it has none of its own.
FILL_FIELDS = (
    "name", "location", "skywarn_number", "weather_observation", "power_source", "power",
    "feedback", "notes", "relayed_by", "topic_response", "poll_response",
    "radio_placement", "radio_model",
)


def as_utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def opened_at(net: Net, first_check_in: Optional[datetime]) -> Optional[datetime]:
    """When *net* began taking check-ins, which nothing records by itself. A
    lobby opened by hand checks in whoever opened it, and one that opened
    itself did so this long before the start. Not Net.created_at when any of
    these is known: a schedule makes its nets a day ahead."""
    times = [net.started_at, first_check_in]
    if net.lobby_opened_automatically and net.scheduled_start_time and net.auto_lobby_minutes is not None:
        times.append(as_utc(net.scheduled_start_time) - timedelta(minutes=net.auto_lobby_minutes))
    return min((as_utc(t) for t in times if t is not None), default=net.created_at)


def entered_time(queued_seconds: Optional[float], opened: Optional[datetime],
                 now: Optional[datetime] = None) -> Optional[datetime]:
    """When a queued check-in was entered. The device sends how long ago that
    was, never its own clock time. None (use the time it arrived) when that
    falls before the net opened: the device's clock was corrected while the
    entry waited."""
    if queued_seconds is None:
        return None
    now = now or datetime.now(UTC)
    try:
        entered = now - timedelta(seconds=queued_seconds)
    except OverflowError:
        return None
    return None if opened is not None and entered < as_utc(opened) else entered


def waited_label(entered_at: datetime, now: Optional[datetime] = None) -> Optional[str]:
    """How long the entry waited, for the chat log. None under a minute."""
    minutes = int(((now or datetime.now(UTC)) - entered_at).total_seconds() // 60)
    if minutes < 1:
        return None
    if minutes < 120:
        return f"{minutes} minute{'' if minutes == 1 else 's'}"
    return f"{minutes // 60} hours"


@dataclass
class StationAt:
    """One station's rows, as seen from the moment an entry was made."""
    before: List[CheckIn] = field(default_factory=list)  # checked in by then
    live: List[CheckIn] = field(default_factory=list)    # of those, not yet checked out
    after: Optional[CheckIn] = None                      # the next one logged


def station_at(rows: List[CheckIn], at: datetime) -> StationAt:
    """rows: the station's check-ins on the net, oldest first."""
    timed = [row for row in rows if not row.time_not_recorded]
    before = [row for row in timed if as_utc(row.checked_in_at) <= at]
    live = [row for row in before
            if row.status != StationStatus.CHECKED_OUT
            or (row.checked_out_at is not None and as_utc(row.checked_out_at) > at)]
    after = next((row for row in timed if as_utc(row.checked_in_at) > at), None)
    return StationAt(before, live, after)


def _row_place(row: CheckIn) -> Optional[str]:
    return place_key(row.coverage_site_id, row.operating_position, row.status)


def _left_before_next(seen: StationAt) -> Optional[datetime]:
    """When the station checked out, if that came before its next check-in.
    Moving somewhere else isn't checking out."""
    if not seen.live or seen.live[-1].status != StationStatus.CHECKED_OUT:
        return None
    left = as_utc(seen.live[-1].checked_out_at)
    if seen.after is not None and left >= as_utc(seen.after.checked_in_at) - SAME_MOMENT:
        return None
    return left


def same_as_next(seen: StationAt, frequency_id: Optional[int], place: Optional[str], in_person: bool) -> bool:
    """Whether the station's next check-in, logged by somebody else, would
    have been refused as a duplicate had this entry arrived first. What one
    of the two leaves blank counts as the same."""
    row = seen.after
    if row is None or _left_before_next(seen) is not None or bool(row.in_person) != in_person:
        return False
    if frequency_id is not None and row.frequency_id is not None and frequency_id != row.frequency_id:
        return False
    row_place = _row_place(row)
    return place is None or row_place is None or place == row_place


def left_at(seen: StationAt, place: Optional[str]) -> Optional[datetime]:
    """When a station given a row of its own at this place has since left it,
    or None while it is still there."""
    left = _left_before_next(seen)
    if left is not None:
        return left
    if seen.after is None:
        return None
    next_place = _row_place(seen.after)
    if next_place is not None and next_place != place:
        return as_utc(seen.after.checked_in_at)
    if seen.after.status == StationStatus.CHECKED_OUT and seen.after.checked_out_at is not None:
        return as_utc(seen.after.checked_out_at)
    return None


def _same(a, b) -> bool:
    return str(a).strip().casefold() == str(b).strip().casefold()


def merge_into(row: CheckIn, entry, status_in: StationStatus, at: datetime) -> List[dict]:
    """Fold a queued entry into the row that already logs it. Returns what
    differs, as {field, logged, entered}. entry: a CheckInCreate."""
    differences = []

    def settle(name, logged, entered):
        """The value to keep, noting a difference."""
        if entered is None or not str(entered).strip():
            return logged
        if logged is None or not str(logged).strip():
            return entered
        if not _same(logged, entered):
            differences.append({"field": name, "logged": str(logged), "entered": str(entered)})
        return logged

    for name in FILL_FIELDS:
        entered = getattr(entry, name)
        if name == "relayed_by" and entered:
            entered = entered.upper()
        kept = settle(name, getattr(row, name), entered)
        if kept != getattr(row, name):
            setattr(row, name, kept)

    custom = json.loads(row.custom_fields) if row.custom_fields else {}
    filled = {**custom, **{k: settle(k, custom.get(k), v) for k, v in (entry.custom_fields or {}).items()}}
    if filled != custom:
        row.custom_fields = json.dumps(filled)

    if row.frequency_id is None and entry.frequency_id is not None:
        row.frequency_id = entry.frequency_id
    reachable = json.loads(row.available_frequencies) if row.available_frequencies else []
    added = [f for f in entry.available_frequency_ids or [] if f not in reachable]
    if added:
        row.available_frequencies = json.dumps(reachable + added)

    if _row_place(row) is None and row.status != StationStatus.CHECKED_OUT:
        row.coverage_site_id = entry.coverage_site_id
        row.operating_position = entry.operating_position

    # A status the station had then says nothing about now, so it is only
    # pointed out: traffic to pass, say.
    if status_in not in (StationStatus.CHECKED_IN, row.status):
        differences.append({"field": "status", "logged": row.status.value, "entered": status_in.value})

    if as_utc(row.checked_in_at) > at:
        row.checked_in_at = at
    return differences
