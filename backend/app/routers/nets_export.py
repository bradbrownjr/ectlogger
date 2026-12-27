import csv
import io
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import settings
from app.teams.activity import change_activity_team, visible_activity_team
from app.services.team_nets import is_team_only
from app.database import get_db
from app.dependencies import get_current_user, get_current_user_optional
from app.audit import record_net_event
from app.models import CheckIn, CheckInRevision, Net, NetStatus, User, net_frequencies
from app.models import Form as TrafficFormModel
from app.permissions import (
    check_net_lifecycle_permission,
    check_net_permission,
    may_change_net_lifecycle,
    may_delete_demo_net,
    may_import_check_ins,
    net_access,
)
from app.schemas import Ics309LogResponse, NetResponse, NetCancelRequest
from app.services.csv_import import (
    MAX_IMPORT_WINDOW_DAYS,
    WIDE_IMPORT_WINDOW_HOURS,
    CsvImportConfig,
    ZoneInfo,
    ZoneInfoNotFoundError,
    build_frequency_token_map,
    decode_csv_bytes,
    local_naive_to_utc,
    process_csv_rows,
)
from app.services.check_in_columns import (
    available_frequencies,
    checked_in_frequency,
    field_value,
    format_frequency,
    load_field_definitions,
    net_log_fields,
)
from app.services.ics309_log import (
    build_ics309_rows, get_accepted_off_net_entries, ics309_csv, ics309_prepared_by, ics309_radio_net_name,
)
from app.services.demo_nets import delete_after_from
from app.services.log_corrections import lock_sent_log, record_check_in_changes
from app.services.long_stays import RowChanges, load_rows, move_check_outs_to_end
from app.services.net_claim import NET_CHANGED, claim_net, claim_or_409
from app.services.net_closure import close_net_and_notify
from app.services.net_log_due import email_released_log, release_due_log
from app.services.net_purge import purge_net
from app.traffic.formatters import format_form
from app.traffic.ics309 import get_ics309_muted_user_ids, get_net_traffic_log_entries
from app.services import section_check_ins
from app.traffic.rri_strip import make_nts_safe
from app.utils import GUEST_REDACTED_CHECK_IN_FIELDS, check_in_time_for_net, display_callsign, format_time_for_net, redact_contact_info, resolve_display_tz, to_display_tz

router = APIRouter()

@router.get("/{net_id}/export/csv")
async def export_net_csv(
    net_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """Export net check-ins as CSV. Open to anyone, like the ICS-309 and the
    net report: it holds nothing the public check-in list doesn't already
    show, and a guest gets the same contact-info redaction that list applies
    (GUEST_REDACTED_CHECK_IN_FIELDS). Until 2026-09-25 it was net-manager
    and admin only, while the Export button showed for every viewer of a
    closed net."""
    # Get net with check-ins and frequencies
    result = await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.check_ins).selectinload(CheckIn.frequency)
        ).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # A guest sees free text with contact details redacted, as in the list.
    redact = current_user is None
    def shown(check_in, field):
        value = getattr(check_in, field)
        if redact and field in GUEST_REDACTED_CHECK_IN_FIELDS:
            return redact_contact_info(value)
        return value

    freq_map = {f.id: f for f in net.frequencies}
    # The net's own fields (FLDIGI, ...) that it turned on and someone filled
    # in. The built-in columns stay fixed, because the CSV import matches on
    # their names (services/csv_import.py).
    custom_fields = net_log_fields(
        net.field_config, await load_field_definitions(db), net.check_ins, custom_only=True,
    )

    # Display times in the requesting user's timezone preference (falls back to
    # UTC if they prefer UTC or haven't got a timezone on file yet)
    tz = resolve_display_tz(current_user)
    display_started_at = to_display_tz(net.started_at, tz)
    display_closed_at = to_display_tz(net.closed_at, tz)

    # Create CSV in memory
    output = io.StringIO()
    writer = csv.writer(output)

    # Build headers - add topic/poll columns if enabled
    headers = [
        "Check-in Time", "Callsign", "Name", "Location", "Frequency",
        "Available Frequencies", "Spotter #", "Weather Observation",
        "Power Src", "Power", "Feedback", "Notes", "Relayed By",
        *(field.label for field in custom_fields), "Status",
    ]
    if net.topic_of_week_enabled:
        headers.append("Topic Response")
    if net.poll_enabled:
        headers.append("Poll Response")
    # Only a log that recorded who stations answered for (a section's net)
    represents = any(check_in.represents_as for check_in in net.check_ins)
    if represents:
        headers.extend(section_check_ins.CSV_COLUMNS)
    writer.writerow(headers)

    # Write check-ins
    for check_in in sorted(net.check_ins, key=lambda x: x.checked_in_at):
        row = [
            check_in_time_for_net(check_in, tz, display_started_at, display_closed_at),
            check_in.callsign,
            check_in.name,
            shown(check_in, "location"),
            checked_in_frequency(check_in, freq_map),
            available_frequencies(check_in, freq_map),
            check_in.skywarn_number or "",
            shown(check_in, "weather_observation") or "",
            check_in.power_source or "",
            check_in.power or "",
            shown(check_in, "feedback") or "",
            shown(check_in, "notes") or "",
            check_in.relayed_by or "",
            *(field_value(check_in, field, redact) for field in custom_fields),
            check_in.status.value if check_in.status else ""
        ]
        if net.topic_of_week_enabled:
            row.append(shown(check_in, "topic_response") or "")
        if net.poll_enabled:
            row.append(check_in.poll_response or "")
        if represents:
            name, *rest = section_check_ins.csv_values(check_in)
            row.extend([redact_contact_info(name) if redact else name, *rest])
        writer.writerow(row)
    
    # Prepare response
    output.seek(0)
    # A corrected log only; the log as sent (revision 0) keeps its plain name
    revision_suffix = f"-rev{net.log_revision}" if net.log_sent_at and net.log_revision else ""
    filename = f"{net.name.replace(' ', '_')}_{display_started_at.strftime('%Y%m%d') if display_started_at else 'draft'}{revision_suffix}.csv"
    
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


def _parse_import_datetime(
    raw: Optional[str],
    import_zone: ZoneInfo,
    assume_utc: bool,
    field_label: str,
) -> Optional[datetime]:
    """Parse an operator-supplied net start/end time into naive UTC.

    Deliberately takes a string rather than letting FastAPI coerce a datetime:
    a naive ISO value would be read as UTC, but these times must follow the same
    assume_utc / timezone_name contract as the CSV rows themselves. Otherwise an
    operator who unchecks UTC and types 19:00 gets a window in UTC and rows in
    their local zone, and every row silently lands hours away from the window.
    An explicit offset in the string always wins, matching parse_checkin_timestamp.
    """
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid {field_label}: '{raw}'. Use the format YYYY-MM-DDTHH:MM.",
        )
    if parsed.tzinfo is not None:
        return parsed.astimezone(timezone.utc).replace(tzinfo=None)
    return local_naive_to_utc(parsed, import_zone, assume_utc)


@router.post("/{net_id}/import/csv")
async def import_net_csv(
    net_id: int,
    file: UploadFile = File(...),
    timezone_name: str = Form("UTC"),
    assume_utc: bool = Form(False),
    net_started_at: Optional[str] = Form(None),
    net_closed_at: Optional[str] = Form(None),
    close_net_on_import: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Import net check-ins from CSV.

    Works on any net status. A draft or scheduled net is a *backfill*: the net
    ran off-app, so the operator must supply the real start and end times, which
    both scope the import and become the net's recorded times. Lobby, active,
    closed and archived nets keep their previous behavior when the new
    parameters are omitted.
    """
    result = await db.execute(
        select(Net).options(
            selectinload(Net.frequencies)
        ).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()

    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    # permissions.may_import_check_ins, which the Import button also reads:
    # net control on this net, or the schedule's net staff (who can start a
    # net, so can also backfill its log -- a scheduled net with no NetRole yet
    # is exactly the one a backfill is for).
    if not may_import_check_ins(await net_access(db, net, current_user)):
        raise HTTPException(status_code=403, detail="Not authorized to import into this net")

    if not file.filename:
        raise HTTPException(status_code=400, detail="No CSV file uploaded")

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="Uploaded file is empty")

    csv_text = decode_csv_bytes(raw_bytes)
    reader = csv.DictReader(io.StringIO(csv_text))
    if not reader.fieldnames:
        raise HTTPException(status_code=400, detail="CSV header row is missing")

    # Built before the window is derived: parsing the prompted times needs the zone.
    try:
        import_zone = ZoneInfo("UTC") if assume_utc else ZoneInfo(timezone_name)
    except ZoneInfoNotFoundError:
        raise HTTPException(status_code=400, detail=f"Invalid import timezone '{timezone_name}'")

    prompted_start = _parse_import_datetime(net_started_at, import_zone, bool(assume_utc), "net start time")
    prompted_end = _parse_import_datetime(net_closed_at, import_zone, bool(assume_utc), "net end time")

    # ========== VALIDATION ==========
    is_backfill = net.status in (NetStatus.DRAFT, NetStatus.SCHEDULED)

    if is_backfill and (prompted_start is None or prompted_end is None):
        raise HTTPException(
            status_code=400,
            detail=(
                "Importing into a draft or scheduled net needs the net's actual start "
                "and end times, since the net has none recorded."
            ),
        )

    if prompted_start is not None and prompted_end is not None:
        if prompted_end <= prompted_start:
            raise HTTPException(status_code=400, detail="Net end time must be after the net start time.")
        window_span = prompted_end - prompted_start
        if window_span > timedelta(days=MAX_IMPORT_WINDOW_DAYS):
            # Also a guard, not just a sanity check: time-only rows generate one
            # candidate per day in the window, so an unbounded window is cheap
            # CPU amplification on an authenticated upload endpoint.
            raise HTTPException(
                status_code=400,
                detail=(
                    f"The net start and end times are more than {MAX_IMPORT_WINDOW_DAYS} days "
                    "apart. Check the dates you entered."
                ),
            )

    if close_net_on_import and (prompted_start is None or prompted_end is None):
        raise HTTPException(
            status_code=400,
            detail="Provide the net start and end times to close the net on import.",
        )

    if close_net_on_import and prompted_end > datetime.utcnow() + timedelta(minutes=5):
        raise HTTPException(
            status_code=400,
            detail="A net cannot be closed with an end time in the future.",
        )

    warnings: list[str] = []
    if prompted_start is not None and prompted_end is not None:
        if prompted_end - prompted_start > timedelta(hours=WIDE_IMPORT_WINDOW_HOURS):
            warnings.append(
                f"The net start and end times span more than {WIDE_IMPORT_WINDOW_HOURS} hours. "
                "Rows that give only a time of day (like 7:05 PM) may be rejected as ambiguous; "
                "give those rows a full date."
            )

    # ========== TIME WINDOW ==========
    def to_utc_naive(value: Optional[datetime]) -> Optional[datetime]:
        if value is None:
            return None
        if value.tzinfo is not None:
            return value.astimezone(timezone.utc).replace(tzinfo=None)
        return value

    if prompted_start is not None:
        net_window_start = prompted_start
    else:
        net_window_start = to_utc_naive(net.started_at or net.created_at)

    if prompted_end is not None:
        # The 10-minute grace exists because a paper log's last entry is often
        # written at or just past the closing minute. It widens the *parse
        # window* only -- net.closed_at below is stamped with the raw prompted
        # end, never this padded value.
        net_window_end = prompted_end + timedelta(minutes=10)
    else:
        close_base = to_utc_naive(net.closed_at)
        net_window_end = (
            (close_base + timedelta(minutes=10)) if close_base
            else (datetime.utcnow() + timedelta(minutes=10))
        )

    config = CsvImportConfig(
        net_id=net.id,
        net_window_start=net_window_start,
        net_window_end=net_window_end,
        import_zone=import_zone,
        assume_utc=bool(assume_utc),
        frequency_token_map=build_frequency_token_map(net.frequencies),
        checked_in_by_id=current_user.id,
    )

    svc_result = process_csv_rows(reader, config)

    # Resolve user IDs for callsigns that match registered accounts
    imported_rows: list[CheckIn] = []
    for payload in svc_result.row_payloads:
        callsign = payload["callsign"]
        user_result = await db.execute(
            select(User).where(
                (User.callsign == callsign)
                | (User.gmrs_callsign == callsign)
                | (User.callsigns.like(f'%"{callsign}"%'))
            )
        )
        matched_user = user_result.scalar_one_or_none()
        payload["user_id"] = matched_user.id if matched_user else None
        payload.update(await section_check_ins.for_new_check_in(db, net, callsign, payload.pop("represents_given", {})))
        imported_rows.append(CheckIn(**payload))

    # ========== PERSIST, AND CLOSE IF THIS WAS A BACKFILL ==========
    # Closing is gated on imported_rows: if every row was rejected, recording the
    # net as closed with nobody in it is the worst outcome available -- it makes
    # the log permanently wrong and moves the retry onto a different code path.
    # Leave it scheduled, report the errors, let the operator fix the file.
    should_close = bool(close_net_on_import and is_backfill and imported_rows)

    # Its end is about to be written, by closing it or correcting its times
    corrects_end = not is_backfill and prompted_end is not None and net.closed_at is not None
    if (should_close or corrects_end) and not await claim_net(db, net):
        raise HTTPException(status_code=409, detail="This net changed a moment ago, so nothing was imported. Refresh the page and try again.")

    if imported_rows:
        db.add_all(imported_rows)

    if should_close:
        # Flush so the new rows exist in the transaction, then reload the
        # relationship: close_net_and_notify builds the emailed log from
        # net.check_ins, which would otherwise be the stale pre-import list.
        await db.flush()
        await db.refresh(net, attribute_names=["check_ins"])
        # Commits the check-ins and the closure together, then broadcasts and
        # mails the log. The system chat message is suppressed: it would be
        # stamped after closed_at and render out of order in the official log.
        await close_net_and_notify(
            db,
            net,
            current_user,
            closed_at=prompted_end,
            started_at=prompted_start,
            post_chat_message=False,
        )
    else:
        if close_net_on_import and is_backfill and not imported_rows:
            warnings.append(
                "The net was left scheduled because no rows could be imported. "
                "Fix the errors below and import again to close it."
            )
        if not is_backfill and (prompted_start is not None or prompted_end is not None):
            # Correcting the recorded times on a net that already ran. No
            # re-close: the net's lifecycle is unchanged, only its timestamps.
            if prompted_start is not None:
                net.started_at = prompted_start
            if corrects_end:
                # As Edit Net does: no check-out stays later than the net's end
                await lock_sent_log(db, net)
                moved = RowChanges()
                move_check_outs_to_end(await load_rows(db, net.id), prompted_end, moved)
                await record_check_in_changes(db, net, current_user, moved.as_list())
                net.closed_at = prompted_end
        if imported_rows or db.dirty:
            await db.commit()

    if imported_rows:
        # A CSV import bypasses create_check_in entirely, so unlike a live
        # check-in it leaves no trace in the Activity Log on its own. Posted
        # after the commit above, so it's stamped at the real time the import
        # ran rather than backdated into the historical window it just wrote.
        from app.main import post_system_message
        summary = f"{display_callsign(current_user)} imported {len(imported_rows)} check-in(s) from CSV"
        if svc_result.skipped or svc_result.errors:
            summary += f" ({svc_result.skipped} skipped, {len(svc_result.errors)} error(s))"
        await post_system_message(net_id, summary, db)

    max_errors = 50
    errors = svc_result.errors
    return {
        "imported": len(imported_rows),
        "skipped": svc_result.skipped,
        "errors": errors[:max_errors],
        "error_count": len(errors),
        "errors_truncated": len(errors) > max_errors,
        "net_window_start": net_window_start.isoformat() if net_window_start else None,
        "net_window_end": net_window_end.isoformat() if net_window_end else None,
        "timezone_used": "UTC" if assume_utc else timezone_name,
        "assume_utc": bool(assume_utc),
        "warnings": warnings,
        "closed": should_close,
        "net_status": net.status.value if net.status else None,
    }


async def _build_ics309_data(db: AsyncSession, net: Net, current_user: Optional[User], revision: Optional[int] = None) -> dict:
    """Single source of truth for the ICS-309 Communications Log content --
    header fields plus the merged/sorted check-in + chat + traffic log rows.
    Shared by export_net_ics309's csv and json formats (and, via the json
    format, by the frontend's ICS309PrintView PDF) so there is exactly one
    place that assembles this log, not one per output format.

    current_user may be None (a guest viewing a public net's report) -- in
    that case check-in/chat free text is scrubbed of anything that looks
    like an email or phone number, same as the REST list endpoints."""
    redact = current_user is None
    freq_strings = [format_frequency(f) for f in net.frequencies]
    freq_list = ", ".join(freq_strings) if freq_strings else "Multiple"

    # Get NCS info — every credited NCS, oldest assignment first, or "Not
    # recorded" (services/ncs_attribution.py). All of them rather than a single row: a net
    # can legitimately be run by several NCS at once (see nets_core.py::get_net
    # for the full reasoning), and picking the most-recently-assigned one put
    # the wrong operator on the official ICS-309 for both multi-NCS nets and
    # single-NCS rotation nets (the rotation's scheduled pick is assigned ~24h
    # ahead, so any later grant outranked them).
    from app.services.ncs_attribution import NCS_NOT_RECORDED, net_ncs_attribution
    ncs_callsign, ncs_name = await net_ncs_attribution(db, net.id)
    if not ncs_callsign:
        ncs_callsign = NCS_NOT_RECORDED

    # Display times in the requesting user's timezone preference (falls back to
    # UTC if they prefer UTC or haven't got a timezone on file yet)
    tz = resolve_display_tz(current_user)
    display_started_at = to_display_tz(net.started_at, tz)
    display_closed_at = to_display_tz(net.closed_at, tz)

    started_at = display_started_at.strftime("%Y-%m-%d %H:%M:%S") if display_started_at else "N/A"
    closed_at = display_closed_at.strftime("%Y-%m-%d %H:%M:%S") if display_closed_at else "N/A"

    # Get chat messages
    from app.models import ChatMessage
    chat_result = await db.execute(
        select(ChatMessage)
        .options(selectinload(ChatMessage.user))
        .where(ChatMessage.net_id == net.id)
        .order_by(ChatMessage.created_at.asc())
    )
    chat_messages = chat_result.scalars().all()

    # Stations net-muted (ChatNetMute) for spam/disruption -- excluded from
    # this log's chat rows when the net opts in (on by default). See
    # get_ics309_muted_user_ids's docstring.
    muted_user_ids = (
        await get_ics309_muted_user_ids(db, net.id)
        if net.ics309_hide_muted_stations
        else set()
    )

    # Traffic rows are metadata only, never the message body, and only on a
    # net that opted into ICS-309 (TRAFFIC-HANDLING-DESIGN.md D3's "ICS-309
    # consequence"). Off-net entries are left out of a guest's copy: they are
    # the team's own record and can name a site that's shown only to staff.
    traffic_entries = await get_net_traffic_log_entries(db, net.id) if net.ics309_enabled else []
    off_net_entries = await get_accepted_off_net_entries(db, net.id) if current_user else []
    # Untouched logs keep the original ORM path. Corrected logs use the same
    # reconstruction and redaction as the check-in list.
    selected = None
    changes = None
    if revision is not None or (net.log_sent_at and net.log_revision):
        if not net.log_sent_at:
            raise HTTPException(status_code=400, detail="This log has not been sent")
        selected = net.log_revision if revision is None else revision
        if selected is None or selected < 0 or selected > net.log_revision:
            raise HTTPException(status_code=400, detail="Revision does not exist")
        changes = (await db.execute(select(CheckInRevision).where(CheckInRevision.net_id == net.id, CheckInRevision.revision > 0)
                                    .order_by(CheckInRevision.revision, CheckInRevision.id))).scalars().all()
    log_entries = build_ics309_rows(
        check_ins=net.check_ins,
        revision=selected,
        revision_changes=changes,
        chat_messages=chat_messages,
        traffic_entries=traffic_entries,
        off_net_entries=off_net_entries,
        muted_user_ids=muted_user_ids,
        tz=tz,
        started_at=display_started_at,
        closed_at=display_closed_at,
        redact=redact,
    )

    radio_operator = f"{ncs_name} / {ncs_callsign}" if ncs_name else ncs_callsign
    return {
        'incident_name': net.name,
        'operational_period_from': started_at,
        'operational_period_to': closed_at,
        # "Cory / KU1U" when a single named NCS ran the net; just the callsign
        # list when there are several (or no name on file), since repeating the
        # list on both sides of the slash reads as an error on the form.
        'radio_operator': radio_operator,
        'channel': freq_list,
        'entries': log_entries,
        'prepared_by': ics309_prepared_by(radio_operator, settings.app_name),
        'prepared_at': closed_at,
        'display_started_at': display_started_at,
    }


@router.get("/{net_id}/export/ics309")
async def export_net_ics309(
    net_id: int,
    format: str = Query("csv"),
    revision: Optional[int] = None,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """Export net as an ICS-309 Communications Log: CSV (?format=csv, the
    default, for spreadsheet/filing use) or structured JSON (?format=json,
    consumed by the frontend's ICS309PrintView for a form-accurate PDF, and
    by NetReport.tsx -- a page intentionally open to guests). Reading this
    is no more sensitive than the check-in list and chat, both already open
    to guests: callsign and licensee name are public via the FCC ULS, and
    free text is redacted for guests the same way as those endpoints."""
    if format not in ("csv", "json"):
        raise HTTPException(status_code=400, detail="format must be 'csv' or 'json'")

    # Get net with check-ins, frequencies, and owner
    result = await db.execute(
        select(Net).options(
            selectinload(Net.frequencies),
            selectinload(Net.check_ins).selectinload(CheckIn.frequency),
            selectinload(Net.check_ins).selectinload(CheckIn.user),
            selectinload(Net.owner)
        ).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()

    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    data = await _build_ics309_data(db, net, current_user, revision)

    if format == "json":
        return Ics309LogResponse(**{k: v for k, v in data.items() if k != 'display_started_at'})

    # The form's blocks and columns, shared with the closing email's CSV
    csv_text = ics309_csv(
        incident_name=data['incident_name'],
        period_from=data['operational_period_from'],
        period_to=data['operational_period_to'],
        radio_net_name=ics309_radio_net_name(data['incident_name'], data['channel']),
        radio_operator=data['radio_operator'],
        entries=data['entries'],
        prepared_by=data['prepared_by'],
        prepared_at=data['prepared_at'],
    )

    # Prepare response
    display_started_at = data['display_started_at']
    date_str = display_started_at.strftime('%Y%m%d') if display_started_at else 'draft'
    filename = f"ICS309_{net.name.replace(' ', '_')}_{date_str}.csv"

    return StreamingResponse(
        iter([csv_text]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.get("/{net_id}/export/rri-strips")
async def export_net_rri_strips(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Export this net's traffic as one line per report, oldest first --
    built for pasting straight into a spreadsheet or Winlink template,
    matching how receiving stations actually use RRI/WX strip data (see
    TRAFFIC-HANDLING-DESIGN.md's RRI strip section). Every form type is
    included via format_form()'s own per-type dispatch (Radiogram/ICS-213
    canonical text alongside RRI/WX strip lines), not just strip types.

    RRI's minus->M substitution is applied to strip lines unconditionally
    and is NOT offered as a choice, because "M" is simply how a negative
    number is written in an RRI strip -- the strip specs say so in the field
    definition itself ("TEMP DEG F (### M=MINUS)"), so an operator following
    the form would never enter a literal "-5" in the first place. This just
    normalizes the case where they did. It is deliberately NOT applied to
    Radiogram/ICS-213 lines: "M" is not a general NTS proword for a minus
    sign (ordinary radiogram text spells a hyphen out as "DASH" -- see
    app/traffic/nts_text.py), and blanket-substituting would corrupt
    legitimate hyphenated free text like a route number.
    """
    net_result = await db.execute(select(Net).where(Net.id == net_id))
    net = net_result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    if not await check_net_permission(db, net, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to export this net")

    forms_result = await db.execute(
        select(TrafficFormModel)
        .options(selectinload(TrafficFormModel.definition))
        .where(TrafficFormModel.net_id == net_id)
        .order_by(TrafficFormModel.filed_at)
    )
    forms = forms_result.scalars().all()

    lines = []
    for form in forms:
        line = format_form(form)
        if form.definition.output_format in ("rri_strip", "rri_strip_raw"):
            line = make_nts_safe(line)
        lines.append(line)

    filename = f"Traffic_{net.name.replace(' ', '_')}.txt"

    return StreamingResponse(
        iter(['\n'.join(lines)]),
        media_type="text/plain",
        headers={"Content-Disposition": f"attachment; filename={filename}"}
    )


@router.delete("/{net_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_net(
    net_id: int,
    expected_status: Optional[NetStatus] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Delete a net. expected_status is the status the person was shown when
    they confirmed; 409 when the net has another one by now, such as a closed
    net somebody else has just reopened."""
    result = await db.execute(select(Net).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # A demo net that isn't running can also be deleted by whoever may close
    # it (permissions.may_delete_demo_net, NetActions.delete_demo).
    access = await net_access(db, net, current_user)
    if not (may_change_net_lifecycle(access) or may_delete_demo_net(access)):
        raise HTTPException(status_code=403, detail="Not authorized to delete this net")

    # A page from before expected_status existed sends none. A running net may
    # be deleted on purpose (the Nets page), but not a reopened one from there.
    running = net.status in (NetStatus.ACTIVE, NetStatus.LOBBY)
    if expected_status is not None and expected_status != net.status or expected_status is None and running and net.reopened_at:
        raise HTTPException(status_code=409, detail=(
            "This net has been reopened, so it wasn't deleted." if running and net.reopened_at
            else "This net has changed, so it wasn't deleted. Refresh the page and try again."))

    # Every row that belongs to the net goes with it (services/net_purge.py);
    # until 2026-12-03 this was db.delete(net), which left rows behind in
    # every table without an ORM cascade.
    if not await purge_net(db, net, current_user, "manual"):
        raise HTTPException(status_code=409, detail="This net has changed, so it wasn't deleted. Refresh the page and try again.")

    return None


@router.post("/{net_id}/cancel", response_model=NetResponse)
async def cancel_net(
    net_id: int,
    request: NetCancelRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Cancel a net that hasn't happened yet.

    Unlike delete_net, this keeps the row (marked CANCELLED) instead of
    removing it, so the occurrence stays visible in Archived Nets and the
    reminder scheduler sees it as intentionally skipped rather than "never
    created" - see services/skip_dates.py::is_skipped_occurrence.
    """
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()

    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    if not await check_net_lifecycle_permission(db, net, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to cancel this net")

    if net.status not in (NetStatus.DRAFT, NetStatus.SCHEDULED):
        raise HTTPException(status_code=400, detail="Only draft or scheduled nets can be cancelled")

    await claim_or_409(db, net)
    net.status = NetStatus.CANCELLED
    net.cancelled_at = datetime.utcnow()
    net.cancel_reason = request.reason
    record_net_event(db, "net.cancelled", current_user, net,
                     details={"reason": request.reason} if request.reason else None)
    await db.commit()
    await db.refresh(net, ['frequencies'])

    from app.main import manager
    await manager.broadcast({
        "type": "net_status_change",
        "data": {
            "net_id": net_id,
            "status": "cancelled",
        }
    }, net_id)

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/restore", response_model=NetResponse)
async def restore_net(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Restore a cancelled net back to Draft or Scheduled.

    Mirrors unarchive_net. Whether it lands in DRAFT or SCHEDULED is derived
    from scheduled_start_time (the same signal that determines it elsewhere)
    since cancelling doesn't separately remember the pre-cancel status.
    """
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()

    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    if not await check_net_lifecycle_permission(db, net, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to restore this net")

    if net.status != NetStatus.CANCELLED:
        raise HTTPException(status_code=400, detail="Only cancelled nets can be restored")

    await claim_or_409(db, net)
    net.status = NetStatus.SCHEDULED if net.scheduled_start_time is not None else NetStatus.DRAFT
    net.cancelled_at = None
    net.cancel_reason = None
    record_net_event(db, "net.restored", current_user, net)
    await db.commit()
    await db.refresh(net, ['frequencies'])

    from app.main import manager
    await manager.broadcast({
        "type": "net_status_change",
        "data": {
            "net_id": net_id,
            "status": net.status.value,
        }
    }, net_id)

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/archive", response_model=NetResponse)
async def archive_net(
    net_id: int,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Archive a closed net. A log still waiting to go out after the close
    (services/net_log_due.py) goes now: whoever archives it is done."""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    if not await check_net_lifecycle_permission(db, net, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to archive this net")
    
    if net.status != NetStatus.CLOSED:
        raise HTTPException(status_code=400, detail="Only closed nets can be archived")

    # Closed with "finish the log later": archive waits for the log to go out.
    if net.log_held_since is not None:
        raise HTTPException(status_code=400, detail="Send this net's log before archiving it")
    
    waiting, closer_id = net.log_due_at is not None, net.log_due_user_id
    if waiting:
        if not await release_due_log(db, net, status=NetStatus.ARCHIVED):
            raise HTTPException(status_code=409, detail=NET_CHANGED)
    else:
        await claim_or_409(db, net)
        net.status = NetStatus.ARCHIVED
    record_net_event(db, "net.archived", current_user, net)
    await db.commit()
    await db.refresh(net, ['frequencies'])

    # Broadcast net status change so other clients viewing this net (e.g. a second
    # manager with the archive/delete prompt open) update immediately instead of
    # keeping a stale prompt for an action that already happened.
    from app.main import manager
    await manager.broadcast({
        "type": "net_status_change",
        "data": {
            "net_id": net_id,
            "status": "archived",
        }
    }, net_id)
    if waiting:
        background_tasks.add_task(email_released_log, db.bind, net_id, closer_id, net.close_recorded_at)

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/unarchive", response_model=NetResponse)
async def unarchive_net(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Unarchive an archived net back to closed status"""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    net = result.scalar_one_or_none()
    
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    if not await check_net_lifecycle_permission(db, net, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to unarchive this net")
    
    if net.status != NetStatus.ARCHIVED:
        raise HTTPException(status_code=400, detail="Only archived nets can be unarchived")
    
    await claim_or_409(db, net)
    net.status = NetStatus.CLOSED
    record_net_event(db, "net.unarchived", current_user, net)
    await db.commit()
    await db.refresh(net, ['frequencies'])

    # Broadcast symmetrically with archive_net so other clients see the net
    # revert to closed instead of continuing to treat it as archived.
    from app.main import manager
    await manager.broadcast({
        "type": "net_status_change",
        "data": {
            "net_id": net_id,
            "status": "closed",
        }
    }, net_id)

    return NetResponse.from_orm(net, signed_in=True)


@router.post("/{net_id}/clone", response_model=NetResponse)
async def clone_net(
    net_id: int,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Clone a net with its settings, frequencies, and field configuration"""
    result = await db.execute(
        select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id)
    )
    original_net = result.scalar_one_or_none()
    
    if not original_net:
        raise HTTPException(status_code=404, detail="Net not found")
    
    # Create new net with copied settings
    new_net = Net(
        name=f"{original_net.name} (Copy)",
        description=original_net.description,
        owner_id=current_user.id,
        field_config=original_net.field_config,
        status=NetStatus.DRAFT,
        # Clone copies only the frequencies and check-in fields, not the
        # net's other settings, so it starts with no ICS-205 plan.
        channel_plan_entries=[],
        # Goes with the team link below, so a copy is never opened to everyone.
        team_only=is_team_only(original_net),
        # A copy of a demo net is a demo net too (services/demo_nets.py).
        is_demo=bool(original_net.is_demo),
        delete_after=delete_after_from() if original_net.is_demo else None,
    )
    db.add(new_net)
    await db.flush()
    await change_activity_team(db, new_net, original_net.team_id, current_user, cloning=True)
    
    # Copy frequencies
    for freq in original_net.frequencies:
        await db.execute(
            net_frequencies.insert().values(net_id=new_net.id, frequency_id=freq.id)
        )
    
    await db.commit()
    await db.refresh(new_net, ['frequencies'])
    
    return NetResponse.from_orm(new_net, signed_in=True, team=await visible_activity_team(db, new_net, current_user))


