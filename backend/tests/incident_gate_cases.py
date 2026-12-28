"""Incidents, status boards and section net check-ins (routers/teams_incidents.py,
teams_section_nets.py) for the Teams gate."""
from datetime import datetime, timedelta, timezone

from app.models import (
    CheckIn, Incident, IncidentAfterAction, IncidentAfterActionFile, IncidentStatusReport, IncidentTeam, Net, NetStatus,
    NetTemplate, TeamMembership, TeamSectionCounty, TeamTagBoard, User,
)
from app.teams import library as L

ROOT = "/api/teams/{team_id}/incidents"
ONE = ROOT + "/{incident_id}"
REPORT = ONE + "/after-action"
ENTRY = REPORT + "/received/{report_id}"
FILES = REPORT + "/{report_id}/files"
FILE = FILES + "/{file_id}"
QUESTIONS = "/api/teams/{team_id}/status-questions"
TOTALS = "/api/teams/{section_id}/net-check-ins"
COUNTY = "/api/teams/{team_id}/section-net-check-ins"
# Team B's incident and a board that could be attached; what a county told section S; who checked in for it.
# The net's name is public, like any net's. That it belongs to an incident is not.
NET = "Gate incident net"
NAME, BOARD, ANSWER, STATION = "incident-name-b-secret", "incident-board-b-secret", "status-answer-s-secret", "N1GATESECRET"
DRAFT, SENT, ENTERED = "draft-secret", "sent-secret", "entered-secret"
SECRETS = (NAME, BOARD, ANSWER, STATION, DRAFT, SENT, ENTERED)
FIELDS = {"name": "Wind storm", "kind": "real", "agency": None, "agency_reference": None}


def cases(case, const):
    team = lambda w: {"team_id": w.B}  # noqa: E731
    own = lambda w: {**team(w), "incident_id": w.ids["incident"]}  # noqa: E731
    section = lambda w: {"team_id": w.S}  # noqa: E731
    of_section = lambda w: {**section(w), "incident_id": w.ids["section_incident"]}  # noqa: E731
    totals = lambda w: {"section_id": w.S}  # noqa: E731

    def county(w):
        return {**team(w), "incident_id": w.ids["section_incident"]}

    def entry(w):
        return {**of_section(w), "report_id": w.ids["entry"]}

    def attachment(w):
        return {**county(w), "report_id": w.ids["draft"], "file_id": w.ids["draft_file"]}

    async def link(db, w):
        return {"kind": "activity", "id": w.ids["incident_board"], "attached": True}

    async def nets(db, w):
        return {"template_id": w.ids["incident_schedule"], "starts": [(datetime.now(timezone.utc) + timedelta(hours=2)).isoformat()]}

    async def status(db, w):
        return {"period_id": None, "county_id": w.ids["incident_county"], "answers": [{"question": "EOC", "answer": "Open"}],
                "reported_by": None}

    period = {"id": None, "starts_at": "2026-12-19T11:00:00Z", "ends_at": "2026-12-19T23:00:00Z"}
    return {
        ("GET", "/api/teams/nets-due"): case("b_member", lambda w: {}, public=True, staff=False),
        ("GET", ROOT): case("b_member", team, teammates=True),
        ("POST", ROOT): case("b_admin", team, const(FIELDS), whole_team=True),
        ("GET", ONE): case("s_admin", of_section),
        ("PUT", ONE): case("b_admin", own, const({**FIELDS, "version": 1, "closed": True}), whole_team=True),
        ("PUT", ONE + "/periods"): case("b_admin", own, const({"version": 1, "periods": [period]}), whole_team=True),
        ("GET", ONE + "/options"): case("b_admin", own, whole_team=True),
        ("POST", ONE + "/links"): case("b_admin", own, link, whole_team=True),
        ("POST", ONE + "/nets"): case("b_admin", own, nets, whole_team=True),
        ("PUT", ONE + "/reminders"): case("b_admin", own, const({"version": 1, "minutes": 15, "groups": ["reserve"], "unit_ids": []}),
                                          whole_team=True),
        ("PUT", ONE + "/my-reminder"): case("b_member", own, const({"minutes": 10}), teammates=True),
        ("POST", ONE + "/status"): case("s_admin", of_section, status),
        ("GET", REPORT): case("s_admin", of_section, prepare=check_report_readers),
        ("PUT", REPORT): case("b_admin", own, const({"group_name": "Team B", "version": 0}), whole_team=True),
        ("POST", REPORT + "/send"): case("b_admin", county, const({"version": 1}), whole_team=True),
        ("POST", REPORT + "/received"): case("s_admin", of_section, const({"group_name": "Town"})),
        ("PUT", ENTRY): case("s_admin", entry, const({"group_name": "Town", "version": 1})),
        ("DELETE", ENTRY): case("s_admin", entry, query="?version=1"),
        ("GET", FILE): case("b_member", attachment, teammates=True),
        ("POST", FILES): case("b_admin", attachment, const({
            "files": {"file": ("notes.pdf", b"%PDF-1.4 notes", "application/pdf")}}), multipart=True, whole_team=True),
        ("DELETE", FILE): case("b_admin", attachment, whole_team=True),
        ("GET", QUESTIONS): case("s_admin", section),
        ("PUT", QUESTIONS): case("s_admin", section, const({"version": 0, "questions": [{"question": "EOC", "choices": []}]})),
        ("GET", TOTALS): case("s_admin", totals),
        ("GET", TOTALS + ".csv"): case("s_admin", totals),
        ("GET", TOTALS + ".txt"): case("s_admin", totals),
        ("GET", COUNTY): case("b_member", team, teammates=True),
    }


async def seed(db, w, now):
    """An open incident in team B with a net 10 minutes away, and one in section S with a county's report."""
    owner = w.uid["b_admin"]
    incident = Incident(team_id=w.B, name=NAME, kind="real", opened_at=now, version=1)
    section = Incident(team_id=w.S, name="Section storm", kind="real", opened_at=now, version=1)
    county = TeamSectionCounty(section_team_id=w.S, name="Gate County", fields="{}")
    board = TeamTagBoard(team_id=w.B, name=BOARD, opened_at=now, kind="activity")
    schedule = NetTemplate(name="Gate schedule", owner_id=owner, team_id=w.B, schedule_type="ad_hoc")
    held = Net(name="Section net", owner_id=w.uid["s_admin"], team_id=w.S, status=NetStatus.CLOSED,
               started_at=now - timedelta(hours=1), closed_at=now)
    db.add_all([incident, section, county, board, schedule, held])
    await db.flush()
    db.add_all([
        Net(name=NET, owner_id=owner, team_id=w.B, incident_id=incident.id, status=NetStatus.SCHEDULED,
            scheduled_start_time=now + timedelta(minutes=10)),
        IncidentTeam(incident_id=incident.id, team_id=w.B, joined_at=now, remind_minutes=30, remind_groups=["active"],
                     remind_unit_ids=[], version=1),
        IncidentStatusReport(incident_id=section.id, county_id=county.id, county_name=county.name,
                             answers='[{"question": "Power", "answer": "%s"}]' % ANSWER, reported_at=now, entered_at=now),
        CheckIn(net_id=held.id, callsign=STATION, name="Pine", location="", represents="Gate County", represents_county_id=county.id,
                represents_as="agency"),
    ])
    await db.flush()
    db.add(IncidentTeam(incident_id=section.id, team_id=w.B, joined_at=now, remind_groups=[], remind_unit_ids=[]))
    draft = await report(db, w.B, section.id, DRAFT, now)
    entry = await report(db, w.S, section.id, ENTERED, now, on_behalf=True, county_id=county.id)
    w.ids.update(draft=draft.id, entry=entry.id, draft_file=draft.file.id, entry_file=entry.file.id)
    w.ids.update(incident=incident.id, section_incident=section.id, incident_county=county.id, incident_board=board.id,
                 incident_schedule=schedule.id)
    await db.commit()


async def report(db, team_id, incident_id, secret, now, **values):
    """A report with one file. Its row is on .file."""
    pending = L.PendingFile(team_id, "pdf", b"%PDF-1.4 " + secret.encode(), L.AFTER_ACTION_DIR)
    pending.keep()
    row = IncidentAfterAction(team_id=team_id, incident_id=incident_id, group_name=secret, went_well=secret,
                              created_at=now, updated_at=now, **values)
    db.add(row)
    await db.flush()
    row.file = IncidentAfterActionFile(
        after_action_id=row.id, stored_name=pending.stored_name, file_name=secret + ".pdf", size=pending.size,
        sha256=pending.sha256, content_type="application/pdf", added_at=now)
    db.add(row.file)
    await db.flush()
    return row


async def check_report_readers(client, db, w):
    """The section lead, a section member and another county can all open this incident."""
    from tests.conftest import auth_headers

    now = datetime.now(timezone.utc)
    incident_id = w.ids["section_incident"]
    sent = await report(db, w.A, incident_id, SENT, now, sent_at=now)
    files = {sent.id: sent.file.id, w.ids["draft"]: w.ids["draft_file"], w.ids["entry"]: w.ids["entry_file"]}
    db.add_all([IncidentTeam(incident_id=incident_id, team_id=w.A, joined_at=now),
                TeamMembership(team_id=w.S, user_id=w.uid["stranger"], stage="active", created_at=now)])
    await db.commit()
    for team_id, actor, visible, hidden in (
        (w.S, "s_admin", [sent.id, w.ids["entry"]], {w.ids["draft"]: DRAFT}),
        (w.S, "stranger", [], {sent.id: SENT, w.ids["entry"]: ENTERED, w.ids["draft"]: DRAFT}),
        (w.B, "b_admin", [], {sent.id: SENT, w.ids["entry"]: ENTERED}),
    ):
        headers = auth_headers(await db.get(User, w.uid[actor]))
        path = REPORT.format(team_id=team_id, incident_id=incident_id)
        page = await client.get(path, headers=headers)
        assert page.status_code == 200
        assert {row["id"] for row in page.json()["received"]} == set(visible)
        for report_id, secret in hidden.items():
            assert secret not in page.text
            denied = await client.get(f"{path}/{report_id}/files/{files[report_id]}", headers=headers)
            assert denied.status_code == 404 and secret not in denied.text
