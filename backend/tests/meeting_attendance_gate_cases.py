"""Seed and controls for the attendance routes in the Teams gate."""
from datetime import datetime, timezone

from app.models import TeamSectionCounty, TeamSectionMeetingCounty, TeamTagBoard

PATH = "/api/teams/{section_id}/meeting-attendance"
ENTRY = PATH + "/{board_id}/counties"
DATE = datetime(2026, 1, 8, tzinfo=timezone.utc)
QUERY = "?month=2026-01"
SECRET = "meeting-attendance-s-secret"


def cases(case):
    section = lambda w: {"section_id": w.S}  # noqa: E731
    board = lambda w: {**section(w), "board_id": w.ids["attendance_board"]}  # noqa: E731
    entry = lambda w: {**board(w), "county_id": w.ids["attendance_county"]}  # noqa: E731

    async def body(db, w):
        return {"county_id": w.ids["attendance_county"], "version": 1, "represented_by": "Pine Example"}

    return {
        ("GET", PATH): case("s_admin", section, query=QUERY),
        ("GET", PATH + ".csv"): case("s_admin", section, query=QUERY),
        ("PUT", ENTRY): case("s_admin", board, body, query=QUERY),
        ("DELETE", ENTRY + "/{county_id}"): case("s_admin", entry, query=QUERY + "&version=1"),
    }


async def seed(db, w):
    county = TeamSectionCounty(section_team_id=w.S, name="Gate County", fields="{}")
    board = TeamTagBoard(team_id=w.S, name="Gate Meeting", opened_at=DATE, closed_at=DATE, kind="meeting", is_meeting=True)
    db.add_all([county, board])
    await db.flush()
    db.add(TeamSectionMeetingCounty(board_id=board.id, county_id=county.id, represented_by=SECRET, entered_at=DATE))
    w.ids.update(attendance_board=board.id, attendance_county=county.id)
    await db.commit()
