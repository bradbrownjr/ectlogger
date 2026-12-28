"""Team announcements (routers/teams_announcements.py) for the Teams gate: one
sent to a member of team B, and one that member isn't on."""
from datetime import timedelta

from app.models import TeamAnnouncement, TeamAnnouncementRecipient

ALL = "/api/teams/{team_id}/announcements"
ONE = ALL + "/{announcement_id}"
SECRETS = ("announcement-subject-b-secret", "announcement-message-b-secret")


def cases(case, const):
    def team(w):
        return {"team_id": w.B}

    def one(w):
        return {"team_id": w.B, "announcement_id": w.ids["announcement"]}

    body = {"subject": "Net time", "message": "MECN is at 0900.", "audience": {"kind": "team"}}
    return {
        ("GET", ALL): case("b_admin", team),
        ("POST", ALL): case("b_admin", team, const(body), whole_team=True),
        ("DELETE", ONE): case("b_admin", one, whole_team=True),
        # A member's own, and nobody else's. test_teams_announcements.py refuses everyone else.
        ("POST", ONE + "/hide"): case("b_member", one, staff=False),
        ("GET", "/api/teams/announcements-now"): case("b_member", lambda w: {}, public=True, staff=False),
    }


async def seed(db, w, now):
    for subject, message, reader in (("Net time", "0900", "member"), (*SECRETS, "unit_mgr")):
        row = TeamAnnouncement(
            team_id=w.B, subject=subject, message=message, exercise=False, audience_kind="people", audience_units=[],
            sent_at=now, sent_by_label="B Admin", show_until=now + timedelta(days=3))
        db.add(row)
        await db.flush()
        db.add(TeamAnnouncementRecipient(announcement_id=row.id, membership_id=w.ids[reader]))
        w.ids.setdefault("announcement", row.id)
    await db.commit()
