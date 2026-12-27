"""Helpers for reconstructing check-ins from saved correction snapshots."""
import json
from datetime import datetime, timezone
from enum import Enum

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.exc import InvalidRequestError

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
    "in_person", "represents", "represents_as", "represents_remote",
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
    """Serialize writers before they read the values they may change, and
    settle whether the log has been sent: the net may have closed, or been
    reopened, since *net* was read."""
    if net:
        await db.execute(update(Net).where(Net.id == net.id)
                         .values(log_revision=Net.log_revision)
                         .execution_options(synchronize_session=False))
        await db.refresh(net, ["log_sent_at", "log_revision"])


async def reread_check_in(db, check_in):
    """*check_in* as the database has it, after lock_sent_log: another request
    may have changed it while this one waited, and an edit builds on what is
    there (custom fields are one JSON value). 404 when it was deleted."""
    try:
        await db.refresh(check_in)
        await db.refresh(check_in, ['user'])
    except InvalidRequestError:
        raise HTTPException(status_code=404, detail="Check-in not found")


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
    # The log no longer says what was emailed, if it has been (net_reopen.py).
    revision = (await db.execute(
        update(Net).where(Net.id == net.id).values(
            log_revision=Net.log_revision + 1, log_emailed_digest=None)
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


def check_ins_at_revision(check_ins, changes, selected, *, redact=False):
    """Rebuild and redact the rows shared by check-in and ICS-309 reads."""
    from types import SimpleNamespace
    from app.schemas import CheckInResponse

    current = [snapshot_check_in(row) for row in check_ins]
    rows = {row['id']: row for row in reconstruct_check_ins(current, changes, selected)}
    # The log as sent, revision 0, is what a corrected value is struck against
    originals = {row['id']: row for row in reconstruct_check_ins(current, changes, 0)}
    deleted_ids = set()
    changed_ids = {change.check_in_id for change in changes if change.revision <= selected}
    for change in changes:
        if change.revision <= selected and change.action == 'delete':
            rows[change.check_in_id] = json.loads(change.before)
            deleted_ids.add(change.check_in_id)
    users = {row.id: row.user for row in check_ins}

    def response(snapshot):
        obj = SimpleNamespace(**snapshot, user=users.get(snapshot['id']))
        return CheckInResponse.from_orm(obj, redact=redact)

    result = []
    for row in rows.values():
        original = originals.get(row['id'])
        item = response(row)
        item.corrected = row['id'] in changed_ids
        item.deleted = row['id'] in deleted_ids
        item.original_values = response(original).model_dump(mode='json', exclude={'original_values'}) if item.corrected and original else None
        result.append(item)
    return sorted(result, key=lambda item: (item.checked_in_at.isoformat(), item.id))
