"""Synthetic radio plans for the Teams gate (test_teams_gate.py): one with an
adopted version, a replaced one and a draft, and one that is archived. The
draft and the replaced version hold private values; the adopted one is for
every teammate."""
from app.models import Frequency, TeamRadioPlan, TeamRadioPlanEntry, TeamRadioPlanVersion

PLANS = "/api/teams/{team_id}/radio-plans"
PLAN = PLANS + "/{plan_id}"
CONTACTS = "/api/teams/{team_id}/contacts"
SECRETS = ("radio-plan-draft-b-secret", "radio-plan-earlier-b-secret", "radio-plan-archived-b-secret")
LINE = {"role": "primary", "kind": "telephone", "detail": "207-555-0101"}


def cases(case, const):
    def params(*keys):
        return lambda w: {"team_id": w.B, **{key: w.ids[f"radio_{key}"] for key in keys}}

    def archived(w):
        return {"team_id": w.B, "plan_id": w.ids["radio_archived_plan"]}

    version = const({"version": 1})
    # A unit-scoped roster manager reads drafts as staff and changes nothing.
    return {
        ("GET", CONTACTS): case("b_admin", params()),
        ("GET", CONTACTS + "/members"): case("b_admin", params()),
        ("PUT", CONTACTS): case("b_admin", params(), const({"version": 0, "nodes": [{"callsign": "W1PINE-10", "kind": "winlink"}]}), whole_team=True),
        ("GET", PLANS): case("b_admin", params(), query="?include_archived=true"),
        ("POST", PLANS): case("b_admin", params(), const({"name": "Drill", "entries": [LINE]}), whole_team=True),
        # Answers an empty list to anyone outside the team (test_teams_radio_plans.py).
        ("GET", PLANS + "/channels"): case("b_admin", params(), public=True),
        ("GET", PLAN): case("b_admin", params("plan_id")),
        ("GET", PLAN + "/versions/{version_id}"): case("b_admin", params("plan_id", "version_id")),
        ("PUT", PLAN + "/draft"): case("b_admin", params("plan_id"),
                                       const({"name": "Storm", "entries": [LINE], "version": 1}), whole_team=True),
        ("DELETE", PLAN + "/draft"): case("b_admin", params("plan_id"), version, whole_team=True),
        ("POST", PLAN + "/adopt"): case("b_admin", params("plan_id"), version, whole_team=True),
        ("POST", PLAN + "/archive"): case("b_admin", params("plan_id"), version, whole_team=True),
        ("POST", PLAN + "/restore"): case("b_admin", archived, version, whole_team=True),
    }


async def seed(db, w, now):
    frequency = Frequency(frequency="146.700", mode="FM", description="Gate repeater")
    db.add(frequency)
    await db.flush()
    channel = {"frequency": "146.700", "mode": "FM", "description": "Gate repeater"}

    async def version(plan, number, state, purpose=None):
        row = TeamRadioPlanVersion(plan_id=plan.id, number=number, state=state, name="Storm", purpose=purpose,
                                   windows=[], updated_at=now, version=1)
        db.add(row)
        await db.flush()
        db.add(TeamRadioPlanEntry(version_id=row.id, position=0, role="primary", kind="radio",
                                  frequency_id=frequency.id, channel=channel, depends_on=[]))
        return row

    plan = TeamRadioPlan(team_id=w.B, created_at=now)
    old = TeamRadioPlan(team_id=w.B, created_at=now, archived_at=now)
    db.add_all([plan, old])
    await db.flush()
    earlier = await version(plan, 1, "replaced", "radio-plan-earlier-b-secret")
    await version(plan, 2, "adopted")
    await version(plan, 3, "draft", "radio-plan-draft-b-secret")
    await version(old, 1, "adopted", "radio-plan-archived-b-secret")
    await db.commit()
    w.ids.update(radio_plan_id=plan.id, radio_archived_plan=old.id, radio_version_id=earlier.id)
