"""Team callouts by phone and radio (app/teams/callouts.py;
TEAM-ACTIVATION-CALLOUTS.md 5.14, 5.15).

Who may do what is access.py "CALLOUTS". The access check comes before any
callout is looked up, and one the viewer may not read answers 404 as a missing
one does. Writes take the team's write lock. A change to the callout takes its
version, and an answer or a call takes the revision the person was reading
(409 when a newer one exists).

Team history names the callout and its revision, never what it asked, an
answer or a note. An attempt or answer adds no history row: those tables are
append only and name who recorded each row. Opening, changing or closing one
emails the people on it afterward (teams/callout_emails.py), and texts them when
whoever saved it ticked Also text people (teams/callout_texts.py).
"""
from fastapi import APIRouter, BackgroundTasks, HTTPException, Response

from app import schemas as S
from app.models import Team, TeamCallout, TeamCalloutRecipient
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A
from app.teams import callouts as C
from app.teams.callout_emails import carry, schedule_callout_emails
from app.teams import callout_texts as T
from app.teams import county_leaders
from app.teams import service_requests as R
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import account_label

router = APIRouter()

NOT_FOUND = "Deployment not found."
CLOSED = "This deployment is closed. Reopen it to change it."
ALL_TEXTED = ("Nothing was sent. A version is texted to each person once, and this one was already tried. "
              "Call anyone who hasn't answered.")
STALE = "Someone else changed this. Reload to see their change."


# ========== LOADING ==========

async def _callout(db, access, callout_id) -> C.Callout:
    found = await C.load_callouts(db, access.team_id, callout_id)
    if not found or C.visible_revision(access, found[0]) is None:
        raise HTTPException(404, NOT_FOUND)
    return found[0]


async def _shown(db, access, callout, section=None) -> S.CalloutResponse:
    request = await R.request_response(db, await R.load_request(db, callout_id=callout.row.id))
    return await C.callout_response(db, access, callout, request, section=section)


async def _response(db, access, callout_id) -> S.CalloutResponse:
    return await _shown(db, access, await _callout(db, access, callout_id))


async def _addressed(db, team_id, callout_id, user, *, write=False):
    """(access, callout, section name) for somebody reading one that names them:
    a member, staff, or a county's leader named by the section's (then with the
    section's name, and access to this deployment only). Anyone else gets the
    answer they always got."""
    try:
        _, access = await _team_for(db, team_id, user, A.may_see_callouts, write=write)
        return access, await _callout(db, access, callout_id), None
    except HTTPException:
        found = await county_leaders.addressed(db, user.id, callout_id=callout_id) if user is not None else []
        if not found or found[0][0].team_id != team_id:
            raise
    # The one they were named on most lately, if they lead two counties.
    team = await db.get(Team, team_id)
    base, best = await A.load_team_access(db, team, None), None
    callout = (await C.load_callouts(db, team_id, callout_id))[0]
    for _, member in found:
        shown = callout.last_naming(member.id)
        if best is None or shown.number > best[0]:
            best = (shown.number, member)
    return county_leaders.as_named(base, best[1]), callout, team.name


async def _saved(db, access, callout_id) -> S.CalloutResponse:
    await db.commit()
    return await _response(db, access, callout_id)


async def _theirs_to_change(db, access, callout_id):
    """(the callout, everyone on it), or 403 when somebody on it isn't this person's to call."""
    callout = await _callout(db, access, callout_id)
    people = await C.load_people(db, access, {r.membership_id for r in callout.audience})
    if not A.may_change_callout(access, [person.target for person in people.values()]):
        raise HTTPException(403, "This deployment includes people outside the units you manage.")
    return callout, list(people.values())


async def _changing(db, team_id, callout_id, user, version, *, closed_too=False):
    """For someone who may change the callout: every person on it is theirs."""
    team, access = await _team_for(db, team_id, user, A.may_open_callouts, write=True)
    callout, _ = await _theirs_to_change(db, access, callout_id)
    if callout.row.closed_at is not None and not closed_too:
        raise HTTPException(400, CLOSED)
    if version is not None:
        check_version(callout.row, version)
    return team, access, callout


def _about(callout_row, revision, **extra) -> dict:
    """History details: which callout and revision, never what it asked."""
    return {"callout_id": callout_row.id, "name": revision.title, "number": revision.number,
            "exercise": callout_row.exercise, **extra}


# ========== READS ==========

@router.get("/{team_id}/callouts", response_model=S.CalloutList)
async def list_callouts(team_id: int, db: Db, user: Viewer):
    """Callouts, open ones first. Staff get all of them with counts; a member
    gets the ones that name them, with their own latest answer."""
    _, access = await _team_for(db, team_id, user, A.may_see_callouts)
    return await C.list_response(db, access)


@router.get("/{team_id}/callouts/options", response_model=S.CalloutOptions)
async def callout_options(team_id: int, db: Db, user: Viewer):
    """What the callout form offers: the people and units this person may call,
    how many records are left out and why, adopted radio plans, activities and
    the team's nets."""
    _, access = await _team_for(db, team_id, user, A.may_open_callouts)
    return await C.options_response(db, access)


@router.get("/{team_id}/callouts/{callout_id}", response_model=S.CalloutResponse)
async def get_callout(team_id: int, callout_id: int, db: Db, user: Viewer):
    """One callout. Staff also get everyone on it with attempts, answers and
    the phone numbers they may see. A member gets what was asked and their own
    answers; one since taken off it gets the last version that named them."""
    access, callout, section = await _addressed(db, team_id, callout_id, user)
    return await _shown(db, access, callout, section)


# ========== OPEN AND REVISE ==========

async def _tell(db, background, team, access, callout_id, revision, member_ids, *, also_text):
    """Email people once the response has gone out, and text them too when asked."""
    if also_text:
        await T.queue(db, team, access, callout_id, revision, member_ids)
        T.schedule_callout_texts(background, db, callout_id)
    else:
        schedule_callout_emails(background, db, callout_id)


@router.post("/{team_id}/callouts/text-preview", response_model=S.CalloutTextPreview)
async def preview_callout_text(team_id: int, data: S.CalloutTextPreviewInput, db: Db, user: Viewer):
    """The text that saving this would send, to how many, who gets none and
    why, and about what it costs. Sends and saves nothing. With no audience,
    the people already on the callout named."""
    team, access = await _team_for(db, team_id, user, A.may_open_callouts)
    if not await T.offered(db, access):
        raise HTTPException(409, T.CANT)
    exercise, people, adding_to = data.exercise, [], None
    if data.callout_id is not None:
        callout, on_it = await _theirs_to_change(db, access, data.callout_id)
        exercise, people = callout.row.exercise, [p for p in on_it if p.on_team]
        adding_to = callout.current.number if data.adding else None
    if data.audience is not None:
        _, people = await C.resolve_audience(db, access, data.audience)
    return await T.preview(db, team, access.team_timezone, sorted(people, key=lambda p: p.order), exercise=exercise,
                           stage=data.stage, title=data.title, answer_by=data.answer_by, callout_id=data.callout_id,
                           adding_to=adding_to)


@router.post("/{team_id}/callouts", response_model=S.CalloutResponse, status_code=201)
async def open_callout(team_id: int, data: S.CalloutOpen, db: Db, user: Viewer, background: BackgroundTasks):
    """Open a callout. The people are worked out now and stay as they are
    until someone changes them, and those with an account are emailed."""
    team, access = await _team_for(db, team_id, user, A.may_open_callouts, write=True)
    units, people = await C.resolve_audience(db, access, data.audience)
    await C.check_radio_plan(db, team.id, data.radio_plan_version_id)
    row = TeamCallout(team_id=team.id, exercise=data.exercise, opened_at=C.now(), opened_by_id=user.id,
                      opened_by_label=account_label(user), version=1)
    await C.check_links(db, row, data.activity_id, data.net_id)
    db.add(row)
    await db.flush()
    revision = await C.add_revision(db, row, 1, data, user, kind=data.audience.kind, units=units,
                                    recipients=[dict(membership_id=p.member.id) for p in people])
    record_team_history(db, team.id, "callout.opened", user,
                        details=_about(row, revision, stage=revision.stage, people=len(people)))
    if data.request is not None:
        await R.save_request(db, team.id, data.request, user, callout_id=row.id)
    await _tell(db, background, team, access, row.id, revision, {p.member.id for p in people}, also_text=data.also_text)
    return await _saved(db, access, row.id)


@router.post("/{team_id}/callouts/{callout_id}/revisions", response_model=S.CalloutResponse)
async def revise_callout(team_id: int, callout_id: int, data: S.CalloutRevise, db: Db, user: Viewer,
                         background: BackgroundTasks):
    """Replace what the callout says or who it goes to. The earlier version
    stays readable. Send every field; a null audience keeps the people already
    on it. Stage "closed" closes the callout, and any other stage reopens a
    closed one. Sending what it already says adds no version."""
    team, access, callout = await _changing(db, team_id, callout_id, user, data.version, closed_too=True)
    row, current = callout.row, callout.current
    was_closed = row.closed_at is not None
    if was_closed and data.stage == "closed":
        raise HTTPException(400, CLOSED)
    await C.check_radio_plan(db, team.id, data.radio_plan_version_id, kept=current.radio_plan_version_id)
    kind, units, recipients = current.audience_kind, current.audience_units, C.carried(callout)
    if data.audience is not None:
        named, people = await C.resolve_audience(db, access, data.audience)
        if ((data.audience.kind, named, {p.member.id for p in people})
                != (kind, units, {r["membership_id"] for r in recipients})):
            kind, units, recipients = data.audience.kind, named, [dict(membership_id=p.member.id) for p in people]
    unchanged = kind == current.audience_kind and units == current.audience_units and (
        {r["membership_id"] for r in recipients} == {r.membership_id for r in callout.audience})
    if unchanged and C.same_content(current, data):
        if data.also_text:  # it said this already, and now goes by text to whoever hasn't had it
            wanted = {r["membership_id"] for r in recipients}
            if not await T.queue(db, team, access, callout_id, current, wanted):
                raise HTTPException(409, ALL_TEXTED)
            T.schedule_callout_texts(background, db, callout_id, emails=False)
        return await _saved(db, access, callout_id)
    asks = C.asks_again(callout, data)
    revision = await C.add_revision(db, row, current.number + 1, data, user, kind=kind, units=units,
                                    recipients=carry(callout, recipients, data.stage, asks), asks_again=asks)
    row.closed_at = C.now() if data.stage == "closed" else None
    row.version += 1
    details = _about(row, revision, stage=revision.stage, people=len(recipients))
    if data.stage == "closed":
        record_team_history(db, team.id, "callout.closed", user, details=details)
    elif was_closed:
        record_team_history(db, team.id, "callout.reopened", user, details=details)
    else:
        record_team_history(db, team.id, "callout.revised", user, details=details)
    await _tell(db, background, team, access, callout_id, revision, {r["membership_id"] for r in recipients},
                also_text=data.also_text)
    return await _saved(db, access, callout_id)


@router.post("/{team_id}/callouts/{callout_id}/people", response_model=S.CalloutResponse)
async def add_callout_people(team_id: int, callout_id: int, data: S.CalloutAddPeople, db: Db, user: Viewer,
                             background: BackgroundTasks):
    """Add people to the version in force, marked with who added them and when."""
    team, access, callout = await _changing(db, team_id, callout_id, user, data.version)
    wanted = [mid for mid in dict.fromkeys(data.membership_ids) if not callout.includes(mid)]
    people = await C.load_people(db, access, wanted)
    # County leaders come from the group, never one at a time by id.
    if any(mid not in people or not people[mid].on_team or people[mid].county for mid in wanted):
        raise HTTPException(422, "Choose people who are on the team.")
    if not A.may_change_callout(access, [person.target for person in people.values()]):
        raise HTTPException(403, "Choose units or people you manage.")
    if wanted:
        for mid in wanted:
            db.add(TeamCalloutRecipient(revision_id=callout.current.id, membership_id=mid, added_at=C.now(),
                                        added_by_id=user.id, added_by_label=account_label(user)))
            record_team_history(db, team.id, "callout.person_added", user, people[mid].member,
                                details=_about(callout.row, callout.current))
        callout.row.version += 1
        await _tell(db, background, team, access, callout_id, callout.current, wanted, also_text=data.also_text)
    return await _saved(db, access, callout_id)


@router.put("/{team_id}/callouts/{callout_id}/links", response_model=S.CalloutResponse)
async def link_callout(team_id: int, callout_id: int, data: S.CalloutLinks, db: Db, user: Viewer):
    """Say which activity and net go with it, null for none. Neither of them
    changes, now or later, and no one is tagged or checked in."""
    team, access, callout = await _changing(db, team_id, callout_id, user, data.version, closed_too=True)
    row = callout.row
    before = (row.board_id, row.net_id)
    await C.check_links(db, row, data.activity_id, data.net_id)
    if (row.board_id, row.net_id) != before:
        row.version += 1
        record_team_history(db, team.id, "callout.linked", user, details=_about(row, callout.current))
    return await _saved(db, access, callout_id)


@router.put("/{team_id}/callouts/{callout_id}/request", response_model=S.CalloutResponse)
async def record_callout_request(team_id: int, callout_id: int, data: S.ServiceRequestFields, db: Db, user: Viewer):
    """Record who asked for the team and who authorized it, at the record's own
    version. Allowed after the callout closes."""
    team, access, callout = await _changing(db, team_id, callout_id, user, None, closed_too=True)
    if await R.save_request(db, team.id, data, user, callout_id=callout_id):
        record_team_history(db, team.id, "callout.request_recorded", user,
                            details=_about(callout.row, callout.current))
    return await _saved(db, access, callout_id)


@router.post("/{team_id}/callouts/{callout_id}/printed", status_code=204)
async def callout_printed(team_id: int, callout_id: int, db: Db, user: Viewer):
    """Write down that the call list was printed, since it carries the phone
    numbers this person may see. The app makes the page from what it has."""
    team, access = await _team_for(db, team_id, user, A.may_read_every_callout, write=True)
    callout = await _callout(db, access, callout_id)
    record_team_history(db, team.id, "callout.list_printed", user,
                        details=_about(callout.row, callout.current, people=len(callout.audience)))
    await db.commit()
    return Response(status_code=204)


# ========== CALLS AND ANSWERS ==========

def _still_reading(callout, revision):
    if callout.row.closed_at is not None:
        raise HTTPException(400, "This deployment is closed.")
    if revision != callout.current.number:
        raise HTTPException(409, STALE)


async def _recording(db, team_id, callout_id, membership_id, user, revision):
    team, access = await _team_for(db, team_id, user, A.may_open_callouts, write=True)
    callout = await _callout(db, access, callout_id)
    person = (await C.load_people(db, access, {membership_id})).get(membership_id)
    if person is None or not callout.includes(membership_id):
        raise HTTPException(404, "This person is not on the deployment.")
    if not person.on_team:
        raise HTTPException(400, "This person has left the team.")
    if not A.may_record_for_callout(access, person.target):
        raise HTTPException(403, "You do not have permission for this member action.")
    _still_reading(callout, revision)
    return access, callout


@router.post("/{team_id}/callouts/{callout_id}/people/{membership_id}/attempts", response_model=S.CalloutResponse)
async def record_attempt(team_id: int, callout_id: int, membership_id: int, data: S.CalloutAttemptCreate, db: Db,
                         user: Viewer):
    """One try at reaching someone, with what they answered if they did. The
    two are stored apart: being reached is not an answer."""
    access, callout = await _recording(db, team_id, callout_id, membership_id, user, data.revision)
    at = C.happened(data.at)
    C.add_attempt(db, callout, membership_id, data, at, user)
    if data.answer is not None:
        C.add_answer(db, callout, membership_id, data.answer, data.channel, at, user)
    return await _saved(db, access, callout_id)


@router.post("/{team_id}/callouts/{callout_id}/people/{membership_id}/answers", response_model=S.CalloutResponse)
async def record_answer(team_id: int, callout_id: int, membership_id: int, data: S.CalloutStaffAnswer, db: Db,
                        user: Viewer):
    """An answer with no new call, such as a correction or one heard on a net.
    The earlier answers stay."""
    access, callout = await _recording(db, team_id, callout_id, membership_id, user, data.revision)
    C.add_answer(db, callout, membership_id, data, data.channel, C.happened(data.at), user)
    return await _saved(db, access, callout_id)


@router.post("/{team_id}/callouts/{callout_id}/answer", response_model=S.CalloutResponse)
async def answer_callout(team_id: int, callout_id: int, data: S.CalloutOwnAnswer, db: Db, user: Viewer):
    """The signed-in member's own answer. It assigns nobody and tags nobody in."""
    access, callout, section = await _addressed(db, team_id, callout_id, user, write=True)
    if not callout.includes(access.membership_id) or not A.may_answer_callout(
            access, A.MemberTarget(access.membership_id, access.stage)):
        raise HTTPException(403, "You are not on this deployment.")
    _still_reading(callout, data.revision)
    C.add_answer(db, callout, access.membership_id, data, "app", C.now(), user)
    if section is None:
        return await _saved(db, access, callout_id)
    await db.commit()
    return await _shown(db, access, (await C.load_callouts(db, team_id, callout_id))[0], section)
