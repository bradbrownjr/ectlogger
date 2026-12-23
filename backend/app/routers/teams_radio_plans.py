"""A team's radio plans (app/teams/radio_plans.py; TEAM-ACTIVATION-CALLOUTS.md 5.14).

Adopted plans are read through access.may_see_radio_plans; drafts, earlier
versions and archived plans only through access.may_see_radio_plan_drafts.
Every write goes through access.may_edit_radio_plans under the team's write
lock and takes the version of the draft or plan it changes (409 when someone
else changed it first).

Nobody outside the team learns whether a plan exists: the access check comes
before any plan is looked up, a plan the viewer may not read answers 404 as a
missing one does, and the net form's list is empty for them rather than
refused.

History rows name the plan and its version number, never what it says.
"""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response

from app import schemas as S
from app.models import TeamRadioPlan, TeamRadioPlanVersion
from app.routers.frequencies import frequency_responses
from app.routers.teams_core import Db, Viewer, _load_team, _team_for
from app.teams import access as A
from app.teams import radio_plans as R
from app.teams.history import record_team_history
from app.teams.members import check_version

router = APIRouter()

PLAN_NOT_FOUND = "Radio plan not found."
ARCHIVED = "This plan is archived. Restore it before changing it."
NO_DRAFT = "This plan has no draft. Reload to see the current plan."


# ========== LOADING ==========

async def _plan(db, team_id, plan_id) -> R.Plan:
    plans = await R.load_plans(db, team_id, plan_id)
    if not plans:
        raise HTTPException(404, PLAN_NOT_FOUND)
    return plans[0]


async def _editable(db, team_id, plan_id, user, *, archived=False):
    team, access = await _team_for(db, team_id, user, A.may_edit_radio_plans, write=True)
    plan = await _plan(db, team.id, plan_id)
    if plan.row.archived_at is not None and not archived:
        raise HTTPException(400, ARCHIVED)
    return team, access, plan


def _readable(access, plan: R.Plan) -> bool:
    return A.may_see_radio_plan_drafts(access) or (plan.adopted is not None and plan.row.archived_at is None)


async def _responses(db, access, plans) -> list[S.RadioPlanResponse]:
    staff = A.may_see_radio_plan_drafts(access)
    shared = await R.shared_frequencies(db, [e for p in plans for entries in p.entries.values() for e in entries])

    def version(plan, row):
        return R.version_response(row, plan.entries.get(row.id, []), shared, team_timezone=access.team_timezone,
                                  people=A.may_see_directory(access)) if row is not None else None

    return [S.RadioPlanResponse(
        id=plan.row.id, archived=plan.row.archived_at is not None, version=plan.row.version,
        adopted=version(plan, plan.adopted),
        draft=version(plan, plan.draft) if staff else None,
        earlier=[S.RadioPlanVersionSummary(id=v.id, number=v.number, name=v.name, approved_by=v.approved_by,
                                           adopted_at=v.adopted_at) for v in plan.earlier] if staff else [],
    ) for plan in plans]


async def _saved(db, team, access, plan_id) -> S.RadioPlanResponse:
    """The plan as it stands after a change. Read again, since the rows were rewritten."""
    await db.commit()
    return (await _responses(db, access, [await _plan(db, team.id, plan_id)]))[0]


def _about(plan_id, version: TeamRadioPlanVersion) -> dict:
    """Team history details: which plan and version, never what it says."""
    return {"plan_id": plan_id, "name": version.name, "number": version.number}


# ========== READS ==========

@router.get("/{team_id}/radio-plans", response_model=S.RadioPlanList)
async def list_radio_plans(team_id: int, db: Db, user: Viewer, include_archived: Annotated[bool, Query()] = False):
    """The team's plans by name. Teammates get the adopted version of each;
    staff also get drafts, earlier versions and, with include_archived, the
    archived plans after the others."""
    team, access = await _team_for(db, team_id, user, A.may_see_radio_plans)
    staff = A.may_see_radio_plan_drafts(access)
    plans = [p for p in await R.load_plans(db, team.id) if _readable(access, p)
             and (p.row.archived_at is None or include_archived)]
    plans.sort(key=lambda p: p.row.archived_at is not None)
    response = S.RadioPlanList(plans=await _responses(db, access, plans), may_edit=A.may_edit_radio_plans(access),
                               timezone=access.team_timezone,
                               archived_count=await R.archived_count(db, team.id) if staff else 0)
    if A.note_support_read(db, access, user, team, "radio plans", rule=A.may_see_radio_plans):
        await db.commit()
    return response


@router.get("/{team_id}/radio-plans/channels", response_model=S.RadioPlanNetChannels)
async def radio_plan_channels(team_id: int, db: Db, user: Viewer, net_id: int | None = None,
                              template_id: int | None = None):
    """The channels to list first in a net's or schedule's frequency list:
    the adopted plans' shared frequencies, primary first, each with the
    plans that use it and the role. net_id / template_id name the form
    asking, as for GET /frequencies.

    Anyone else, and any team that has none, gets an empty list: a net
    manager outside the team sees the ordinary list and is not told more."""
    team = await _load_team(db, team_id)
    if team is None or not A.may_use_radio_plan_channels(await A.load_team_access(db, team, user)):
        return S.RadioPlanNetChannels()
    channels = await R.net_channels(db, team.id)
    if not channels:
        return S.RadioPlanNetChannels()
    rows = await frequency_responses(db, user, [frequency for frequency, _, _ in channels], net_id, template_id)
    return S.RadioPlanNetChannels(team=team.name, channels=[
        S.RadioPlanNetChannel(frequency=row, changed=changed,
                              uses=[S.RadioPlanChannelUse(plan=plan, role=role) for plan, role in uses])
        for row, (_, uses, changed) in zip(rows, channels)])


@router.get("/{team_id}/radio-plans/{plan_id}", response_model=S.RadioPlanResponse)
async def get_radio_plan(team_id: int, plan_id: int, db: Db, user: Viewer):
    """One plan. 404 for a teammate when only a draft exists, or it is archived."""
    team, access = await _team_for(db, team_id, user, A.may_see_radio_plans)
    plan = await _plan(db, team.id, plan_id)
    if not _readable(access, plan):
        raise HTTPException(404, PLAN_NOT_FOUND)
    response = (await _responses(db, access, [plan]))[0]
    if A.note_support_read(db, access, user, team, "radio plans", rule=A.may_see_radio_plans):
        await db.commit()
    return response


@router.get("/{team_id}/radio-plans/{plan_id}/versions/{version_id}", response_model=S.RadioPlanVersionResponse)
async def get_radio_plan_version(team_id: int, plan_id: int, version_id: int, db: Db, user: Viewer):
    """An earlier version, as it was adopted. Staff only."""
    team, access = await _team_for(db, team_id, user, A.may_see_radio_plan_drafts)
    plan = await _plan(db, team.id, plan_id)
    version = next((v for v in plan.versions if v.id == version_id), None)
    if version is None:
        raise HTTPException(404, PLAN_NOT_FOUND)
    entries = (await R.entries_of(db, [version.id])).get(version.id, [])
    return R.version_response(version, entries, await R.shared_frequencies(db, entries),
                              team_timezone=access.team_timezone, people=A.may_see_directory(access))


# ========== DRAFTS ==========

@router.post("/{team_id}/radio-plans", response_model=S.RadioPlanResponse, status_code=201)
async def add_radio_plan(team_id: int, data: S.RadioPlanContent, db: Db, user: Viewer):
    """Start a plan. It is a draft until someone adopts it."""
    team, access = await _team_for(db, team_id, user, A.may_edit_radio_plans, write=True)
    row = TeamRadioPlan(team_id=team.id, created_at=R.now(), created_by_id=user.id, version=1)
    db.add(row)
    await db.flush()
    draft = await R.write_draft(db, R.Plan(row), data, user)
    record_team_history(db, team.id, "radio_plan.draft_saved", user, details=_about(row.id, draft))
    return await _saved(db, team, access, row.id)


@router.put("/{team_id}/radio-plans/{plan_id}/draft", response_model=S.RadioPlanResponse)
async def save_radio_plan_draft(team_id: int, plan_id: int, data: S.RadioPlanDraftSave, db: Db, user: Viewer):
    """Save the whole draft at its version. A null version starts a draft
    beside the adopted plan, which stays in force; 409 when someone else has
    started one."""
    team, access, plan = await _editable(db, team_id, plan_id, user)
    if plan.draft is None:
        # The draft this page was editing has been adopted or discarded.
        if data.version is not None:
            raise HTTPException(409, NO_DRAFT)
    else:
        check_version(plan.draft, data.version)
    draft = await R.write_draft(db, plan, data, user)
    record_team_history(db, team.id, "radio_plan.draft_saved", user, details=_about(plan.row.id, draft))
    return await _saved(db, team, access, plan.row.id)


async def _with_draft(db, team_id, plan_id, user, version):
    team, access, plan = await _editable(db, team_id, plan_id, user)
    if plan.draft is None:
        raise HTTPException(409, NO_DRAFT)
    check_version(plan.draft, version)
    return team, access, plan


@router.post("/{team_id}/radio-plans/{plan_id}/adopt", response_model=S.RadioPlanResponse)
async def adopt_radio_plan(team_id: int, plan_id: int, data: S.RadioPlanAdopt, db: Db, user: Viewer):
    """Put the draft in force, exactly as saved. approved_by is who agreed to
    it, as typed; it may be left out, and the plan then says it is not
    recorded. The version it replaces stays readable by staff."""
    team, access, plan = await _with_draft(db, team_id, plan_id, user, data.version)
    if not plan.entries.get(plan.draft.id):
        raise HTTPException(400, "Add at least one channel or other method before adopting the plan.")
    adopted = await R.adopt(db, plan, user, approved_by=data.approved_by, team_timezone=access.team_timezone)
    record_team_history(db, team.id, "radio_plan.adopted", user, details=_about(plan.row.id, adopted))
    return await _saved(db, team, access, plan.row.id)


@router.delete("/{team_id}/radio-plans/{plan_id}/draft", response_model=S.RadioPlanResponse | None)
async def discard_radio_plan_draft(team_id: int, plan_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Delete the draft. The adopted version is untouched; a plan that was
    never adopted goes with its draft (204)."""
    team, access, plan = await _with_draft(db, team_id, plan_id, user, data.version)
    plan_id = plan.row.id
    record_team_history(db, team.id, "radio_plan.draft_discarded", user, details=_about(plan_id, plan.draft))
    if await R.discard_draft(db, plan):
        await db.commit()
        return Response(status_code=204)
    return await _saved(db, team, access, plan_id)


# ========== ARCHIVE AND RESTORE ==========

async def _set_archived(db, team_id, plan_id, user, version, archive: bool):
    team, access, plan = await _editable(db, team_id, plan_id, user, archived=True)
    check_version(plan.row, version)
    if (plan.row.archived_at is not None) != archive:
        plan.row.archived_at, plan.row.archived_by_id = (R.now(), user.id) if archive else (None, None)
        plan.row.version += 1
        record_team_history(db, team.id, "radio_plan.archived" if archive else "radio_plan.restored", user,
                            details=_about(plan.row.id, plan.adopted or plan.draft))
    return await _saved(db, team, access, plan.row.id)


@router.post("/{team_id}/radio-plans/{plan_id}/archive", response_model=S.RadioPlanResponse)
async def archive_radio_plan(team_id: int, plan_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Take a plan out of use. Members no longer see it and nets no longer list its channels."""
    return await _set_archived(db, team_id, plan_id, user, data.version, True)


@router.post("/{team_id}/radio-plans/{plan_id}/restore", response_model=S.RadioPlanResponse)
async def restore_radio_plan(team_id: int, plan_id: int, data: S.TeamVersion, db: Db, user: Viewer):
    """Bring an archived plan back, with the version that was in force."""
    return await _set_archived(db, team_id, plan_id, user, data.version, False)
