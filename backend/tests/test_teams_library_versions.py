"""Adopted versions of library pages and files, and "read and understood"
(app/teams/library_versions.py; TEAM-ACTIVATION-CALLOUTS.md 5.18).

The invariant under test: what a member reads is the version in force, by
every route, until somebody adopts a change. Synthetic data only.
"""
import json
import re
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.main import app
from app.models import (
    TeamAsset, TeamHistory, TeamKitGuide, TeamLibraryConfirmation, TeamLibraryFile, TeamLibraryItem,
    TeamLibraryPageVersion, TeamLibraryVersion, TeamMembership, TeamTrainingLevelRecord, TeamTrainingRecord,
    TeamUnit, TeamUnitAssignment,
)
from app.teams import library as L
from tests.test_teams_library import NOW, PDF, _member, _user, add_item, build as _build, headers, upload, viewer

pytestmark = pytest.mark.asyncio

DRAFT_TEXT, DRAFT_FILE, DRAFT_BYTES = "sentinel-draft-text", "sentinel-draft-name.pdf", PDF + b"sentinel-draft-bytes"
EVERYONE_ELSE = ("signed_out", "stranger", "interested", "historical", "other_admin", "teammate", "roster", "site_admin")


async def build(db):
    """test_teams_library.build, with ids that can still be read after db.expire_all()."""
    w = await _build(db)
    w.m = {key: SimpleNamespace(id=member.id) for key, member in w.m.items()}
    return w


def url(w, item, rest=""):
    return f"/api/teams/{w.T}/library/{item['id'] if isinstance(item, dict) else item}{rest}"


async def call(client, w, who, method, path, expect=200, **body):
    r = await client.request(method, path, headers=headers(viewer(w, who)), **({"json": body} if body else {}))
    if expect is not None:
        assert r.status_code == expect, (who, method, path, r.status_code, r.text[:300])
    return r.json() if r.content and r.headers["content-type"].startswith("application/json") else None


async def detail(client, w, item, who="editor"):
    return await call(client, w, who, "GET", url(w, item))


async def page(client, w, **fields):
    return await add_item(client, w, kind="page", url=None, **{"title": "Storm plan", "body": "Text one", **fields})


async def edit(client, w, item, who="editor", expect=200, **fields):
    now = await detail(client, w, item)
    return await call(client, w, who, "PATCH", url(w, item), expect, version=now["version"], **fields)


async def adopt(client, w, item, who="editor", expect=200, **fields):
    now = await detail(client, w, item)
    return await call(client, w, who, "POST", url(w, item, "/adopt"), expect, version=now["version"], **fields)


async def replace(client, w, item, name=DRAFT_FILE, content=DRAFT_BYTES, who="editor"):
    now = await detail(client, w, item)
    r = await client.post(url(w, item, "/file"), headers=headers(w.u[who]), data={"version": str(now["version"])},
                          files={"file": (name, content, "application/pdf")})
    assert r.status_code == 200, r.text
    return r.json()


def on_disk():
    return sorted(p.name for p in L.LIBRARY_DIR.rglob("*") if p.is_file())


# ========== A CHANGE IS A DRAFT BESIDE WHAT IS IN FORCE ==========

async def test_a_page_change_waits_until_it_is_adopted(client, db):
    w = await build(db)
    item = await page(client, w, visibility="members", effective_on="2026-01-02")
    assert item["adoption"]["number"] == 1 and item["has_draft"] is False
    before = await detail(client, w, item, "teammate")

    saved = await edit(client, w, item, body="Text two")
    assert saved["body"] == "Text one" and saved["draft"]["body"] == "Text two" and saved["draft"]["number"] == 2
    assert saved["has_draft"] is True and saved["actions"]["adopt"] is True
    during = await detail(client, w, item, "teammate")
    # Only the save token differs: not the text, not "updated", and no word that a draft exists.
    assert {k: v for k, v in during.items() if k != "version"} == {k: v for k, v in before.items() if k != "version"}
    assert during["has_draft"] is None and during["draft"] is None and during["earlier"] is None

    done = await adopt(client, w, item, approved_by="County EMA", effective_on="2026-12-24")
    assert done["body"] == "Text two" and done["draft"] is None and done["effective_on"] == "2026-12-24"
    member = await detail(client, w, item, "teammate")
    assert member["body"] == "Text two"
    assert member["adoption"]["number"] == 2 and member["adoption"]["approved_by"] == "County EMA"
    assert member["adoption"]["adopted_by"] == "N1EDIT" and member["adoption"]["adopted_at"]

    # The version it replaced: library editors only.
    earlier = done["earlier"][0]
    assert earlier["number"] == 1 and earlier["effective_on"] == "2026-01-02"
    old = url(w, item, f"/adopted/{earlier['version_id']}")
    assert (await call(client, w, "editor", "GET", old))["body"] == "Text one"
    for who in EVERYONE_ELSE:
        await call(client, w, who, "GET", old, 403 if who in ("teammate", "roster", "site_admin") else 404)
    actions = (await db.scalars(select(TeamHistory.action).where(TeamHistory.action.like("library.%"))
                                .order_by(TeamHistory.id))).all()
    assert actions == ["library.item_added", "library.draft_saved", "library.adopted"]


async def test_plain_edits_apply_at_once_and_start_no_draft(client, db):
    w = await build(db)
    item = await page(client, w)
    saved = await edit(client, w, item, title="New title", description="About", category="checklist",
                       review_on="2027-01-01", owner_membership_id=w.m["teammate"].id, body="Text one",
                       effective_on="2026-02-03")
    assert saved["draft"] is None and saved["adoption"]["number"] == 1
    member = await detail(client, w, item, "teammate")
    assert member["title"] == "New title" and member["effective_on"] == member["adoption"]["effective_on"] == "2026-02-03"
    # With a draft waiting, a title still applies at once and the draft stays.
    await edit(client, w, item, body="Text two")
    saved = await edit(client, w, item, title="Third title", body="Text two")
    assert saved["title"] == "Third title" and saved["draft"]["body"] == "Text two" and saved["body"] == "Text one"


async def test_a_file_change_waits_and_earlier_files_are_kept(client, db):
    w = await build(db)
    item = (await upload(client, w, visibility="members")).json()
    first = item["file"]["id"]
    saved = await replace(client, w, item)
    draft = saved["draft"]["file"]
    assert saved["file"]["id"] == first and draft["file_name"] == DRAFT_FILE
    assert [f["id"] for f in saved["files"]] == [first]  # the draft is not history
    get = lambda who, file: client.get(url(w, item, f"/files/{file}"), headers=headers(viewer(w, who)))
    assert (await get("teammate", first)).content == PDF
    assert (await get("editor", draft["id"])).content == DRAFT_BYTES
    for who in EVERYONE_ELSE:
        assert (await get(who, draft["id"])).status_code == 404, who

    # A second draft file takes the first one's place, on disk too.
    saved = await replace(client, w, item, "second.pdf", PDF + b"second")
    assert len(on_disk()) == 2 and saved["draft"]["number"] == 2
    done = await adopt(client, w, item)
    second = done["file"]["id"]
    assert done["file"]["file_name"] == "second.pdf" and (await get("teammate", second)).content == PDF + b"second"
    assert done["earlier"][0]["file"]["id"] == first
    assert (await get("editor", first)).content == PDF and (await get("teammate", first)).status_code == 403

    # Discarding a draft deletes its own file and no file a version names.
    await replace(client, w, item, "third.pdf", PDF + b"third")
    assert len(on_disk()) == 3
    now = await detail(client, w, item)
    done = await call(client, w, "editor", "DELETE", url(w, item, "/draft"), version=now["version"])
    assert done["draft"] is None and len(on_disk()) == 2
    assert (await get("editor", first)).content == PDF and (await get("teammate", second)).content == PDF + b"second"
    assert await db.scalar(select(func.count(TeamLibraryFile.id))) == 2


async def test_a_draft_that_names_a_kept_file_never_deletes_it(client, db):
    """The rule itself, on a shape no route makes: a draft pointing at the file version 1 still uses."""
    w = await build(db)
    item = (await upload(client, w)).json()
    first = item["file"]["id"]
    await replace(client, w, item)
    await adopt(client, w, item)
    db.add(TeamLibraryVersion(item_id=item["id"], number=3, state="draft", file_id=first, updated_at=NOW))
    await db.commit()
    now = await detail(client, w, item)
    await call(client, w, "editor", "DELETE", url(w, item, "/draft"), version=now["version"])
    r = await client.get(url(w, item, f"/files/{first}"), headers=headers(w.u["editor"]))
    assert r.status_code == 200 and r.content == PDF


async def test_a_failed_file_draft_changes_nothing(client, db):
    from sqlalchemy.ext.asyncio import AsyncSession
    w = await build(db)
    item = (await upload(client, w)).json()
    await replace(client, w, item)
    before = on_disk()

    async def fail(self):
        raise RuntimeError("commit failed")
    with pytest.MonkeyPatch.context() as patch, pytest.raises(RuntimeError):
        patch.setattr(AsyncSession, "commit", fail)
        await replace(client, w, item, "x.pdf")
    await db.rollback()
    assert on_disk() == before


# ========== NO ROUTE SHOWS A DRAFT ==========

async def _drafted_team(client, db):
    """A page and a file each with a draft, wired to everything that reads the library."""
    w = await build(db)
    text = await page(client, w, visibility="public", review_on="2026-01-01", owner_membership_id=w.m["teammate"].id)
    file = (await upload(client, w, visibility="members", review_on="2026-01-01",
                         owner_membership_id=w.m["teammate"].id)).json()
    kit = TeamAsset(team_id=w.T, name="Go-kit", category="kit", created_at=NOW, version=1)
    db.add(kit)
    await db.flush()
    guides = [TeamKitGuide(kit_id=kit.id, item_id=i["id"]) for i in (text, file)]
    db.add_all(guides)
    await db.commit()
    await edit(client, w, text, body=DRAFT_TEXT)
    await edit(client, w, text, confirm_requested=True)
    await replace(client, w, file)
    await call(client, w, "admin", "POST", f"/api/teams/{w.T}/open-actions", 201, what="Finish it",
               link={"kind": "library", "id": text["id"]}, holder_membership_id=w.m["teammate"].id, due_on="2026-01-01")
    ids = {
        "team_id": [w.T], "item_id": [text["id"], file["id"]], "kit_id": [kit.id], "asset_id": [kit.id],
        "guide_id": [g.id for g in guides], "membership_id": [m.id for m in w.m.values()],
        "version_id": list(await db.scalars(select(TeamLibraryVersion.id)))
        + list(await db.scalars(select(TeamLibraryPageVersion.id))),
        "file_id": list(await db.scalars(select(TeamLibraryFile.id))),
    }
    await db.commit()
    return w, ids


def _get_paths(ids):
    """Every GET under /api/teams that these ids can fill, in every combination."""
    from itertools import product
    paths = [path for path, methods in app.openapi()["paths"].items() if "get" in methods]
    for path in sorted(p for p in paths if p.startswith("/api/teams")):
        names = re.findall(r"{(\w+)(?::\w+)?}", path)
        if all(name in ids for name in names):
            for values in product(*(ids[name] for name in names)):
                filled = path
                for name, value in zip(names, values):
                    filled = re.sub(r"{%s(:\w+)?}" % name, str(value), filled)
                yield filled


async def _sweep(client, w, who, ids):
    """(paths asked, paths answered, paths that carried any part of a draft)."""
    asked, answered, leaked = 0, 0, []
    for path in _get_paths(ids):
        r = await client.get(path, headers=headers(viewer(w, who)))
        asked += 1
        answered += r.status_code == 200
        if b"sentinel-draft" in r.content or "sentinel-draft" in str(r.headers):
            leaked.append(path)
    return asked, answered, leaked


@pytest.mark.parametrize("who", EVERYONE_ELSE)
async def test_a_draft_reaches_nobody_by_any_route(client, db, who):
    w, ids = await _drafted_team(client, db)
    asked, answered, leaked = await _sweep(client, w, who, ids)
    assert leaked == [] and asked > 60 and answered > 0


async def test_the_sweep_finds_a_draft_for_an_editor(client, db):
    w, ids = await _drafted_team(client, db)
    _, _, leaked = await _sweep(client, w, "editor", ids)
    assert any("/files/" in path for path in leaked) and any(re.search(r"/library/\d+$", path) for path in leaked)
    # Even for them, a kit guide, its print, the list and Needs attention name only what is in force.
    assert not [path for path in leaked if "guides" in path or "attention" in path or path.endswith("/library")]


async def test_kit_guide_print_follows_the_version_in_force(client, db):
    w, ids = await _drafted_team(client, db)
    kit, (text_guide, file_guide), (text, file) = ids["kit_id"][0], ids["guide_id"], ids["item_id"]
    at = lambda guide: f"/api/teams/{w.T}/assets/{kit}/guides/{guide}/print"
    first = await call(client, w, "teammate", "GET", at(text_guide))
    assert first["body"] == "Text one" and first["page_version"] == 1 and "adopted_version" not in first
    assert (await call(client, w, "teammate", "GET", at(file_guide)))["file_name"] == "plan.pdf"
    await adopt(client, w, text)
    await adopt(client, w, file)
    after = await call(client, w, "teammate", "GET", at(text_guide))
    assert after["body"] == DRAFT_TEXT and after["adopted_version"] == 2
    assert (await call(client, w, "teammate", "GET", at(file_guide)))["file_name"] == DRAFT_FILE


async def test_a_draft_item_is_read_and_changed_in_place_as_before(client, db):
    w = await build(db)
    item = await page(client, w, status="draft")
    assert item["adoption"] is None and item["actions"]["adopt"] is True
    saved = await edit(client, w, item, body="Text two")
    assert saved["body"] == "Text two" and saved["draft"] is None and len(saved["page_versions"]) == 2
    await call(client, w, "teammate", "GET", url(w, item), 404)
    done = await adopt(client, w, item, approved_by="County EMA")
    assert done["adoption"]["number"] == 1 and done["status"] == "adopted" and done["body"] == "Text two"
    assert (await detail(client, w, item, "teammate"))["body"] == "Text two"


# ========== STATUS ==========

async def test_status_and_versions_stay_in_step(client, db):
    w = await build(db)
    item = await page(client, w)
    await edit(client, w, item, body="Text two")
    # A waiting draft belongs to the version it would replace.
    for status in ("draft", "superseded"):
        await edit(client, w, item, expect=409, status=status)
    now = await detail(client, w, item)
    await call(client, w, "editor", "DELETE", url(w, item, "/draft"), version=now["version"])

    # Taken back to draft: members stop reading it, and version 1 is kept.
    back = await edit(client, w, item, status="draft", body="Text three")
    assert back["body"] == "Text three" and back["adoption"] is None and back["earlier"][0]["number"] == 1
    await call(client, w, "teammate", "GET", url(w, item), 404)
    again = await edit(client, w, item, status="adopted")
    assert again["adoption"]["number"] == 2 and again["body"] == "Text three"
    old = await call(client, w, "editor", "GET", url(w, item, f"/adopted/{again['earlier'][0]['version_id']}"))
    assert old["body"] == "Text one"

    # Superseded: still read by members, and not changed until it is adopted again.
    await edit(client, w, item, status="superseded")
    assert (await detail(client, w, item, "teammate"))["body"] == "Text three"
    await edit(client, w, item, expect=409, body="Text four")
    await adopt(client, w, item, expect=409)
    both = await edit(client, w, item, status="adopted", body="Text four")
    assert both["body"] == "Text three" and both["draft"]["body"] == "Text four" and both["adoption"]["number"] == 2


async def test_links_and_references_keep_changing_at_once(client, db):
    w = await build(db)
    item = await add_item(client, w)
    assert item["adoption"] is None
    saved = await edit(client, w, item, url="https://example.com/b")
    assert saved["url"] == "https://example.com/b" and saved["draft"] is None
    await adopt(client, w, item, expect=400)
    await edit(client, w, item, expect=400, confirm_requested=True)
    assert await db.scalar(select(func.count(TeamLibraryVersion.id))) == 0


async def test_nothing_to_adopt_or_discard(client, db):
    w = await build(db)
    item = await page(client, w)
    await adopt(client, w, item, expect=409)
    await call(client, w, "editor", "DELETE", url(w, item, "/draft"), 409, version=item["version"])
    await edit(client, w, item, body="Text two")
    # The token from before the draft was saved.
    await call(client, w, "editor", "POST", url(w, item, "/adopt"), 409, version=item["version"])


@pytest.mark.parametrize("who", EVERYONE_ELSE)
async def test_only_library_editors_adopt_or_discard(client, db, who):
    w = await build(db)
    item = await page(client, w)
    now = await edit(client, w, item, body="Text two")
    for method, rest in (("POST", "/adopt"), ("DELETE", "/draft")):
        await call(client, w, who, method, url(w, item, rest), 403, version=now["version"])
    assert (await detail(client, w, item))["draft"]["body"] == "Text two"


async def test_archived_team_keeps_its_draft_for_its_editors(client, db):
    w = await build(db)
    item = (await upload(client, w)).json()
    now = await replace(client, w, item)
    (await db.get(type(w.team), w.T)).archived_at = NOW
    await db.commit()
    seen = await detail(client, w, item)
    assert seen["draft"]["file"]["file_name"] == DRAFT_FILE and seen["actions"]["adopt"] is False
    file = url(w, item, f"/files/{seen['draft']['file']['id']}")
    assert (await client.get(file, headers=headers(w.u["editor"]))).content == DRAFT_BYTES
    assert (await client.get(file, headers=headers(w.u["teammate"]))).status_code == 404
    await call(client, w, "admin", "POST", url(w, item, "/adopt"), 403, version=now["version"])


async def test_a_visitor_is_not_told_who_approved(client, db):
    w = await build(db)
    item = await page(client, w, visibility="public", status="draft")
    await adopt(client, w, item, approved_by="Pat Example")
    for who, told in (("stranger", False), ("signed_out", False), ("teammate", True), ("site_admin", True)):
        seen = (await detail(client, w, item, who))["adoption"]
        assert seen["number"] == 1 and seen["approved_by"] == ("Pat Example" if told else None)
        assert (seen["adopted_by"] is not None) == told


async def test_deleting_an_item_deletes_its_versions_and_unlinks_actions(client, db):
    w, ids = await _drafted_team(client, db)
    text, file = ids["item_id"]
    for guide in await db.scalars(select(TeamKitGuide)):
        guide.item_id = None
    await db.commit()
    now = await detail(client, w, text)
    await call(client, w, "teammate", "POST", url(w, text, "/confirm"), version_id=now["adoption"]["version_id"])
    for item in (text, file):
        now = await detail(client, w, item)
        await call(client, w, "editor", "DELETE", url(w, item), 204, version=now["version"])
    for model in (TeamLibraryItem, TeamLibraryVersion, TeamLibraryConfirmation, TeamLibraryFile):
        assert await db.scalar(select(func.count(model.id))) == 0
    assert on_disk() == []
    row = (await call(client, w, "teammate", "GET", f"/api/teams/{w.T}/open-actions"))["open"][0]
    assert row["what"] == "Finish it" and row["link"] is None


# ========== READ AND UNDERSTOOD ==========

async def _asking(client, db):
    w = await build(db)
    w.m["paper"] = SimpleNamespace(id=(await _member(db, w.team, None, first_name="Pat", last_name="Paper")).id)
    await db.commit()
    item = await page(client, w)
    return w, await edit(client, w, item, confirm_requested=True)


def read(item):
    return {"version_id": item["adoption"]["version_id"]}


async def test_a_member_confirms_and_sees_only_their_own(client, db):
    w, item = await _asking(client, db)
    mine = await detail(client, w, item, "teammate")
    assert mine["confirmation"] == {"confirmed_at": None, "number": None, "recorded_by": None}
    assert mine["actions"]["confirm"] is True and mine["actions"]["see_confirmations"] is False
    rows = (await call(client, w, "teammate", "GET", f"/api/teams/{w.T}/attention"))["items"]
    assert [r["title"] for r in rows if r["kind"] == "library_confirm"] == ["Storm plan"]

    done = await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(item))
    assert done["confirmation"]["confirmed_at"] and done["confirmation"]["number"] == 1
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(item))  # twice is once
    assert await db.scalar(select(func.count(TeamLibraryConfirmation.id))) == 1
    rows = (await call(client, w, "teammate", "GET", f"/api/teams/{w.T}/attention"))["items"]
    assert not [r for r in rows if r["kind"] == "library_confirm"]
    await call(client, w, "teammate", "GET", url(w, item, "/confirmations"), 403)
    # The other members' answers are their own.
    assert (await detail(client, w, item, "roster"))["confirmation"]["confirmed_at"] is None

    record = await call(client, w, "teammate", "GET", f"/api/teams/{w.T}/me/export.json")
    assert [(r["title"], r["version"]) for r in record["read_and_understood"]] == [("Storm plan", 1)]


async def test_staff_see_who_has_and_who_has_not(client, db):
    w, item = await _asking(client, db)
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(item))
    for who in ("admin", "roster", "editor"):
        seen = await call(client, w, who, "GET", url(w, item, "/confirmations"))
        assert (seen["confirmed"], seen["not_confirmed"]) == (1, 4)
        assert seen["people"][-1]["member"]["membership_id"] == w.m["teammate"].id
    for who in ("signed_out", "stranger", "interested", "historical", "other_admin", "teammate", "site_admin"):
        r = await client.get(url(w, item, "/confirmations"), headers=headers(viewer(w, who)))
        assert r.status_code in (403, 404) and "Tess" not in r.text, who


async def test_staff_record_it_for_a_member_with_no_account(client, db):
    w, item = await _asking(client, db)
    paper, tess = w.m["paper"].id, w.m["teammate"].id
    seen = await call(client, w, "roster", "GET", url(w, item, "/confirmations"))
    assert [p["member"]["membership_id"] for p in seen["people"] if p["may_record"]] == [paper]
    for who in EVERYONE_ELSE:
        if who != "roster":
            await call(client, w, who, "POST", url(w, item, f"/confirmations/{paper}"),
                       403 if who in ("teammate", "site_admin") else 404, **read(item))
    # A member with an account answers for themselves, and one of another team's isn't here.
    await call(client, w, "admin", "POST", url(w, item, f"/confirmations/{tess}"), 403, **read(item))
    await call(client, w, "admin", "POST", url(w, item, f"/confirmations/{w.m['other_member'].id}"), 404, **read(item))
    done = await call(client, w, "roster", "POST", url(w, item, f"/confirmations/{paper}"), **read(item))
    row = next(p for p in done["people"] if p["member"]["membership_id"] == paper)
    assert row["confirmed_at"] and row["recorded_by"] == "N1ROST" and row["may_record"] is False
    history = await db.scalar(select(TeamHistory).where(TeamHistory.action == "library.confirmation_recorded"))
    assert history.membership_id == paper


async def test_a_unit_manager_records_only_for_their_own_unit(client, db):
    w, item = await _asking(client, db)
    unit = TeamUnit(team_id=w.T, name="North", level=1, sort_order=1, created_at=NOW)
    db.add(unit)
    await db.flush()
    w.u["unit"] = await _user(db, "unit")
    await _member(db, w.team, w.u["unit"], grant="roster_manager", unit=unit.id)
    near = await _member(db, w.team, None, first_name="Near")
    db.add(TeamUnitAssignment(membership_id=near.id, unit_id=unit.id, is_primary=True, created_at=NOW))
    await db.commit()
    await call(client, w, "unit", "POST", url(w, item, f"/confirmations/{w.m['paper'].id}"), 403, **read(item))
    await call(client, w, "unit", "POST", url(w, item, f"/confirmations/{near.id}"), **read(item))


async def test_a_new_version_asks_again_only_when_the_editor_says_so(client, db):
    w, item = await _asking(client, db)
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(item))
    await edit(client, w, item, body="Text two")
    await adopt(client, w, item)
    assert (await detail(client, w, item, "teammate"))["confirmation"]["number"] == 1  # still counts
    # Reading version 1 is not reading version 2.
    await call(client, w, "roster", "POST", url(w, item, "/confirm"), 409, **read(item))

    await edit(client, w, item, body="Text three")
    third = await adopt(client, w, item, ask_again=True)
    assert (await detail(client, w, item, "teammate"))["confirmation"]["confirmed_at"] is None
    seen = await call(client, w, "admin", "GET", url(w, item, "/confirmations"))
    assert seen["number"] == 3 and seen["confirmed"] == 0
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(third))
    assert await db.scalar(select(func.count(TeamLibraryConfirmation.id))) == 2


async def test_asking_is_off_by_default_and_refused_where_members_cannot_read(client, db):
    w = await build(db)
    item = await page(client, w)
    assert item["confirm_requested"] is False and item["confirmation"] is None
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), 403, **read(item))
    await call(client, w, "admin", "GET", url(w, item, "/confirmations"), 403)
    for fields in ({"visibility": "staff"}, {"status": "draft"}):
        other = await page(client, w, title="Other", **fields)
        await edit(client, w, other, expect=400, confirm_requested=True)
    # Narrowed to staff later: nobody is asked any more, staff included.
    await edit(client, w, item, confirm_requested=True)
    await edit(client, w, item, visibility="staff")
    assert (await detail(client, w, item, "roster"))["actions"]["confirm"] is False
    # Off again: what people said is kept, and turning it on asks about the version in force.
    await edit(client, w, item, visibility="members")
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(item))
    await edit(client, w, item, confirm_requested=False)
    assert (await detail(client, w, item, "teammate"))["confirmation"] is None
    await edit(client, w, item, confirm_requested=True)
    assert (await detail(client, w, item, "teammate"))["confirmation"]["number"] == 1


async def test_with_the_roster_hidden_an_editor_gets_the_counts(client, db):
    from app.models import TeamPolicySetting
    w, item = await _asking(client, db)
    row = await db.scalar(select(TeamPolicySetting).where(TeamPolicySetting.team_id == w.T,
                                                          TeamPolicySetting.key == "roster_visible_to_members"))
    row.value = json.dumps(False)
    await db.commit()
    seen = await call(client, w, "editor", "GET", url(w, item, "/confirmations"))
    assert seen["people"] is None and seen["not_confirmed"] == 5
    assert (await call(client, w, "roster", "GET", url(w, item, "/confirmations")))["people"]


async def test_a_confirmation_is_not_training_and_an_archived_team_takes_none(client, db):
    w, item = await _asking(client, db)
    stage = (await db.get(TeamMembership, w.m["teammate"].id)).stage
    await call(client, w, "teammate", "POST", url(w, item, "/confirm"), **read(item))
    for model in (TeamTrainingRecord, TeamTrainingLevelRecord):
        assert await db.scalar(select(func.count(model.id))) == 0
    assert await db.scalar(select(TeamMembership.stage).where(TeamMembership.id == w.m["teammate"].id)) == stage
    (await db.get(type(w.team), w.T)).archived_at = NOW
    await db.commit()
    await call(client, w, "roster", "POST", url(w, item, "/confirm"), 403, **read(item))
    await call(client, w, "admin", "POST", url(w, item, f"/confirmations/{w.m['paper'].id}"), 403, **read(item))
