"""Team coverage for the Teams gate (test_teams_gate.py): a closed net with
two sites matched to team B's locations, one of them unstaffed, and a result
typed in. The unstaffed location's name and the result's note are staff only."""
from app.models import CheckIn, CoverageSite, Net, NetStatus, TeamCoverageResult, StationStatus

COVERAGE = "/api/teams/{team_id}/coverage"
RESULTS = COVERAGE + "/results"
SECRETS = ("coverage-note-b-secret",)


def cases(case, const):
    def params(*keys):
        return lambda w: {"team_id": w.B, **{key: w.ids[f"coverage_{key}"] for key in keys}}

    def result(**extra):
        async def body(db, w):
            return {"from_location_id": w.ids["location"], "to_text": "W1XYZ", "result": "two_way",
                    "tested_on": "2025-10-04", **extra}
        return body

    async def match(db, w):
        return {"matches": [{"site_id": w.ids["coverage_site"], "location_id": w.ids["location"]}]}

    return {
        ("GET", COVERAGE): case("b_admin", params()),
        ("GET", COVERAGE + "/nets"): case("b_admin", params(), whole_team=True),
        ("PUT", COVERAGE + "/nets/{net_id}"): case("b_admin", params("net_id"), match, whole_team=True),
        ("GET", RESULTS): case("b_admin", params(), whole_team=True),
        ("POST", RESULTS): case("b_admin", params(), result(), whole_team=True),
        ("PUT", RESULTS + "/{result_id}"): case("b_admin", params("result_id"), result(version=1), whole_team=True),
        ("DELETE", RESULTS + "/{result_id}"): case("b_admin", params("result_id"), query="?version=1", whole_team=True),
    }


async def seed(db, w, now):
    location, unstaffed = w.ids["location"], w.ids["unstaffed_location"]
    net = Net(name="Gate SET", owner_id=w.uid["stranger"], team_id=w.B, status=NetStatus.CLOSED, started_at=now, closed_at=now)
    db.add(net)
    await db.flush()
    sites = [CoverageSite(net_id=net.id, name="Site one", team_location_id=location, is_supported=True),
             CoverageSite(net_id=net.id, name="Site two", team_location_id=unstaffed, is_supported=False)]
    result = TeamCoverageResult(team_id=w.B, from_location_id=location, to_location_id=unstaffed, result="heard",
                                tested_on=now.date(), note="coverage-note-b-secret", created_at=now, version=1)
    db.add_all([*sites, result])
    await db.flush()
    rows = [CheckIn(net_id=net.id, callsign=f"W1{n}AB", name="", location="", coverage_site_id=site.id,
                    status=StationStatus.CHECKED_IN, checked_in_at=now) for n, site in zip("XY", sites)]
    db.add_all(rows)
    await db.flush()
    w.ids.update(coverage_net_id=net.id, coverage_site=sites[0].id, coverage_result_id=result.id)
    await db.commit()
