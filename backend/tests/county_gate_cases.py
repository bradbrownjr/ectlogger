"""County sheets for the Teams gate (test_teams_gate.py): team B's sheet and a
county on section S's own list. Both hold a meeting link nobody else may read."""
import json

from app.models import TeamCountySheet, TeamSectionCounty

SHEET = "/api/teams/{team_id}/county-sheet"
COUNTIES = "/api/teams/{section_id}/counties"
SECRETS = ("county-link-b-secret", "county-link-s-secret")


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
    }


async def seed(db, w, now):
    county = TeamSectionCounty(section_team_id=w.S, name="Gate County", version=1, confirmed_at=now,
                               fields=json.dumps({"meeting_link": "https://example.com/county-link-s-secret"}))
    db.add_all([county, TeamCountySheet(team_id=w.B, version=1, confirmed_at=now, fields=json.dumps(
        {"meeting_link": "https://example.com/county-link-b-secret"}))])
    await db.flush()
    w.ids["county_id"] = county.id
    await db.commit()
