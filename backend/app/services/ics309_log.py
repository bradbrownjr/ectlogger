"""
The rows of a net's ICS-309 Communications Log, built in one place.

Used by the ICS-309 export (routers/nets_export.py::_build_ics309_data, which
also feeds the PDF) and by the ICS-309 closing email
(services/net_closure.py). Until 2026-10-22 each built its own copy of these
rows from the same data, so a row source added to one could be missed by the
other.

Rows are {time, from_station, from_msg_number, to_station, to_msg_number,
message} dicts, sorted by time. A Msg # is the message number the form's
FROM/TO "Msg #" columns carry: a traffic hop's message number (the
originator's NR) and an off-net entry's message ID, both on the FROM side;
blank otherwise. Nothing ECTLogger records is the receiving station's own
number, so the TO side is always blank for now.

The form these rows go on is the community ICS 309 Communications Log
(rev. Dec 2017), which ARES groups use; FEMA publishes no ICS 309. Its
block labels and log columns live here once (ICS309_LABELS,
ICS309_CSV_COLUMNS) for the CSV export, the closing email and its CSV; the
printed form (frontend ICS309PrintView.tsx) uses the same wording.
Sources, each with its own rule:
  - check-ins, never one checked in In person (CheckIn.in_person): the
    ICS-309 logs radio traffic, and an in-person station had no radio
  - chat messages (a photo reads "[Photo]", see chat_message_log_text),
    never system messages, and never a net-muted station's
    when the net hides them (Net.ics309_hide_muted_stations)
  - traffic hops logged on this net, metadata only (app/traffic/ics309.py)
  - accepted off-net log entries (models.OffNetLogEntry)
"""
from __future__ import annotations

import csv
import io
from typing import Iterable, List, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import OffNetLogEntry
from app.traffic.ics309 import (
    format_traffic_ics309_message,
    traffic_from_station,
    traffic_to_station,
)
from app.utils import (
    chat_message_log_text,
    check_in_time_for_net,
    format_time_for_net,
    redact_contact_info,
    to_display_tz,
)


# ========== THE FORM (ICS 309, rev. Dec 2017) ==========
ICS309_TITLE = "ICS 309 Communications Log"
ICS309_REVISION = "ICS 309 (rev. Dec 2017)"
ICS309_LABELS = {
    "incident": "1. Incident Name and Activation Number",
    "period": "2. Operational Period (Date/Time)",
    "net": "3. Radio Net Name (for NCS) or Position/Tactical Call",
    "operator": "4. Radio Operator (Name, Call Sign)",
    "log": "5. Communications Log",
    "prepared_by": "6. Prepared By (Name, Call Sign)",
    "prepared_at": "7. Date & Time Prepared",
    "page": "8. Page",
}
ICS309_CSV_COLUMNS = [
    "Time (24:00)", "From Call Sign/ID", "From Msg #", "To Call Sign/ID", "To Msg #", "Message",
]


def ics309_radio_net_name(net_name: str, channel: Optional[str]) -> str:
    """Block 3 for a net log kept by net control: the net's name and its channel."""
    return f"{net_name} ({channel})" if channel else net_name


def ics309_prepared_by(radio_operator: Optional[str], app_name: str) -> str:
    """Block 6, "Prepared By (Name, Call Sign)": net control keeps the log, so
    the net's credited NCS (the same value as block 4). A net with no NCS on
    record says it was prepared by the app instead of naming nobody."""
    from app.services.ncs_attribution import NCS_NOT_RECORDED
    if radio_operator and radio_operator != NCS_NOT_RECORDED:
        return radio_operator
    return f"{app_name} - Automated Log"


def ics309_csv(
    *,
    incident_name: str,
    period_from: Optional[str],
    period_to: Optional[str],
    radio_net_name: str,
    radio_operator: str,
    entries: Iterable[dict],
    prepared_by: str,
    prepared_at: Optional[str],
) -> str:
    """The ICS-309 as a spreadsheet: the form's blocks in order, block 5 with
    the form's columns. Shared by the ICS-309 CSV export and the closing
    email's attachment."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([ICS309_TITLE])
    writer.writerow([""])
    writer.writerow([f"{ICS309_LABELS['incident']}:", incident_name])
    writer.writerow([f"{ICS309_LABELS['period']}:", f"From: {period_from or ''}", f"To: {period_to or ''}"])
    writer.writerow([f"{ICS309_LABELS['net']}:", radio_net_name])
    writer.writerow([f"{ICS309_LABELS['operator']}:", radio_operator])
    writer.writerow([""])
    writer.writerow([ICS309_LABELS["log"]])
    writer.writerow(ICS309_CSV_COLUMNS)
    for entry in entries:
        writer.writerow([
            entry.get('time', ''),
            entry.get('from_station', ''),
            entry.get('from_msg_number', ''),
            entry.get('to_station', ''),
            entry.get('to_msg_number', ''),
            entry.get('message', ''),
        ])
    writer.writerow([""])
    writer.writerow([f"{ICS309_LABELS['prepared_by']}:", prepared_by])
    writer.writerow([f"{ICS309_LABELS['prepared_at']}:", prepared_at or ''])
    return output.getvalue()


async def get_accepted_off_net_entries(db: AsyncSession, net_id: int) -> List[OffNetLogEntry]:
    """The off-net entries that belong on this net's ICS-309. A station's own
    entry is left off until net control accepts it."""
    return list((await db.execute(
        select(OffNetLogEntry)
        .where(OffNetLogEntry.net_id == net_id, OffNetLogEntry.status == "accepted")
        .order_by(OffNetLogEntry.occurred_at)
    )).scalars().all())


def off_net_ics309_message(entry: OffNetLogEntry) -> str:
    """'Off-net via DMR TG 3123: Checked in (msg ID 8F3K2LQ7XN1P)'."""
    via = f"Off-net via {entry.channel}" if entry.channel else "Off-net"
    text = f"{via}: {entry.message}"
    if entry.message_id:
        text += f" (msg ID {entry.message_id})"
    return text


def build_ics309_rows(
    *,
    check_ins: Iterable,
    chat_messages: Iterable,
    traffic_entries: Iterable = (),
    off_net_entries: Iterable = (),
    muted_user_ids: Optional[set] = None,
    tz=None,
    started_at=None,
    closed_at=None,
    redact: bool = False,
    revision: Optional[int] = None,
    revision_changes: Optional[Iterable] = None,
) -> List[dict]:
    """Every ICS-309 row for one net, in the viewer's timezone.

    started_at/closed_at are the net's times already in *tz* (they decide
    whether a time needs its date shown, see format_time_for_net). redact
    scrubs email addresses and phone numbers from free text, for a guest's
    copy. Callers decide which traffic hops and off-net entries a viewer may
    see and pass only those."""
    if revision is not None and revision_changes is not None:
        from app.services.log_corrections import check_ins_at_revision
        check_ins = check_ins_at_revision(check_ins, revision_changes, revision, redact=redact)
    muted_user_ids = muted_user_ids or set()

    def when(value) -> str:
        return format_time_for_net(to_display_tz(value, tz), started_at, closed_at)

    def scrub(text):
        return redact_contact_info(text) if redact and text else text

    def check_in_entry(check_in):
        location = scrub(check_in.location)
        weather = scrub(check_in.weather_observation)
        location_info = f" from {location}" if location else ""
        weather_info = f" | WX: {weather}" if weather else ""
        return {
            'time': check_in_time_for_net(check_in, tz, started_at, closed_at),
            'from_station': check_in.callsign,
            'from_msg_number': '',
            'to_station': 'NET',
            'to_msg_number': '',
            'message': f"Check-in{location_info}{weather_info}",
        }

    rows = []
    for check_in in sorted(check_ins, key=lambda c: c.checked_in_at):
        original = getattr(check_in, 'revision_1_values', None)
        original_check_in = None
        if original:
            # CheckInResponse holds the already-redacted revision-1 snapshot.
            from app.schemas import CheckInResponse
            original_check_in = CheckInResponse.model_validate(original)
        if getattr(check_in, 'in_person', False):
            # A radio check-in changed to in person leaves a struck entry.
            if original_check_in and not original_check_in.in_person:
                entry = check_in_entry(original_check_in)
                entry.update(corrected=True, deleted=True, revision_1_values=None)
                rows.append(entry)
            continue
        entry = check_in_entry(check_in)
        if getattr(check_in, 'corrected', False):
            entry['corrected'] = True
            entry['deleted'] = getattr(check_in, 'deleted', False)
            entry['revision_1_values'] = (
                check_in_entry(original_check_in) if original_check_in and not original_check_in.in_person else None
            )
            if entry['revision_1_values'] is not None:
                entry['check_in_details'] = {'location': scrub(check_in.location) or '', 'weather': scrub(check_in.weather_observation) or ''}
                entry['revision_1_values']['check_in_details'] = {
                    'location': scrub(original_check_in.location) or '', 'weather': scrub(original_check_in.weather_observation) or '',
                }
        rows.append(entry)

    for msg in chat_messages:
        if msg.user_id is not None and msg.user_id in muted_user_ids:
            continue
        callsign = msg.user.callsign if msg.user and msg.user.callsign else ('System' if msg.is_system else 'Unknown')
        if callsign == 'System':
            continue
        rows.append({
            'time': when(msg.created_at),
            'from_station': callsign,
            'from_msg_number': '',
            'to_station': 'NET',
            'to_msg_number': '',
            'message': scrub(chat_message_log_text(msg.message)),
        })

    for entry in traffic_entries:
        rows.append({
            'time': when(entry.occurred_at),
            'from_station': traffic_from_station(entry.form, entry),
            'from_msg_number': entry.form.message_number or '',
            'to_station': traffic_to_station(entry),
            'to_msg_number': '',
            'message': format_traffic_ics309_message(entry.form, entry),
        })

    for entry in off_net_entries:
        rows.append({
            'time': when(entry.occurred_at),
            'from_station': entry.from_station,
            'from_msg_number': entry.message_id or '',
            'to_station': entry.to_station,
            'to_msg_number': '',
            'message': scrub(off_net_ics309_message(entry)),
        })

    # A row with no time recorded (a station added to a held log) goes last.
    rows.sort(key=lambda x: (not x.get('time'), x.get('time', '')))
    return rows
