"""Operating guides for team kits, with library-controlled visibility."""
import json

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app import schemas as S
from app.models import TeamKitGuideReport
from app.routers.teams_core import Db, Viewer, _support_read, _team_for
from app.routers.teams_library import _item_responses, _readable_item, create_library_item
from app.teams import access as A, assets, guides as G, maintenance
from app.teams.history import record_team_history
from app.teams.members import check_version, now

router = APIRouter()
GUIDES = "/{team_id}/assets/{kit_id}/guides"
GUIDE = GUIDES + "/{guide_id}"
REPORTS = GUIDE + "/reports"


def allow(permitted):
    if not permitted:
        raise HTTPException(403, "You do not have permission for this guide action.")


async def context(db, team_id, kit_id, user, *, write=False):
    team, access = await _team_for(db, team_id, user, A.may_see_equipment, write=write)
    kit = await G.kit_for(db, team_id, kit_id)
    return team, access, kit


async def editable(db, team_id, kit_id, guide_id, user, version):
    _, access, kit = await context(db, team_id, kit_id, user, write=True)
    guide, item = await G.guide_for(db, kit, guide_id, access)
    allow(A.may_link_kit_guide(access, kit, item))
    check_version(guide, version)
    guide.version += 1
    return kit, guide, item


def history(db, user, action, kit, item):
    # The kit name identifies the event even for a private library draft.
    record_team_history(db, kit.team_id, action, user, details=dict(name=kit.name, kit_id=kit.id, item_id=item.id))


@router.get(GUIDES)
async def list_guides(team_id: int, kit_id: int, db: Db, user: Viewer):
    """List readable guides, current library metadata, review reasons and available actions."""
    team, access, kit = await context(db, team_id, kit_id, user)
    states = await G.states(db, team_id, access, kit=kit)
    library = await _item_responses(db, team_id, access, [s.item for s in states])
    rows = []
    for state, document in zip(states, library):
        guide = state.guide
        actions = A.kit_guide_actions(access, kit, state.item)
        row = dict(id=guide.id, version=guide.version, item=document, reviewed_on=guide.reviewed_on,
                   reviewer_callsign=G.reviewer(access, state), needs_review=bool(state.reasons),
                   reasons=state.reasons, open_report_count=state.open_count,
                   runtime=G.runtime_data(guide), actions=actions)
        # Only staff get warning words. The page itself stays in the library.
        if A.may_see_guide_warning(access, state.item):
            row["possible_secrets"] = G.possible_secrets(state.item.body)
        rows.append(row)
    await _support_read(db, access, user, team, "kit guides",
                        lambda a: A.may_see_equipment(a) and all(A.may_read_kit_guide(a, s.item) for s in states))
    return dict(items=rows, actions=dict(link=A.may_link_kit_guide(access, kit), write=A.may_write_kit_guide(access, kit)))


async def save_link(db, user, kit, item):
    guide = await G.link(db, kit, item)
    action = "asset.guide_linked"
    history(db, user, action, kit, item)
    await db.commit()
    return dict(id=guide.id, item_id=item.id, version=guide.version)


@router.post(GUIDES, status_code=201)
async def link(team_id: int, kit_id: int, data: S.KitGuideLink, db: Db, user: Viewer):
    """Link a readable page or file from this team's library."""
    team, access, kit = await context(db, team_id, kit_id, user, write=True)
    item = await _readable_item(db, team, access, data.item_id)
    allow(A.may_link_kit_guide(access, kit, item))
    return await save_link(db, user, kit, item)


@router.post(GUIDES + "/write", status_code=201)
async def write(team_id: int, kit_id: int, data: S.KitGuideDraft, db: Db, user: Viewer):
    """Create a procedure draft, its first library revision and its kit link together."""
    team, access, kit = await context(db, team_id, kit_id, user, write=True)
    allow(A.may_write_kit_guide(access, kit))
    draft = S.TeamLibraryItemCreate(title=data.title, kind="page", category="procedure", body=G.OUTLINE,
                                    status="draft", visibility="members")
    item = await create_library_item(db, team, access, user, draft)
    return await save_link(db, user, kit, item)


@router.delete(GUIDE)
async def unlink(team_id: int, kit_id: int, guide_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Detach the library item without changing its body, revisions or files."""
    kit, guide, item = await editable(db, team_id, kit_id, guide_id, user, data.version)
    guide.item_id = None
    action = "asset.guide_unlinked"
    history(db, user, action, kit, item)
    await db.commit()
    return dict(id=guide_id)


@router.post(GUIDE + "/review")
async def review(team_id: int, kit_id: int, guide_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Record today's kit review against the present manifest."""
    kit, guide, item = await editable(db, team_id, kit_id, guide_id, user, data.version)
    guide.reviewed_by_id = user.id
    guide.reviewed_on = await maintenance.team_day(db, team_id)
    guide.contents = json.dumps(G.snapshot(await assets.team_assets(db, team_id), kit))
    action = "asset.guide_reviewed"
    history(db, user, action, kit, item)
    await db.commit()
    return dict(version=guide.version, reviewed_on=guide.reviewed_on)


@router.put(GUIDE + "/runtime")
async def set_runtime(team_id: int, kit_id: int, guide_id: int, data: S.KitGuideRuntime, db: Db, user: Viewer):
    """Replace or clear measured hours, test date and conditions."""
    _, guide, _ = await editable(db, team_id, kit_id, guide_id, user, data.version)
    if data.measured_on and data.measured_on > await maintenance.team_day(db, team_id):
        raise HTTPException(422, "The runtime measurement date is in the future.")
    guide.runtime = data.model_dump_json(exclude={"version"}, exclude_none=True)
    await db.commit()
    return dict(version=guide.version, runtime=G.runtime_data(guide))


@router.get(REPORTS)
async def reports(team_id: int, kit_id: int, guide_id: int, db: Db, user: Viewer):
    """Read problems and resolution notes for a visible guide."""
    team, access, kit = await context(db, team_id, kit_id, user)
    guide, item = await G.guide_for(db, kit, guide_id, access)
    query = select(TeamKitGuideReport).where(TeamKitGuideReport.guide_id == guide.id).order_by(TeamKitGuideReport.id.desc())
    # Account ids open the public profile, so they go where names do.
    people = A.may_see_library_people(access)
    rows = [dict(id=r.id, problem=r.problem, reported_at=r.reported_at,
                 reported_by_id=r.reported_by_id if people else None,
                 resolution=r.resolution, resolved_at=r.resolved_at,
                 resolved_by_id=r.resolved_by_id if people else None,
                 actions=dict(resolve=A.may_resolve_kit_guide(access, kit, item, r))) for r in await db.scalars(query)]
    await _support_read(db, access, user, team, "kit guide reports", lambda a: A.may_read_kit_guide(a, item))
    return rows


@router.post(REPORTS, status_code=201)
async def report(team_id: int, kit_id: int, guide_id: int, data: S.KitGuideProblem, db: Db, user: Viewer):
    """Record a teammate's discrepancy for this kit and guide."""
    _, access, kit = await context(db, team_id, kit_id, user, write=True)
    guide, item = await G.guide_for(db, kit, guide_id, access)
    allow(A.may_report_kit_guide(access, kit, item))
    row = TeamKitGuideReport(guide_id=guide.id, reported_by_id=user.id, reported_at=now(), problem=data.problem)
    db.add(row)
    action = "asset.guide_report_added"
    history(db, user, action, kit, item)
    await db.commit()
    return dict(id=row.id)


@router.post(REPORTS + "/{report_id}/resolve")
async def resolve(team_id: int, kit_id: int, guide_id: int, report_id: int, data: S.KitGuideResolution, db: Db, user: Viewer):
    """Resolve one open report with the staff member's note."""
    _, access, kit = await context(db, team_id, kit_id, user, write=True)
    guide, item = await G.guide_for(db, kit, guide_id, access)
    row = await db.get(TeamKitGuideReport, report_id)
    if row is None or row.guide_id != guide.id:
        raise HTTPException(404, "Problem report not found.")
    allow(A.may_resolve_kit_guide(access, kit, item, row))
    row.resolved_at = now()
    row.resolved_by_id = user.id
    row.resolution = data.resolution
    action = "asset.guide_report_resolved"
    history(db, user, action, kit, item)
    await db.commit()
    return dict(id=row.id, resolved_at=row.resolved_at)


@router.get(GUIDE + "/print")
async def print_guide(team_id: int, kit_id: int, guide_id: int, db: Db, user: Viewer):
    """Return the current printable revision, kit contents and runtime."""
    team, access, kit = await context(db, team_id, kit_id, user)
    states = await G.states(db, team_id, access, kit=kit, guide_id=guide_id)
    if not states:
        raise HTTPException(404, "Guide not found.")
    state = states[0]
    result = await G.print_data(db, kit, state, access)
    await _support_read(db, access, user, team, "kit guide print", lambda a: A.may_read_kit_guide(a, state.item))
    return result
