"""
Tests for the Phase 2b formatter layer: app/traffic/radiogram.py,
app/traffic/ics213.py, and the app/traffic/formatters.py registry.

Forms are created through the real POST /api/traffic/forms endpoint (as in
test_traffic_forms.py) so the promoted columns (message_number, precedence,
handling, station_of_origin, check_count, normalized_text) come from the
real app/traffic/promote.py path, not a hand-rolled stand-in -- the
formatter is supposed to read those columns rather than re-derive them.
"""
import re

import pytest
from sqlalchemy import select

from tests.conftest import auth_headers
from app.models import Form
from app.traffic.definitions import upsert_form_definitions
from app.traffic.formatters import FORMATTERS, format_form, get_formatter, parse_any
from app.traffic.ics213 import format_ics213, parse_ics213
from app.traffic.radiogram import format_nts_radiogram, parse_nts_radiogram

RADIOGRAM_VALUES = {
    "number": "123",
    "precedence": "R - Routine",
    "handling": "HXG",
    "station_of_origin": "KC1JMH",
    "place_of_origin": "Portland ME",
    "to_name": "Jim Kutsch",
    "to_callsign": "KY2D",
    "to_address": "123 Main St",
    "to_city_state": "Newington CT",
    "to_zip": "06111",
    "to_phone": "8605551234",
    "to_email": "jim@example.com",
    "text": "Please advise your status and 73",
    "signature": "Brad",
    "filed_time": "1432",
}

ICS213_VALUES = {
    "incident_name": "Coastal Storm Watch",
    "to_name": "Jane Smith",
    "to_position": "Operations Chief",
    "from_name": "Brad Brown",
    "from_position": "Net Control",
    "subject": "Shelter status update",
    "message": "Shelter at 123 Main St is open.\nCapacity is 40 of 80.",
    "priority": "Urgent",
    "reply_requested": "Yes",
}


async def _create_form(client, owner, form_type, values):
    resp = await client.post(
        "/api/traffic/forms",
        json={"form_type": form_type, "field_values": values},
        headers=auth_headers(owner),
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


async def _fetch_form(db, form_id) -> Form:
    result = await db.execute(select(Form).where(Form.id == form_id))
    return result.scalar_one()


@pytest.mark.asyncio
async def test_format_nts_radiogram_matches_expected_plaintext(client, db, owner):
    await upsert_form_definitions(db)
    form_id = await _create_form(client, owner, "RADIOGRAM", RADIOGRAM_VALUES)
    form = await _fetch_form(db, form_id)

    output = format_nts_radiogram(form)
    lines = output.split("\n")

    # No NR, the time with its zone, and no leading zero on the day
    filed_date = "{} {}".format(form.filed_at.strftime("%b").upper(), form.filed_at.day)
    expected_preamble = "123 R HXG KC1JMH 6 PORTLAND ME 1432Z {}".format(filed_date)

    expected_lines = [
        expected_preamble,
        "JIM KUTSCH KY2D",
        "123 MAIN ST",
        "NEWINGTON CT 06111",
        "860 555 1234",
        "JIM ATSIGN EXAMPLE DOT COM",
        "BT",
        "PLEASE ADVISE YOUR STATUS AND",
        "73",
        "BT",
        "BRAD",
    ]
    assert lines == expected_lines

    # Exactly two BT breaks, never more or fewer.
    assert sum(1 for l in lines if l == "BT") == 2
    # Body is grouped 5 words per line (last group may be shorter).
    assert lines[7].split() == ["PLEASE", "ADVISE", "YOUR", "STATUS", "AND"]
    assert lines[8].split() == ["73"]


@pytest.mark.asyncio
async def test_radiogram_round_trip_recovers_field_values(client, db, owner):
    await upsert_form_definitions(db)
    form_id = await _create_form(client, owner, "RADIOGRAM", RADIOGRAM_VALUES)
    form = await _fetch_form(db, form_id)

    formatted = format_nts_radiogram(form)
    parsed = parse_nts_radiogram(formatted)

    assert parsed["form_type"] == "RADIOGRAM"
    fields = parsed["fields"]
    assert fields["number"]["value"] == "123"
    assert fields["precedence"]["value"] == "R"
    assert fields["handling"]["value"] == "HXG"
    assert fields["station_of_origin"]["value"] == "KC1JMH"
    assert fields["place_of_origin"]["value"] == "PORTLAND ME"
    assert fields["filed_time"]["value"] == "1432"
    assert fields["to_name"]["value"] == "JIM KUTSCH"
    assert fields["to_callsign"]["value"] == "KY2D"
    assert fields["to_address"]["value"] == "123 MAIN ST"
    assert fields["to_city_state"]["value"] == "NEWINGTON CT"
    assert fields["to_zip"]["value"] == "06111"
    assert fields["to_phone"]["value"] == "860 555 1234"
    assert fields["to_email"]["value"] == "jim@example.com"
    assert fields["signature"]["value"] == "BRAD"
    assert fields["text"]["value"] == "PLEASE ADVISE YOUR STATUS AND 73"

    # The stated check (from our own preamble) matches the recomputed one.
    assert parsed["check_stated"] == 6
    assert parsed["check_count"] == 6
    assert parsed["check_count"] == form.check_count
    assert not any("mismatch" in w or "does not match" in w for w in parsed["warnings"])

    # High confidence throughout a clean, well-formed round trip.
    for name in ("number", "precedence", "station_of_origin", "to_name", "to_zip", "signature", "text"):
        assert fields[name]["confidence"] == "high", (name, fields[name])
        assert fields[name]["source"] == "bt_block"


@pytest.mark.asyncio
async def test_parse_tolerates_missing_bt_breaks(client, db, owner):
    """D5: BT breaks are preferred, not required. Removing both BT lines
    must still yield a usable partial parse via positional heuristics, not
    an error."""
    await upsert_form_definitions(db)
    form_id = await _create_form(client, owner, "RADIOGRAM", RADIOGRAM_VALUES)
    form = await _fetch_form(db, form_id)

    formatted = format_nts_radiogram(form)
    without_bt = "\n".join(l for l in formatted.split("\n") if l != "BT")

    parsed = parse_nts_radiogram(without_bt)

    assert parsed["form_type"] == "RADIOGRAM"
    assert any("BT breaks missing" in w for w in parsed["warnings"])
    fields = parsed["fields"]
    # The heuristic path still recovers the address block, body, and signature.
    assert fields["to_zip"]["value"] == "06111"
    assert fields["to_phone"]["value"] == "860 555 1234"
    assert fields["signature"]["value"] == "BRAD"
    assert fields["text"]["value"] == "PLEASE ADVISE YOUR STATUS AND 73"
    assert fields["to_name"]["source"] == "heuristic"
    assert parsed["check_count"] == 6


@pytest.mark.asyncio
async def test_parse_reflowed_body_lines_parse_identically(client, db, owner):
    """D5: reflowed lines are harmless -- the body is rejoined on whitespace
    regardless of how it was line-wrapped on the wire."""
    await upsert_form_definitions(db)
    form_id = await _create_form(client, owner, "RADIOGRAM", RADIOGRAM_VALUES)
    form = await _fetch_form(db, form_id)

    formatted = format_nts_radiogram(form)
    lines = formatted.split("\n")
    bt_indices = [i for i, l in enumerate(lines) if l == "BT"]
    first_bt, second_bt = bt_indices

    # Replace the clean 5-word grouping with an odd, hand-relayed rewrap.
    reflowed = ["PLEASE ADVISE", "YOUR", "STATUS AND 73"]
    rewrapped_lines = lines[: first_bt + 1] + reflowed + lines[second_bt:]
    rewrapped_text = "\n".join(rewrapped_lines)

    parsed_original = parse_nts_radiogram(formatted)
    parsed_reflowed = parse_nts_radiogram(rewrapped_text)

    assert parsed_reflowed["fields"]["text"]["value"] == parsed_original["fields"]["text"]["value"]
    assert parsed_reflowed["check_count"] == parsed_original["check_count"]


@pytest.mark.asyncio
async def test_parse_reports_check_mismatch_without_erroring(client, db, owner):
    """D5: the check is never trusted from the wire. A deliberately wrong
    stated check must produce a mismatch warning with both values preserved,
    never an exception."""
    await upsert_form_definitions(db)
    form_id = await _create_form(client, owner, "RADIOGRAM", RADIOGRAM_VALUES)
    form = await _fetch_form(db, form_id)

    formatted = format_nts_radiogram(form)
    tampered = formatted.replace(" 6 PORTLAND", " 99 PORTLAND", 1)

    parsed = parse_nts_radiogram(tampered)

    assert parsed["check_stated"] == 99
    assert parsed["check_count"] == 6
    assert any("stated check 99" in w and "computed check 6" in w for w in parsed["warnings"])
    assert parsed["fields"]["text"]["confidence"] == "low"
    assert parsed["fields"]["check"]["value"] == 6


def test_parse_unparseable_input_never_raises():
    """D5: hard failure only on empty input or the size cap. Garbage text
    must degrade to form_type == 'unknown' with the input preserved, never
    a 500 (an exception, in this pure-function context)."""
    garbage = "asdlkfjaslkdfj\nqwername is not a radiogram\nnor ics213\n"

    result = parse_nts_radiogram(garbage)
    assert result["form_type"] == "unknown"
    assert result["raw_text"] == garbage

    result2 = parse_ics213(garbage)
    assert result2["form_type"] == "unknown"
    assert result2["raw_text"] == garbage

    # parse_any falls all the way through to rri_strip_raw's catch-all
    # (deliberately last in _DETECTION_ORDER), which preserves any non-empty
    # input as a general RRI strip rather than dead-ending at "unknown" --
    # see test_traffic_rri_strip.py for that parser's own tests.
    result3 = parse_any(garbage)
    assert result3["form_type"] == "RRI_STRIP_OTHER"


def test_parse_empty_and_oversized_input_raises():
    with pytest.raises(ValueError):
        parse_nts_radiogram("")
    with pytest.raises(ValueError):
        parse_nts_radiogram("   \n  ")
    with pytest.raises(ValueError):
        parse_nts_radiogram("NR 1 R " + ("X" * (33 * 1024)))

    with pytest.raises(ValueError):
        parse_ics213("")


@pytest.mark.asyncio
async def test_ics213_format_and_parse_round_trip(client, db, owner):
    await upsert_form_definitions(db)
    form_id = await _create_form(client, owner, "ICS213", ICS213_VALUES)
    form = await _fetch_form(db, form_id)

    formatted = format_ics213(form)
    assert "ICS-213 GENERAL MESSAGE FORM" in formatted
    assert "To: Jane Smith (Operations Chief)" in formatted
    assert "From: Brad Brown (Net Control)" in formatted
    assert "Reply Requested: Yes" in formatted
    assert re.search(r"Date/Time: \d{4}-\d{2}-\d{2} \d{4}Z", formatted)

    parsed = parse_ics213(formatted)
    assert parsed["form_type"] == "ICS213"
    fields = parsed["fields"]
    assert fields["incident_name"]["value"] == "Coastal Storm Watch"
    assert fields["to_name"]["value"] == "Jane Smith"
    assert fields["to_position"]["value"] == "Operations Chief"
    assert fields["from_name"]["value"] == "Brad Brown"
    assert fields["from_position"]["value"] == "Net Control"
    assert fields["subject"]["value"] == "Shelter status update"
    assert fields["priority"]["value"] == "Urgent"
    assert fields["reply_requested"]["value"] == "Yes"
    assert fields["message"]["value"] == "Shelter at 123 Main St is open.\nCapacity is 40 of 80."
    assert not parsed["warnings"]


@pytest.mark.asyncio
async def test_formatters_registry_dispatches_by_output_format(client, db, owner):
    await upsert_form_definitions(db)

    assert get_formatter("nts_radiogram") == (format_nts_radiogram, parse_nts_radiogram)
    assert get_formatter("ics213") == (format_ics213, parse_ics213)
    assert set(FORMATTERS.keys()) == {"nts_radiogram", "ics213", "rri_strip", "rri_strip_raw"}

    with pytest.raises(KeyError):
        get_formatter("does_not_exist")

    radiogram_id = await _create_form(client, owner, "RADIOGRAM", RADIOGRAM_VALUES)
    result = await db.execute(
        select(Form).where(Form.id == radiogram_id)
    )
    form = result.scalar_one()
    from sqlalchemy.orm import selectinload
    from app.models import FormDefinition
    result = await db.execute(
        select(Form).options(selectinload(Form.definition)).where(Form.id == radiogram_id)
    )
    form = result.scalar_one()

    assert format_form(form) == format_nts_radiogram(form)

    dispatched = parse_any(format_nts_radiogram(form))
    assert dispatched["form_type"] == "RADIOGRAM"

    ics213_id = await _create_form(client, owner, "ICS213", ICS213_VALUES)
    result = await db.execute(
        select(Form).options(selectinload(Form.definition)).where(Form.id == ics213_id)
    )
    ics213_form = result.scalar_one()
    dispatched_ics = parse_any(format_ics213(ics213_form))
    assert dispatched_ics["form_type"] == "ICS213"


# ========== RRI's guidelines of 27 Feb 2026 ==========

# The sample radiogram those guidelines print, both ways round: as Winlink's
# template sends it (signature before the text) and resequenced for a net.
RRI_SAMPLE_HEAD = """46 R HXI KB1TCE 15 OWLS HEAD ME 1214Z SEP 5
[TO]
JAMES WADES WB8SIW RRI EMERGENCY MGMT DIR
810 SKYLINE DR
MARION IL 62959
833 377 0722 X 700 JAMES DOT WADES ATSIGN RADIO DASH RELAY DOT ORG
"""
RRI_SAMPLE_TEXT = """BT
THE NEW RRI 213 HAS
NOW BEEN PUSHED TO ALL
WINLINK EXPRESS USERS X 73
"""
RRI_SAMPLE_SIGNATURE = """[FM]
STEVE HANSEN KB1TCE RRI LIAISON
NEW TEMPLATE PUSH 0916"""


@pytest.mark.parametrize("message", [
    RRI_SAMPLE_HEAD + RRI_SAMPLE_SIGNATURE + "\n" + RRI_SAMPLE_TEXT + "[AR",
    RRI_SAMPLE_HEAD + RRI_SAMPLE_TEXT + "BT\n" + RRI_SAMPLE_SIGNATURE + " [AR]",
], ids=["winlink order", "net order"])
def test_imports_rris_sample(message):
    parsed = parse_any(message)
    assert parsed["form_type"] == "RADIOGRAM"
    assert {name: field["value"] for name, field in parsed["fields"].items()} == {
        "number": "46", "precedence": "R", "handling": "HXI", "station_of_origin": "KB1TCE",
        "place_of_origin": "OWLS HEAD ME", "filed_time": "1214",
        "to_name": "JAMES WADES WB8SIW RRI EMERGENCY MGMT DIR", "to_callsign": None,
        "to_address": "810 SKYLINE DR", "to_city_state": "MARION IL", "to_zip": "62959",
        "to_phone": "833 377 0722 X 700", "to_email": "james.wades@radio-relay.org",
        "signature": "STEVE HANSEN KB1TCE RRI LIAISON",
        "text": "THE NEW RRI 213 HAS NOW BEEN PUSHED TO ALL WINLINK EXPRESS USERS X 73", "check": 15,
    }
    assert parsed["check_stated"] == 15
    assert parsed["warnings"] == []
    # The subject line has no field of its own, so it is shown, not lost
    assert parsed["unparsed_lines"] == ["NEW TEMPLATE PUSH 0916"]


@pytest.mark.asyncio
async def test_emergency_arl_and_zip_plus_four_round_trip(client, db, owner):
    await upsert_form_definitions(db)
    values = {
        **RADIOGRAM_VALUES, "precedence": "E - Emergency", "handling": "HXI", "place_of_origin": "Portland, ME",
        "to_zip": "06111-2345", "text": "ARL 46. Love, Mom", "signature": "Brad, KC1JMH",
    }
    form = await _fetch_form(db, await _create_form(client, owner, "RADIOGRAM", values))
    assert (form.precedence, form.check_count) == ("E", 7)

    text = format_nts_radiogram(form)
    assert text.startswith("123 EMERGENCY HXI KC1JMH ARL 7 PORTLAND ME 1432Z ")
    assert "NEWINGTON CT 06111 DASH 2345" in text
    assert "ARL FORTY SIX X LOVE\nCOMMA MOM" in text
    assert text.endswith("BRAD KC1JMH")

    parsed = parse_nts_radiogram(text)
    assert parsed["warnings"] == []
    fields = {name: field["value"] for name, field in parsed["fields"].items()}
    assert (fields["precedence"], fields["to_zip"], fields["to_city_state"]) == ("E", "06111-2345", "NEWINGTON CT")
    assert parsed["check_stated"] == parsed["check_count"] == 7


@pytest.mark.parametrize("preamble, expected", [
    # The time filed is optional
    ("7 W W1AW 1 BATH ME JUL 1", {"place_of_origin": "BATH ME", "filed_time": None, "check": 1}),
    # An exercise message, two HX codes, and a check corrected on the way
    ("7 TEST P HXC HXE W1AW 2/1 BATH ME 0215Z JUL 1", {"precedence": "P", "handling": "HXC HXE", "check": 1}),
    # A local time is kept with its zone, never read as UTC
    ("7 C W1AW 1 BATH ME 2215EDT JUL 12", {"precedence": "C", "filed_time": "2215EDT"}),
])
def test_preamble_shapes(preamble, expected):
    parsed = parse_nts_radiogram(f"{preamble}\nJIM\n1 MAIN ST\nBATH ME 04530\nBT\nHELLO\nBT\nBRAD")
    assert parsed["check_stated"] == 1
    assert {name: parsed["fields"][name]["value"] for name in expected} == expected


def test_an_extra_address_line_does_not_become_the_city():
    parsed = parse_nts_radiogram(
        "1 R W1AW 1 BATH ME JUL 1\nROBERT A JOHNSON\nPLEASANT VISTA NURSING HOME ROOM 26\n"
        "101 HOWARD ST\nNEW YORK NY 00787\n212 555 6700\nBT\nHELLO\nBT\nDIANA")
    assert parsed["fields"]["to_address"]["value"] == "PLEASANT VISTA NURSING HOME ROOM 26 101 HOWARD ST"
    assert parsed["fields"]["to_city_state"]["value"] == "NEW YORK NY"
    assert parsed["fields"]["to_phone"]["value"] == "212 555 6700"


@pytest.mark.parametrize("line", ["3 tornado warnings", "12 R", "46 R HXI", "WXOBS/W1ABC/NA//", "1 RAIN GAUGE W1AW 5"])
def test_other_text_is_not_a_radiogram(line):
    assert parse_nts_radiogram(line)["form_type"] == "unknown"
