"""Synthetic procedures and open actions for the Teams gate
(test_teams_gate.py): a page every member reads, with an earlier version and a
draft beside it, and an open action linked to an item only editors know of."""
from datetime import timedelta

from app.models import TeamLibraryItem, TeamLibraryVersion, TeamOpenAction

ITEM = "/api/teams/{team_id}/library/{item_id}"
ACTIONS = "/api/teams/{team_id}/open-actions"
ACTION = ACTIONS + "/{action_id}"
MEMBER = "/api/teams/{team_id}/members/{membership_id}"
SECRETS = ("procedure-draft-b-secret", "procedure-earlier-b-secret", "procedure-draft-title-b-secret")


def cases(case, const):
    def params(**names):
        return lambda w: {"team_id": w.B, **{key: w.ids[name] for key, name in names.items()}}

    item, action = params(item_id="procedure"), params(action_id="open_action")
    owner = params(membership_id="south_rec")

    async def read(db, w):
        return {"version_id": w.ids["procedure_in_force"]}

    async def everything(db, w):
        return {"to_membership_id": w.ids["member"], "library": [{"item_id": w.ids["procedure"], "role": "owner"}],
                "actions": [w.ids["open_action"]]}

    version = const({"version": 1})
    return {
        ("GET", ITEM + "/adopted/{version_id}"): case("b_admin", params(item_id="procedure",
                                                                        version_id="procedure_earlier")),
        ("POST", ITEM + "/adopt"): case("b_admin", item, version, whole_team=True),
        ("DELETE", ITEM + "/draft"): case("b_admin", item, version, whole_team=True),
        # A member confirms for themselves; test_teams_library_versions.py refuses everyone else.
        ("POST", ITEM + "/confirm"): case("b_member", item, read, staff=False),
        ("GET", ITEM + "/confirmations"): case("b_admin", item),
        ("POST", ITEM + "/confirmations/{membership_id}"): case(
            "b_admin", params(item_id="procedure", membership_id="south_rec"), read),
        ("GET", ACTIONS): case("b_member", params()),
        ("GET", ACTIONS + "/options"): case("b_admin", params()),
        ("POST", ACTIONS): case("b_admin", params(), const({"what": "Replace the battery"}), whole_team=True),
        ("PATCH", ACTION): case("b_admin", action, const({"version": 1, "what": "Test the repeater"}), whole_team=True),
        ("POST", ACTION + "/close"): case("b_admin", action, const({"version": 1, "how": "Tested on the air"}),
                                          whole_team=True),
        ("GET", MEMBER + "/holdings"): case("b_admin", owner, whole_team=True),
        ("POST", MEMBER + "/hand-over"): case("b_admin", owner, everything, whole_team=True),
    }


async def seed(db, w, now):
    owner = w.ids["south_rec"]
    page = TeamLibraryItem(team_id=w.B, kind="page", title="Storm procedure", category="procedure", body="In force",
                           status="adopted", visibility="members", owner_membership_id=owner, created_at=now,
                           confirm_requested=True, confirm_from_number=2, version=1)
    hidden = TeamLibraryItem(team_id=w.B, kind="page", title="procedure-draft-title-b-secret", category="procedure",
                             body="procedure-draft-b-secret", status="draft", visibility="members", created_at=now,
                             version=1)
    db.add_all([page, hidden])
    await db.flush()
    rows = [TeamLibraryVersion(item_id=page.id, number=number, state=state, body=body, updated_at=now)
            for number, state, body in ((1, "replaced", "procedure-earlier-b-secret"), (2, "adopted", "In force"),
                                        (3, "draft", "procedure-draft-b-secret"))]
    action = TeamOpenAction(team_id=w.B, what="Write the shelter procedure", holder_membership_id=owner,
                            due_on=(now - timedelta(days=3)).date(), library_item_id=hidden.id, created_at=now, version=1)
    db.add_all([*rows, action])
    await db.flush()
    w.ids.update(procedure=page.id, procedure_earlier=rows[0].id, procedure_in_force=rows[1].id, open_action=action.id)
    await db.commit()
