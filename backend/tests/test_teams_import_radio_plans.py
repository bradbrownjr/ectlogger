"""Radio plan CSV files through upload, preview, commit and reversal
(app/teams/imports/radio_plans.py).

The rule that matters most: an import only writes a draft. Each place a plan
is used is shown empty or unchanged after the commit, then changed by
adopting, so the check can fail.

Every request runs with production's session settings (autoflush off).
Synthetic data only: example.com addresses, 555-01xx numbers, callsigns with
a four-letter suffix.
"""
import csv
import io
import json
import re
from pathlib import Path

import pytest
import pytest_asyncio
from sqlalchemy import func, select

from app.models import (
    AuditEvent, Frequency, Net, NetStatus, TeamHistory, TeamImportBatch, TeamImportRow, TeamRadioPlan,
    TeamRadioPlanVersion, net_frequencies,
)
from app.teams.imports.radio_plans import TARGETS
from tests.conftest import auth_headers
from tests.test_teams_import import call, commit, items, rows_of, upload
from tests.test_teams_import_assets import csv_rows
from tests.test_teams_import_gate import client, decide, reverse  # noqa: F401  (client: a fixture)
from tests.test_teams_radio_plans import frequency, radio, w  # noqa: F401  (w: a fixture)

pytestmark = pytest.mark.asyncio

GUIDE = Path(__file__).resolve().parents[2] / "docs" / "team-leads" / "radio-plan.md"
HEADINGS = [t.label for t in TARGETS.values() if t.kind != "ignore"]


# ========== HELPERS ==========

@pytest_asyncio.fixture(autouse=True)
async def as_the_app_stores_them(w, db):
    """The shared entries' offsets as FrequencyCreate saves them."""
    w.first.offset, w.second.offset = "-0.600", "+0.600"
    await db.commit()


def plan_file(*lines):
    """A CSV from dicts keyed by column heading."""
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(dict.fromkeys(k for line in lines for k in line)))
    writer.writeheader()
    writer.writerows(lines)
    return output.getvalue().encode()


def line(plan="Flood plan", role="Primary", **columns):
    """A radio line, on a channel nobody has listed yet unless told otherwise."""
    return {"Plan name": plan, "Role": role, "Method": "Radio", "Frequency": "147.255", "Mode": "FM",
            **{key.replace("_", " "): value for key, value in columns.items()}}


def phone(plan="Flood plan", role="Contingency", number="207-555-0199", **columns):
    return {"Plan name": plan, "Role": role, "Method": "Telephone", "Detail": number, **columns}


async def preview(w, data, user="team_admin"):
    user = w.users[user]
    response = await upload(w.client, w.team, user, data, name="plans.csv", kind="radio_plans")
    assert response.status_code == 201, response.text
    draft = response.json()
    response = await call(w.client, "PUT", f"/{w.team.id}/imports/{draft['id']}/mapping", user,
                          {**draft["suggested_mapping"], "version": draft["version"]})
    assert response.status_code == 200, response.text
    return response.json()


async def rows(w, batch):
    return await rows_of(w.client, w.team, w.users["team_admin"], batch["id"])


async def apply(w, batch):
    return await commit(w.client, w.team, w.users["team_admin"], batch)


async def apply_file(w, *lines):
    return await apply(w, await preview(w, plan_file(*lines)))


async def undo(w, batch):
    return await reverse(w.client, w.team, w.users["team_admin"], batch["id"], batch["version"])


async def plans(w, user="team_admin"):
    return (await w.call("GET", "?include_archived=true", user=user))["plans"]


async def named(w, name, user="team_admin"):
    return next(p for p in await plans(w, user) if (p["adopted"] or p["draft"])["name"] == name)


async def frequencies(db):
    return {f.id: f for f in await db.scalars(select(Frequency).execution_options(populate_existing=True))}


async def count(db, model, *where):
    return await db.scalar(select(func.count()).select_from(model).where(*where))


def said(row):
    return " | ".join(m["text"] for m in row["messages"])


# ========== DOWNLOADS AND THE ROUND TRIP ==========

async def test_template_and_example_round_trip(w, db):
    admin = w.users["team_admin"]
    for example in (False, True):
        response = await call(w.client, "GET", f"/{w.team.id}/imports/template.csv", admin,
                              params={"kind": "radio_plans", "example": example})
        table = csv_rows(response)
        assert table[0] == ["# ectlogger-teams-template radio_plans v1"]
        assert table[1] == HEADINGS
        batch = await preview(w, response.content)
        assert len(batch["mapping"]["columns"]) == len(HEADINGS), "every column is suggested"
        assert batch["mapping"]["key_column"] is None
        assert batch["counts"] == ({"rows": 4, "create": 4} if example else {"rows": 0})
    # A spreadsheet would read -0.600 as a formula, so the download protects it.
    assert table[2][HEADINGS.index("Offset")] == "'-0.600"
    preview_rows = await rows(w, batch)
    assert items(preview_rows[0])["offset"]["new"] == "-0.600"
    assert items(preview_rows[0])["depends_on"]["new"] == ["Example Hill", "Commercial power"]
    # Both radio channels are new to the shared list, and the preview says so without adding them.
    assert all("new entry" in said(row) for row in preview_rows[:2])
    assert len(await frequencies(db)) == 2

    result = await apply(w, batch)
    assert result["counts"] == {"rows": 4, "created": 4} and result["reconciled"]
    plan = await named(w, "Example storm plan")
    assert plan["adopted"] is None
    draft = plan["draft"]
    assert [(e["role"], e["kind"]) for e in draft["entries"]] == [
        ("primary", "radio"), ("alternate", "radio"), ("contingency", "telephone"), ("emergency", "winlink")]
    assert draft["purpose"] == "Coastal storms and wide power outages" and draft["windows"] == []
    assert draft["entries"][0]["channel"]["offset"] == "-0.600"
    assert draft["entries"][2]["detail"] == "207-555-0142"
    assert len(await frequencies(db)) == 4
    history = list(await db.scalars(select(TeamHistory.action)))
    assert history.count("radio_plan.draft_saved") == 1 and "import.committed" in history

    keys = csv_rows(await call(w.client, "GET", f"/{w.team.id}/imports/reference-keys.csv", admin,
                               params={"kind": "radio_plans", "namespace": "any"}))
    assert keys == [["Plan name", "Status"], ["Example storm plan", "Draft"]]


# ========== A DRAFT REACHES NOTHING UNTIL ADOPTED ==========

async def test_a_new_plan_reaches_no_member_net_or_card_until_adopted(w, db):
    net = Net(name="Weekly", owner_id=w.users["team_admin"].id, status=NetStatus.DRAFT)
    db.add(net)
    await db.commit()
    await apply_file(w, line(), phone())
    plan = await named(w, "Flood plan")

    # The member view: not listed, and not there by address.
    assert await plans(w, "member") == []
    await w.call("GET", f"/{plan['id']}", user="member", status=404)
    # A net's channel list: nothing from the draft, for staff either.
    assert await w.channels() == [] and await w.channels("member") == []
    assert await count(db, net_frequencies) == 0
    # The card: the only version anyone can print is the one marked draft.
    assert plan["adopted"] is None and plan["draft"]["state"] == "draft"

    await w.adopt(plan)
    assert [p["adopted"]["name"] for p in await plans(w, "member")] == ["Flood plan"]
    assert (await w.call("GET", f"/{plan['id']}", user="member"))["adopted"]["entries"]
    assert [c["frequency"]["frequency"] for c in await w.channels("member")] == ["147.255"]


async def test_a_draft_beside_an_adopted_plan_changes_nothing_until_adopted(w, db):
    plan = await w.adopted()
    before = {user: await w.call("GET", f"/{plan['id']}", user=user) for user in ("member", "team_admin")}
    channels = await w.channels("member")

    batch = await preview(w, plan_file(
        line("Storm activation", Start_listening="When the river is over the road"), phone("Storm activation")))
    first = (await rows(w, batch))[0]
    assert "stays in force" in said(first) and "the adopted plan has 3" in said(first)
    assert (await apply(w, batch))["counts"] == {"rows": 2, "created": 2}

    after = await w.call("GET", f"/{plan['id']}")
    # The adopted version is what members see and what Print card prints.
    assert after["adopted"] == before["team_admin"]["adopted"]
    assert await w.call("GET", f"/{plan['id']}", user="member") == before["member"]
    assert await w.channels("member") == channels
    draft = after["draft"]
    assert len(draft["entries"]) == 2 and draft["name"] == "Storm activation"
    # A file holds no listening windows, and a blank cell erases nothing.
    assert draft["windows"] == after["adopted"]["windows"] != []
    assert draft["purpose"] == after["adopted"]["purpose"]
    assert draft["start_when"] == "When the river is over the road"

    await w.adopt(after)
    assert (await w.call("GET", f"/{plan['id']}", user="member"))["adopted"]["number"] == 2
    assert [c["frequency"]["frequency"] for c in await w.channels("member")] == ["147.255"]


async def test_a_file_matching_the_adopted_plan_makes_no_draft(w, db):
    plan = await w.adopted(radio(w.first), {"role": "contingency", "kind": "telephone", "detail": "207-555-0199"})
    same = [line("storm activation", Frequency="146.940", Offset="-0.6", TX_tone="100", Description="repeater 146.940"),
            phone("Storm activation")]
    batch = await preview(w, plan_file(*same))
    assert batch["counts"] == {"rows": 2, "unchanged": 2}
    assert "no draft" in said((await rows(w, batch))[0])
    assert (await apply(w, batch))["counts"] == {"rows": 2, "unchanged": 2}
    assert (await w.call("GET", f"/{plan['id']}"))["draft"] is None
    assert len(await frequencies(db)) == 2
    # One different cell is a change.
    changed = [same[0], {**same[1], "Detail": "207-555-0100"}]
    assert (await preview(w, plan_file(*changed)))["counts"] == {"rows": 2, "create": 2}


# ========== PLANS THE FILE CAN'T WRITE ==========

async def test_a_plan_with_a_draft_is_refused_and_other_plans_import(w, db):
    plan = await w.add(name="Storm activation")
    file = plan_file(phone("Storm activation"), phone("Flood plan"))
    batch = await preview(w, file)
    refused, fine = await rows(w, batch)
    assert refused["outcome"] == "error" and "This plan has a draft. Adopt or discard it first." in said(refused)
    assert fine["outcome"] == "create"
    assert (await apply(w, batch))["counts"] == {"rows": 2, "error": 1, "created": 1}
    assert (await w.call("GET", f"/{plan['id']}"))["draft"] == plan["draft"]

    # The control: discard the draft and the same row is accepted.
    await w.call("DELETE", f"/{plan['id']}/draft", {"version": plan["draft"]["version"]}, status=204)
    assert (await preview(w, plan_file(phone("Storm activation"))))["counts"] == {"rows": 1, "create": 1}


async def test_archived_and_doubled_names_are_refused(w, db):
    plan = await w.adopted()
    archived = await w.call("POST", f"/{plan['id']}/archive", {"version": plan["version"]})
    batch = await preview(w, plan_file(phone("Storm activation")))
    assert "archived. Restore it first" in said((await rows(w, batch))[0])
    await w.call("POST", f"/{plan['id']}/restore", {"version": archived["version"]})
    assert (await preview(w, plan_file(phone("Storm activation"))))["counts"]["create"] == 1

    await w.adopted()  # a second plan of the same name
    batch = await preview(w, plan_file(phone("STORM  activation")))
    assert "Two plans have this name" in said((await rows(w, batch))[0])


# ========== ROW ERRORS ==========

BAD_ROWS = [
    (line("No sign", Offset="0.600"), "Offset", "+ or - sign"),
    (line("Odd tone", TX_tone="101.1"), "TX tone", "standard lists"),
    (line("Bad code", RX_tone="D999"), "RX tone", "standard lists"),
    (line("Wide", Bandwidth="medium"), "Bandwidth", "N (narrow)"),
    (line("No mode", Mode=""), "Mode", "Choose a mode"),
    (line("No channel", Frequency=""), "Frequency", "a frequency or a network"),
    (line("No role", Role=""), "Role", "Choose Primary"),
    (line("Odd role", Role="Backup"), "Role", "Choose what this value means"),
    (line("Numbered", Order="first"), "Order", "whole number"),
    (line("Stray detail", Detail="207-555-0133"), "Detail", "radio line"),
    (phone("Stray radio", Offset="-0.600"), "Offset", "radio columns blank"),
    (phone("No number", number=""), "Detail", "Enter the number"),
    (phone("Long", **{"Test result": "x" * 61}), "Test result", "up to 60"),
    (phone("Many", **{"Depends on": "a;b;c;d;e"}), "Depends on", "up to 4"),
    (phone("When", **{"Last tested": "last spring"}), "Last tested", "date"),
    (phone(""), "Plan name", "plan's name"),
    (phone("N" * 101), "Plan name", "up to 100"),
]


async def test_each_bad_row_names_its_column_and_never_its_value(w, db):
    batch = await preview(w, plan_file(*[row for row, _, _ in BAD_ROWS]))
    found = await rows(w, batch)
    for (source, column, text), row in zip(BAD_ROWS, found):
        problems = {m["column"]: m["text"] for m in row["messages"]}
        assert row["outcome"] == "error" and text in problems.get(column, ""), (source["Plan name"], problems)
    assert "101.1" not in json.dumps([r["messages"] for r in found])
    assert (await apply(w, batch))["counts"] == {"rows": len(BAD_ROWS), "error": len(BAD_ROWS)}
    assert await count(db, TeamRadioPlan) == 0 and len(await frequencies(db)) == 2


async def test_one_bad_row_holds_back_its_plan_only(w, db):
    batch = await preview(w, plan_file(
        line("Flood plan", Frequency="147.255"), line("Flood plan", "Alternate", Frequency="147.300", Offset="0.6"),
        phone("Flood plan"), line("Fire plan", Frequency="147.345")))
    found = await rows(w, batch)
    assert [r["outcome"] for r in found] == ["error", "error", "error", "create"]
    assert "Fix row 3 first" in said(found[0])
    assert (await apply(w, batch))["counts"] == {"rows": 4, "error": 3, "created": 1}
    assert [p["draft"]["name"] for p in await plans(w)] == ["Fire plan"]
    # Nothing from the held plan reached the shared list.
    assert sorted(f.frequency for f in (await frequencies(db)).values()) == ["146.940", "147.090", "147.345"]


async def test_the_plans_text_comes_from_its_first_row(w, db):
    good = await preview(w, plan_file(phone(Purpose="Floods"), phone(role="Emergency", Purpose="Floods"),
                                      phone(role="Alternate", Purpose="")))
    assert good["counts"] == {"rows": 3, "create": 3}
    for first, later, text in (("Floods", "Fires", "Row 2 holds the plan's text"), ("", "Fires", "first row, row 2")):
        batch = await preview(w, plan_file(phone(Purpose=first), phone(role="Emergency", Purpose=later)))
        held, wrong = await rows(w, batch)
        assert text in said(wrong) and wrong["messages"][0]["column"] == "Purpose"
        assert held["outcome"] == "error"


async def test_a_plan_holds_twelve_lines(w):
    lines = [phone(number=f"207-555-01{i:02}") for i in range(13)]
    batch = await preview(w, plan_file(*lines))
    assert batch["counts"] == {"rows": 13, "error": 13}
    assert "up to 12 lines" in said((await rows(w, batch))[0])
    assert (await preview(w, plan_file(*lines[:12])))["counts"] == {"rows": 12, "create": 12}


async def test_lines_are_saved_in_pace_order_then_by_order(w):
    await apply_file(w, phone(role="Emergency", number="207-555-0104"),
                     phone(role="Primary", number="207-555-0103"),
                     {**phone(role="Primary", number="207-555-0102"), "Order": "2"},
                     {**phone(role="primary", number="207-555-0101"), "Order": "1"})
    draft = (await named(w, "Flood plan"))["draft"]
    assert [e["detail"][-4:] for e in draft["entries"]] == ["0101", "0102", "0103", "0104"]


# ========== CHANNELS ==========

async def test_a_listed_channel_is_used_and_a_near_one_is_noted(w, db):
    same = dict(Frequency="146.940", Offset="-0.600", TX_tone="100.0", Description="REPEATER 146.940")
    batch = await preview(w, plan_file(
        line(**same),
        line(role="Alternate", **{**same, "TX_tone": "141.3", "Description": ""}),
        line(role="Contingency", **{**same, "Bandwidth": "N"})))
    used, near, width = await rows(w, batch)
    assert said(used) == "" and items(used)["frequency"]["note"] == "Uses an entry already in the shared list"
    assert "Not the same as the shared entry 146.940 FM, Repeater 146.940." in said(near)
    assert "It differs in: Description, TX tone." in said(near)
    assert "different bandwidth" in said(width)
    await apply(w, batch)

    listed = await frequencies(db)
    assert len(listed) == 3, "one new entry, for the near match"
    assert listed[w.first.id].tx_tone == "100.0" and listed[w.first.id].bandwidth is None, "nothing merged into it"
    entries = (await named(w, "Flood plan"))["draft"]["entries"]
    new = next(i for i in listed if i not in (w.first.id, w.second.id))
    assert [e["frequency_id"] for e in entries] == [w.first.id, new, w.first.id]
    assert listed[new].created_by_id == w.users["team_admin"].id


async def test_one_new_channel_in_two_plans_is_added_once(w, db):
    batch = await preview(w, plan_file(line("Flood plan"), line("Fire plan"), line("Ice plan", Frequency="147.2550")))
    found = await rows(w, batch)
    assert "Row 2 gives this frequency and mode with other settings" in said(found[2])
    await apply(w, batch)
    assert sorted(f.frequency for f in (await frequencies(db)).values()) == [
        "146.940", "147.090", "147.255", "147.2550"]


async def test_dates_and_modes_as_a_spreadsheet_writes_them(w):
    batch = await preview(w, plan_file(line(Mode="fm", Role="primary", Last_tested="11/1/2026")))
    assert "date format" in said((await rows(w, batch))[0])
    response = await call(w.client, "PUT", f"/{w.team.id}/imports/{batch['id']}/mapping", w.users["team_admin"],
                          {**batch["mapping"], "date_format": "M/D/YYYY", "version": batch["version"]})
    assert response.json()["counts"] == {"rows": 1, "create": 1}
    await apply(w, response.json())
    assert (await named(w, "Flood plan"))["draft"]["entries"][0]["tested_on"] == "2026-11-01"


# ========== SKIPPING, AND CHANGES BETWEEN PREVIEW AND COMMIT ==========

async def test_skipping_a_row_skips_its_plan(w, db):
    admin = w.users["team_admin"]
    batch = await preview(w, plan_file(line(), phone(), phone("Fire plan")))
    first, second, other = await rows(w, batch)
    version = await decide(w.client, w.team, admin, batch["id"], second["id"], batch["version"], "skip")
    found = await rows(w, batch)
    assert [r["outcome"] for r in found] == ["skip", "skip", "create"]
    assert found[0]["items"], "a skipped row can still be opened, and included again"
    version = await decide(w.client, w.team, admin, batch["id"], first["id"], version, "accept")
    assert [r["outcome"] for r in await rows(w, batch)] == ["create"] * 3
    version = await decide(w.client, w.team, admin, batch["id"], first["id"], version, "skip")
    result = await commit(w.client, w.team, admin, {**batch, "version": version})
    assert result["counts"] == {"rows": 3, "skipped": 2, "created": 1}
    assert [p["draft"]["name"] for p in await plans(w)] == ["Fire plan"]
    assert len(await frequencies(db)) == 2


async def test_a_change_after_the_preview_holds_back_the_whole_plan(w, db):
    plan = await w.adopted()
    batch = await preview(w, plan_file(line("Storm activation", Frequency="146.940", Offset="-0.600", TX_tone="100.0",
                                            Description="Repeater 146.940"),
                                       phone("Storm activation"), phone("Fire plan")))
    # The shared entry the first row matched is edited before the commit.
    w.first.tx_tone = "141.3"
    await db.commit()
    result = await apply(w, batch)
    assert result["counts"] == {"rows": 3, "conflict": 2, "created": 1}
    assert (await w.call("GET", f"/{plan['id']}"))["draft"] is None

    # And so does a draft somebody else started.
    batch = await preview(w, plan_file(phone("Storm activation"), phone("Storm activation", "Emergency")))
    await w.call("PUT", f"/{plan['id']}/draft",
                 {"name": "Storm activation", "entries": [radio(w.second)], "version": None})
    assert (await apply(w, batch))["counts"] == {"rows": 2, "conflict": 2}


# ========== REVERSAL ==========

async def test_reversal_removes_an_untouched_draft_and_its_unused_channels(w, db):
    plan = await w.adopted()
    batch = await apply_file(w, line("Storm activation"), phone("Storm activation"),
                             line("Flood plan", Frequency="147.300"))
    assert len(await frequencies(db)) == 4
    result = await undo(w, batch)
    assert result["counts"]["reversal"] == {"reversed": 3, "kept": 0}
    after = await w.call("GET", f"/{plan['id']}")
    assert after["draft"] is None and after["adopted"]["number"] == 1
    assert [p["id"] for p in await plans(w)] == [plan["id"]], "the plan the import made is gone"
    assert set(await frequencies(db)) == {w.first.id, w.second.id}
    events = list(await db.scalars(select(AuditEvent.action).where(AuditEvent.action == "frequency.deleted")))
    assert len(events) == 2
    assert list(await db.scalars(select(TeamHistory.action))).count("radio_plan.draft_discarded") == 2


async def test_reversal_keeps_an_adopted_or_edited_draft(w, db):
    batch = await apply_file(w, line("Flood plan"), line("Fire plan", Frequency="147.300"),
                             line("Ice plan", Frequency="147.345"))
    await w.adopt(await named(w, "Flood plan"))
    fire = await named(w, "Fire plan")
    await w.call("PUT", f"/{fire['id']}/draft", {"name": "Fire plan", "entries": [radio(w.first)],
                                                  "version": fire["draft"]["version"]})
    result = await undo(w, batch)
    assert result["counts"]["reversal"] == {"reversed": 1, "kept": 2}
    found = {r["row_number"]: r for r in await rows(w, batch)}
    assert "has been adopted, so it was kept" in said(found[2])
    assert "changed after the import" in said(found[3])
    assert sorted((p["adopted"] or p["draft"])["name"] for p in await plans(w)) == ["Fire plan", "Flood plan"]
    # The adopted line's channel stays; the two nothing uses any more are gone.
    assert sorted(f.frequency for f in (await frequencies(db)).values()) == ["146.940", "147.090", "147.255"]


async def test_reversal_keeps_a_channel_a_net_uses_or_somebody_changed(w, db):
    batch = await apply_file(w, line("Flood plan"), line("Flood plan", "Alternate", Frequency="147.300"))
    listed = {f.frequency: f for f in (await frequencies(db)).values()}
    net = Net(name="Weekly", owner_id=w.users["team_admin"].id, status=NetStatus.DRAFT)
    db.add(net)
    await db.flush()
    await db.execute(net_frequencies.insert().values(net_id=net.id, frequency_id=listed["147.255"].id))
    listed["147.300"].description = "Now described"
    await db.commit()
    assert (await undo(w, batch))["counts"]["reversal"] == {"reversed": 2, "kept": 0}
    assert {"147.255", "147.300"} <= {f.frequency for f in (await frequencies(db)).values()}
    assert await plans(w) == []


async def test_a_discarded_draft_is_said_and_a_later_import_is_reversed_first(w, db):
    batch = await apply_file(w, phone("Flood plan"))
    plan = await named(w, "Flood plan")
    await w.call("DELETE", f"/{plan['id']}/draft", {"version": plan["draft"]["version"]}, status=204)
    assert (await undo(w, batch))["counts"]["reversal"] == {"reversed": 0, "kept": 1}
    assert "already been discarded" in said((await rows(w, batch))[0])

    plan = await w.adopted()
    older = await apply_file(w, phone("Storm activation"))
    await w.adopt(await w.call("GET", f"/{plan['id']}"))
    await apply_file(w, phone("Storm activation", "Emergency"))
    refused = await call(w.client, "POST", f"/{w.team.id}/imports/{older['id']}/reverse", w.users["team_admin"],
                         {"version": older["version"]})
    assert refused.status_code == 409 and "newer import" in refused.json()["detail"]


# ========== WHO ==========

# viewer: may import radio plans (access.may_edit_radio_plans)
VIEWERS = {"team_admin": True, "library_editor": True, "roster_mgr": False, "unit_in": False, "member": False,
           "support": False, "stranger": False, "former": False, "section_lead": False}


@pytest.mark.parametrize("viewer", VIEWERS)
async def test_who_may_import_radio_plans(w, viewer):
    allowed, user = VIEWERS[viewer], w.users[viewer]
    theirs = await preview(w, plan_file(phone()))
    base = f"/{w.team.id}/imports"
    team = await call(w.client, "GET", f"/{w.team.id}", user)
    if team.status_code == 200:
        assert ("radio_plans" in (team.json().get("may_import_kinds") or [])) == allowed
    for suffix in ("/template.csv", "/reference-keys.csv"):
        response = await call(w.client, "GET", base + suffix, user, params={"kind": "radio_plans", "namespace": "x"})
        assert (response.status_code == 200) == allowed, (viewer, suffix, response.text)
    response = await upload(w.client, w.team, user, plan_file(phone()), kind="radio_plans")
    assert (response.status_code == 201) == allowed, (viewer, response.text)
    for method, suffix, body in (("GET", "", None), ("GET", "/rows", None), ("GET", "/corrections.csv", None),
                                 ("POST", "/commit", {"version": theirs["version"]})):
        response = await call(w.client, method, f"{base}/{theirs['id']}{suffix}", user, body)
        assert (response.status_code == 200) == allowed, (viewer, suffix, response.text)
    listed = await call(w.client, "GET", base, user)
    if not allowed and viewer not in ("roster_mgr", "support"):
        assert listed.status_code != 200
    elif viewer == "roster_mgr":  # sees the roster's imports, never a radio plan file
        assert listed.status_code == 200 and listed.json() == []
    else:  # the site's support access lists imports and opens none
        assert theirs["id"] in [b["id"] for b in listed.json()]


async def test_a_library_editor_imports_plans_and_nothing_else(w):
    editor = w.users["library_editor"]
    assert (await upload(w.client, w.team, editor, plan_file(phone()), kind="radio_plans")).status_code == 201
    assert (await upload(w.client, w.team, editor, b"First name\r\nAlex\r\n")).status_code == 403
    assert (await upload(w.client, w.team, w.users["team_admin"], b"First name\r\nAlex\r\n")).status_code == 201
    listed = (await call(w.client, "GET", f"/{w.team.id}/imports", editor)).json()
    assert {b["kind"] for b in listed} == {"radio_plans"}


async def test_an_archived_team_imports_nothing(w, db):
    batch = await preview(w, plan_file(phone()))
    w.team.archived_at = (await db.scalar(select(TeamImportBatch.created_at)))
    await db.commit()
    response = await call(w.client, "POST", f"/{w.team.id}/imports/{batch['id']}/commit", w.users["team_admin"],
                          {"version": batch["version"]})
    assert response.status_code == 403
    assert await count(db, TeamRadioPlan) == 0


# ========== CORRECTIONS AND THE GUIDE ==========

async def test_the_corrections_file_is_formula_safe_and_imports_back(w):
    batch = await preview(w, plan_file(line(Offset="0.600", Description="=SUM(A1)")))
    await apply(w, batch)
    response = await call(w.client, "GET", f"/{w.team.id}/imports/{batch['id']}/corrections.csv",
                          w.users["team_admin"])
    table = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig"))))
    assert table[0][0] == "Problem" and "'=SUM(A1)" in table[1]
    fixed = dict(zip(table[0][1:], table[1][1:]))
    fixed["Offset"] = "+0.600"
    assert (await preview(w, plan_file(fixed)))["counts"] == {"rows": 1, "create": 1}


async def test_the_guide_has_a_row_for_every_column():
    section = GUIDE.read_text().split("\n## Import plans from a spreadsheet\n", 1)[1].split("\n## ", 1)[0]
    table = [r for r in section.split("### Columns", 1)[1].split("\n### ", 1)[0].splitlines() if r.startswith("|")]
    labels = {re.sub(r"[*`]", "", r.split("|")[1]).strip() for r in table[2:]}
    assert labels == set(HEADINGS)
