"""Helpers for reconstructing check-ins from saved correction snapshots."""
import json
from datetime import datetime, timezone
from enum import Enum

from sqlalchemy import update

from app.audit import record_net_event
from app.models import CheckIn, CheckInRevision, Net


# Values displayed in the check-in list, CSV, report, or ICS-309. The time
# flags determine whether a row has a time and whether it belongs on ICS-309.
DOCUMENT_CHECK_IN_FIELDS = frozenset({
    "callsign", "name", "location", "grid_square", "skywarn_number",
    "weather_observation", "power_source", "power", "feedback", "notes",
    "relayed_by", "topic_response", "poll_response", "custom_fields",
    "status", "frequency_id", "available_frequencies", "operating_position",
    "coverage_site_id", "checked_in_at", "checked_out_at", "time_not_recorded",
    "in_person",
})


def snapshot_check_in(check_in):
    """Copy every persisted column so a deleted row can be reconstructed."""
    def encode(value):
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, Enum):
            return value.value
        return value

    # updated_at is an on-update server value and can be expired after an
    # autoflush. It is not needed by a document or the check-in response.
    return {column.name: encode(getattr(check_in, column.name)) for column in CheckIn.__table__.columns
            if column.name != 'updated_at'}


async def lock_sent_log(db, net):
    """Serialize writers before they read the values they may change."""
    if net and net.log_sent_at is not None:
        await db.execute(update(Net).where(Net.id == net.id)
                         .values(log_revision=Net.log_revision)
                         .execution_options(synchronize_session=False))


async def record_check_in_changes(db, net, user, changes):
    """Record one request's (row, before, action) changes in its transaction."""
    if not net or net.log_sent_at is None:
        return None
    recorded = []
    for check_in, before, action in changes:
        after = snapshot_check_in(check_in) if action == "edit" else None
        if action == "delete" or any(before.get(k) != after.get(k) for k in DOCUMENT_CHECK_IN_FIELDS):
            recorded.append((check_in, before, after, action))
    if not recorded:
        return None

    # The database serializes this increment, even when requests arrive at
    # once. Every row produced by this request uses the returned number.
    revision = (await db.execute(
        update(Net).where(Net.id == net.id).values(log_revision=Net.log_revision + 1)
        .returning(Net.log_revision)
    )).scalar_one()
    changed_at = datetime.now(timezone.utc)
    for check_in, before, after, action in recorded:
        db.add(CheckInRevision(
            net_id=net.id, check_in_id=check_in.id, revision=revision, action=action,
            before=json.dumps(before), after=json.dumps(after) if after is not None else None,
            changed_by_user_id=user.id if user else None, changed_at=changed_at,
        ))
    record_net_event(db, "check_in.corrected", user, net,
                     details={"revision": revision, "rows": len(recorded)})
    return revision


def reconstruct_check_ins(current_rows, revisions, revision):
    """Return snapshot dictionaries as of revision, without mutating inputs.

    Revisions must provide revision, check_in_id, and a JSON before snapshot.
    Undoing a delete reinserts the row in precisely the same way as an edit.
    """
    rows = {row["id"]: dict(row) for row in current_rows}
    for change in sorted(revisions, key=lambda item: item.revision, reverse=True):
        if change.revision > revision:
            rows[change.check_in_id] = json.loads(change.before)
    return list(rows.values())
