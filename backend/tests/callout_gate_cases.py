"""A synthetic callout for the Teams gate (test_teams_gate.py): one member on
it, with a call and an answer staff recorded. The notes are private to staff;
the member reads what was asked."""
from app.models import (
    TeamCallout, TeamCalloutAnswer, TeamCalloutAttempt, TeamCalloutRecipient, TeamCalloutRevision,
)

CALLOUTS = "/api/teams/{team_id}/callouts"
CALLOUT = CALLOUTS + "/{callout_id}"
PERSON = CALLOUT + "/people/{membership_id}"
SECRETS = ("callout-attempt-note-b-secret", "callout-answer-note-b-secret")
CONTENT = {"title": "Storm standby", "stage": "standby", "instructions": "Say whether you are available"}


def cases(case, const):
    def callouts(w):
        return {"team_id": w.B}

    def callout(w):
        return {"team_id": w.B, "callout_id": w.ids["callout_id"]}

    def person(w):
        return {**callout(w), "membership_id": w.ids["member"]}

    async def everyone(db, w):
        return {**CONTENT, "stage": "activated", "version": 1, "audience": {"kind": "team"}}

    async def someone_else(db, w):
        return {"version": 1, "membership_ids": [w.ids["unit_mgr"]]}

    links = const({"version": 1, "activity_id": None, "net_id": None})
    return {
        ("GET", CALLOUTS): case("b_admin", callouts),
        ("GET", CALLOUTS + "/options"): case("b_admin", callouts),
        ("POST", CALLOUTS): case("b_admin", callouts, const({**CONTENT, "exercise": True, "audience": {"kind": "team"}}),
                                 whole_team=True),
        # Sends and saves nothing; it names who has and hasn't signed up for texts.
        ("POST", CALLOUTS + "/text-preview"): case("b_admin", callouts, const(
            {"title": "Storm standby", "stage": "standby", "audience": {"kind": "team"}}), whole_team=True),
        ("GET", CALLOUT): case("b_admin", callout),
        ("POST", CALLOUT + "/revisions"): case("b_admin", callout, everyone, whole_team=True),
        ("POST", CALLOUT + "/people"): case("b_admin", callout, someone_else),
        ("PUT", CALLOUT + "/links"): case("b_admin", callout, links),
        ("PUT", CALLOUT + "/request"): case("b_admin", callout, const({"requested_by": "EOC duty officer"})),
        ("POST", CALLOUT + "/printed"): case("b_admin", callout),
        ("POST", PERSON + "/attempts"): case("b_admin", person,
                                             const({"revision": 1, "channel": "phone", "reached": False})),
        ("POST", PERSON + "/answers"): case("b_admin", person,
                                            const({"revision": 1, "channel": "radio", "answer": "available"})),
        # The member answers for themselves; test_teams_callouts.py refuses everyone else.
        ("POST", CALLOUT + "/answer"): case("b_member", callout, const({"revision": 1, "answer": "available"}),
                                            staff=False),
    }


async def seed(db, w, now):
    row = TeamCallout(team_id=w.B, exercise=True, opened_at=now, version=1)
    db.add(row)
    await db.flush()
    revision = TeamCalloutRevision(callout_id=row.id, number=1, audience_kind="people", audience_units=[],
                                   created_at=now, **CONTENT)
    db.add(revision)
    await db.flush()
    member = w.ids["member"]
    db.add_all([
        TeamCalloutRecipient(revision_id=revision.id, membership_id=member),
        TeamCalloutAttempt(callout_id=row.id, membership_id=member, channel="phone", reached=True, at=now,
                           note=SECRETS[0], recorded_at=now),
        TeamCalloutAnswer(callout_id=row.id, membership_id=member, revision_number=1, answer="needs_call",
                          note=SECRETS[1], channel="phone", at=now, recorded_at=now)])
    w.ids["callout_id"] = row.id
    await db.commit()
