"""The ICS-309 follows the community ICS 309 Communications Log (rev. Dec
2017): its block labels, its FROM/TO Call Sign/ID and Msg # columns, and a
Prepared By that names net control (GitHub #23). services/ics309_log.py holds
the labels, columns and CSV once for the export and the closing email."""
import csv
import io
from datetime import datetime
from types import SimpleNamespace

from app.email.net_logs import build_ics309_log_email
from app.models import TrafficAction
from app.services.ics309_log import (
    ICS309_CSV_COLUMNS,
    build_ics309_rows,
    ics309_csv,
    ics309_prepared_by,
)
from app.services.ncs_attribution import NCS_NOT_RECORDED


def _traffic_entry(message_number):
    form = SimpleNamespace(
        form_type="radiogram", message_number=message_number, precedence="R",
        addressee_display="PORTLAND ME", station_of_origin="W1ORIG",
    )
    return SimpleNamespace(
        form=form, sequence=1, reported_by=None, handed_to="K1NEXT", path_name=None,
        action=TrafficAction.RELAYED, occurred_at=datetime(2026, 11, 10, 19, 5),
    )


def _off_net_entry(message_id):
    return SimpleNamespace(
        from_station="KC1FLD", to_station="EOC", channel="Winlink", message="Status report",
        message_id=message_id, occurred_at=datetime(2026, 11, 10, 19, 10),
    )


def _check_in():
    return SimpleNamespace(
        callsign="K1COVE", checked_in_at=datetime(2026, 11, 10, 19, 1), in_person=False,
        location=None, weather_observation=None,
    )


def _rows(**kwargs):
    started = datetime(2026, 11, 10, 19, 0)
    return build_ics309_rows(
        check_ins=kwargs.get("check_ins", []), chat_messages=[],
        traffic_entries=kwargs.get("traffic", []), off_net_entries=kwargs.get("off_net", []),
        started_at=started, closed_at=datetime(2026, 11, 10, 20, 0),
    )


def test_traffic_hop_carries_its_message_number_on_the_from_side():
    [row] = _rows(traffic=[_traffic_entry("21")])
    assert row["from_station"] == "W1ORIG"
    assert row["from_msg_number"] == "21"
    assert row["to_station"] == "K1NEXT"
    assert row["to_msg_number"] == ""


def test_off_net_entry_carries_its_message_id():
    [row] = _rows(off_net=[_off_net_entry("8F3K2LQ7XN1P")])
    assert row["from_msg_number"] == "8F3K2LQ7XN1P"
    assert row["to_msg_number"] == ""


def test_rows_with_no_message_number_leave_msg_blank():
    rows = _rows(check_ins=[_check_in()], traffic=[_traffic_entry(None)], off_net=[_off_net_entry(None)])
    assert [r["from_msg_number"] for r in rows] == ["", "", ""]
    # The keys every existing reader uses are still there
    assert set(rows[0]) >= {"time", "from_station", "to_station", "message"}


def test_csv_has_the_forms_blocks_and_columns():
    text = ics309_csv(
        incident_name="Tuesday Net", period_from="2026-11-10 19:00:00", period_to="2026-11-10 20:00:00",
        radio_net_name="Tuesday Net (146.520 FM)", radio_operator="Cory / KU1U",
        entries=[{"time": "19:05", "from_station": "W1ORIG", "from_msg_number": "21",
                  "to_station": "K1NEXT", "to_msg_number": "", "message": "Radiogram"}],
        prepared_by="Cory / KU1U", prepared_at="2026-11-10 20:00:00",
    )
    rows = list(csv.reader(io.StringIO(text)))
    assert rows[0] == ["ICS 309 Communications Log"]
    labels = [r[0] for r in rows if r]
    for label in (
        "1. Incident Name and Activation Number:", "2. Operational Period (Date/Time):",
        "3. Radio Net Name (for NCS) or Position/Tactical Call:", "4. Radio Operator (Name, Call Sign):",
        "5. Communications Log", "6. Prepared By (Name, Call Sign):", "7. Date & Time Prepared:",
    ):
        assert label in labels
    assert ICS309_CSV_COLUMNS == ["Time (24:00)", "From Call Sign/ID", "From Msg #", "To Call Sign/ID", "To Msg #", "Message"]
    header = rows.index(ICS309_CSV_COLUMNS)
    assert rows[header + 1] == ["19:05", "W1ORIG", "21", "K1NEXT", "", "Radiogram"]


def test_prepared_by_is_net_control_or_the_app_when_none_is_recorded():
    assert ics309_prepared_by("Cory / KU1U", "ECTLogger") == "Cory / KU1U"
    assert ics309_prepared_by(NCS_NOT_RECORDED, "ECTLogger") == "ECTLogger - Automated Log"
    assert ics309_prepared_by("", "ECTLogger") == "ECTLogger - Automated Log"


def test_email_uses_the_forms_labels_and_columns():
    rendered = build_ics309_log_email(
        net_name="Tuesday Net", net_date="Tue, Nov 10", net_description="", ncs_name="Cory",
        ncs_callsign="KU1U", check_ins=[], started_at="2026-11-10 19:00:00", closed_at="2026-11-10 20:00:00",
        frequencies=["146.520 FM"],
        log_entries=[{"time": "19:05", "from_station": "W1ORIG", "from_msg_number": "21",
                      "to_station": "K1NEXT", "to_msg_number": "", "message": "Radiogram"}],
    )
    html = rendered.html
    for text in (
        "ICS 309 Communications Log", "1. Incident Name and Activation Number",
        "2. Operational Period (Date/Time)", "3. Radio Net Name (for NCS) or Position/Tactical Call",
        "4. Radio Operator (Name, Call Sign)", "5. Communications Log", "Time (24:00)",
        "Call Sign/ID", "Msg #", "6. Prepared By (Name, Call Sign)", "7. Date & Time Prepared",
        "8. Page 1 of 1", "ICS 309 (rev. Dec 2017)", "Tuesday Net (146.520 FM)",
    ):
        assert text in html, text
    # Block 6 names net control; the form has no Signature box
    assert html.count("Cory / KU1U") == 2
    assert "Signature" not in html
    assert "<td class=\"msgnum-col\">21</td>" in html
    # Layout stays tables: no flexbox or grid (classic Outlook)
    assert "display: flex" not in html and "display:flex" not in html and "display: grid" not in html
    attachment = rendered.attachments[0]
    assert "From Msg #" in str(attachment)
