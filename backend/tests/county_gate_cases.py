"""County sheets for the Teams gate (test_teams_gate.py): team B's sheet and a
county on section S's own list. Both hold a meeting link nobody else may read.
Section S's monthly report holds what the section typed in for that county."""
import json
from datetime import datetime, timezone

from app.models import Team, TeamCountySheet, TeamSectionCounty, TeamSectionCountyReport, TeamSectionReport, User
from app.teams import section_report

SHEET = "/api/teams/{team_id}/county-sheet"
COUNTIES = "/api/teams/{section_id}/counties"
REPORT = "/api/teams/{section_id}/section-report"
MONTH = "2026-01"
QUERY = f"?month={MONTH}"
SECRETS = ("county-link-b-secret", "county-link-s-secret", "county-report-s-secret")


def _now():
    return datetime.now(timezone.utc)


async def _submit_body(db, w):
    section, admin = await db.get(Team, w.S), await db.get(User, w.uid["s_admin"])
    saved = await section_report.get_month(db, w.S, MONTH)
    live = await section_report.build(db, section, admin, "UTC", MONTH, _now(), saved)
    return {"fingerprint": section_report.fingerprint(live), "confirmed_missing": len(live["missing"])}


async def _entry_body(db, w):
    return {"county_id": w.ids["county_id"], "version": 1, "values": {"members": 3}}


async def _submitted(client, db, w):
    row = await section_report.get_month(db, w.S, MONTH)
    section, admin = await db.get(Team, w.S), await db.get(User, w.uid["s_admin"])
    row.snapshot = await section_report.build(db, section, admin, "UTC", MONTH, _now(), row)
    row.submitted_at = _now()
    await db.commit()



def cases(case, const):
    def section(*keys):
        return lambda w: {"section_id": w.S, **{key: w.ids[key] for key in keys}}

    return {
        ("GET", SHEET): case("b_admin", lambda w: {"team_id": w.B}, whole_team=True),
        ("PUT", SHEET): case("b_admin", lambda w: {"team_id": w.B}, const({"version": 1, "fields": {}, "confirm": True}), whole_team=True),
        ("GET", COUNTIES): case("s_admin", section()),
        ("GET", COUNTIES + "/workbook"): case("s_admin", section()),
        ("POST", COUNTIES): case("s_admin", section(), const({"name": "Added County"})),
        ("PUT", COUNTIES + "/{county_id}"): case("s_admin", section("county_id"), const({"name": "Renamed County", "version": 1})),
        ("DELETE", COUNTIES + "/{county_id}"): case("s_admin", section("county_id"), query="?version=1"),
        ("GET", REPORT): case("s_admin", section(), query=QUERY),
        ("GET", REPORT + ".csv"): case("s_admin", section(), query=QUERY),
        ("PATCH", REPORT): case("s_admin", section(), const({"version": 1, "positions": 4}), query=QUERY),
        ("PUT", REPORT + "/counties"): case("s_admin", section(), _entry_body, query=QUERY),
        ("DELETE", REPORT + "/counties/{county_id}"): case("s_admin", section("county_id"), query=QUERY + "&version=1"),
        ("POST", REPORT + "/submit"): case("s_admin", section(), _submit_body, query=QUERY),
        ("POST", REPORT + "/reopen"): case("s_admin", section(), query=QUERY, prepare=_submitted),
    }


async def seed(db, w, now):
    county = TeamSectionCounty(section_team_id=w.S, name="Gate County", version=1, confirmed_at=now,
                               fields=json.dumps({"meeting_link": "https://example.com/county-link-s-secret"}))
    db.add_all([county, TeamCountySheet(team_id=w.B, version=1, confirmed_at=now, fields=json.dumps(
        {"meeting_link": "https://example.com/county-link-b-secret"}))])
    await db.flush()
    w.ids["county_id"] = county.id
    db.add_all([
        TeamSectionReport(section_team_id=w.S, month=MONTH, version=1, comments="county-report-s-secret"),
        TeamSectionCountyReport(county_id=county.id, month=MONTH, version=1, values={"members": 2}, entered_at=now,
                                comments="county-report-s-secret")])
    await db.commit()
