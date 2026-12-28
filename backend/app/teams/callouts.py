"""Team callouts by phone and radio (TEAM-ACTIVATION-CALLOUTS.md 5.14, 5.15).

A call list and a record. People with an account are also emailed
(callout_emails.py), and texted when whoever saves it says so
(callout_texts.py). Neither is ever counted as reaching them.

"Reaching someone is not the same as them answering, answering is not the same
as being available, being available is not the same as being assigned, and none
of those is deployment authority." So each fact is stored and counted by
itself: an attempt (TeamCalloutAttempt) is not an answer (TeamCalloutAnswer),
an answer is not an assignment, and who authorized the response is what
somebody told the team (service_requests.py). No answer reads "No answer yet".

- What people were asked is a revision, never written again. A change adds the
  next one with its own copy of the people; the highest number is in force.
- The people are worked out once, when a revision is made with a new audience:
  teammates only. A revision that keeps the audience copies the rows, late
  additions included. Joining the team or a unit afterward adds nobody.
- A revision asks people again when its stage, instructions or end time is new,
  or it reopens the callout (asks_again). Any other change, closing included,
  leaves the answers given standing and puts nobody back on the call list.
- Someone who leaves the team keeps their place and their answers, is counted
  apart, and is on no call list.
- An activity or a net on a callout is a pointer. Nothing here reads or writes
  a tag, a check-in, an assignment or either one's status, and neither side
  opens or closes the other.
- Notes are encrypted and stay out of the team history, the activity log and a
  member's own download.

Who may do what is access.py; routers/teams_callouts.py is the only writer.
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Dict, List, NamedTuple, Optional

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import defer, load_only

from app import schemas as S
from app.models import (
    Net, Team, TeamCallout, TeamCalloutAnswer, TeamCalloutAttempt, TeamCalloutRecipient, TeamCalloutRevision,
    TeamMemberProfile, TeamMembership, TeamRadioPlan, TeamRadioPlanVersion, TeamTagBoard, TeamUnit,
    TeamUnitAssignment, User,
)
from app.teams import access as A
from app.teams import callout_texts, county_leaders
from app.teams.agencies import now
from app.teams.constants import TEAMMATE_STAGES
from app.teams.maintenance import local_day
from app.teams.members import member_target
from app.teams.people import account_label, display_callsign, display_name

# ========== FIXED LISTS ==========
# Stored values; frontend/src/utils/callouts.ts holds what each asks of people.
# 5.14's local vocabulary: Normal; Advisory/Monitor; Standby/Availability
# Requested; Activated/Assignments Issued; Demobilizing; Closed.
STAGES = ("normal", "advisory", "standby", "activated", "demobilizing", "closed")
ANSWERS = ("acknowledged", "available", "unavailable", "needs_call")
CONTENT_FIELDS = ("title", "stage", "program", "instructions", "answer_by", "valid_until", "next_update_at",
                  "radio_plan_version_id")
# A change to one of these needs a new answer from everyone.
ASK_FIELDS = ("stage", "instructions", "valid_until")
# A phone's clock may run a little ahead of the server's.
CLOCK_SLACK = timedelta(minutes=5)


# ========== PEOPLE ==========

class Person(NamedTuple):
    member: TeamMembership
    target: A.MemberTarget
    name: Optional[str]
    callsign: Optional[str]
    profile: Optional[TeamMemberProfile]
    county: Optional[str] = None  # the team they lead, for a county's leader on a section's list

    @property
    def on_team(self) -> bool:
        # A county's leader counts while the section may name them.
        return self.member.stage in TEAMMATE_STAGES and (
            self.target.section_groups is None or A.IDENTITY in self.target.section_groups)

    @property
    def group(self) -> str:
        return member_group(self.member.stage, self.profile)

    @property
    def identity(self) -> dict:
        return {"membership_id": self.member.id, "name": self.name, "callsign": self.callsign, "county": self.county}

    @property
    def order(self):
        return ((self.name or self.callsign or "").casefold(), self.member.id)


async def load_people(db, access, ids=None) -> Dict[int, Person]:
    """The team's roster records and, among ids, any county leaders on a section's list."""
    people = await load_own_people(db, access.team_id, ids, access.team_timezone)
    others = set(ids or ()) - set(people)
    return {**people, **await county_leaders.load_people(db, access.team_id, others)} if others else people


async def load_own_people(db, team_id, ids=None, zone="UTC") -> Dict[int, Person]:
    """Roster records with what the access rules need, in two queries. Only
    the columns a callout uses, so no address or staff note is decrypted."""
    scope = [TeamMembership.team_id == team_id]
    if ids is not None:
        scope.append(TeamMembership.id.in_(ids))
    assignments = defaultdict(list)
    for row in await db.scalars(select(TeamUnitAssignment).where(
            TeamUnitAssignment.membership_id.in_(select(TeamMembership.id).where(*scope)))):
        assignments[row.membership_id].append(row)
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .options(load_only(User.name, User.callsign), load_only(
            TeamMemberProfile.first_name, TeamMemberProfile.last_name, TeamMemberProfile.callsign,
            TeamMemberProfile.phone_cell, TeamMemberProfile.phone_home, TeamMemberProfile.ok_to_call,
            TeamMemberProfile.participation,
            TeamMemberProfile.share_with_team, TeamMemberProfile.share_with_section))
        .where(*scope))
    today = local_day(now(), zone)
    return {member.id: Person(member, member_target(member, profile, assignments[member.id], today),
                              display_name(member, user, profile), display_callsign(member, user, profile), profile)
            for member, user, profile in rows}


async def open_units(db, team_id) -> List[TeamUnit]:
    return (await db.scalars(select(TeamUnit).where(TeamUnit.team_id == team_id, TeamUnit.archived_at.is_(None))
                             .order_by(TeamUnit.level, TeamUnit.sort_order, TeamUnit.name, TeamUnit.id))).all()


def unit_covers(units) -> Dict[int, List[int]]:
    """{unit: itself and every open unit under it}."""
    children = defaultdict(list)
    for unit in units:
        children[unit.parent_id].append(unit.id)
    covers = {}
    for unit in units:
        found, waiting = [], [unit.id]
        while waiting:
            current = waiting.pop()
            if current not in found:
                found.append(current)
                waiting += children[current]
        covers[unit.id] = found
    return covers


MEMBER_GROUPS = {"active": "Active members", "iss": "Independent support stations", "reserve": "Reserve members",
                 "trainee": "Trainees", county_leaders.GROUP: "County leaders"}
HOME = {"home", "remote"}


def member_group(stage, profile):
    """Each teammate is in one group. An independent support station is an
    active or reserve member who takes part only from home or remotely
    (TEAM-ROSTER-DATA-POINTS.md section 2), so a team may notify the people it
    could send out without its home stations, or the other way round."""
    places = set(json.loads(profile.participation)) if profile is not None else set()
    return "iss" if stage in ("active", "reserve") and places and places <= HOME else stage


async def group_members(db, access, people, groups, unit_ids):
    """(what was chosen, {id: person}): teammates in one of the groups or one
    of the units. A unit archived since is left out."""
    known = {unit.id: unit for unit in await open_units(db, access.team_id)}
    covers = unit_covers(known.values())
    wanted = {covered for unit_id in unit_ids if unit_id in known for covered in covers[unit_id]}
    named = [{"group": group, "name": MEMBER_GROUPS[group]} for group in groups]
    named += [{"id": unit_id, "name": known[unit_id].name} for unit_id in unit_ids if unit_id in known]
    chosen = {mid: person for mid, person in people.items() if person.on_team and (
        person.group in groups or person.target.unit_ids & wanted)}
    if county_leaders.GROUP in groups:
        chosen |= (await county_leaders.find(db, access.team_id))[0]
    return named, chosen


async def resolve_audience(db, access, data: S.CalloutAudience):
    """(the groups named, the people): teammates now, and nobody else. Refuses
    an audience outside what this person may call."""
    people = await load_people(db, access)
    team = {mid: person for mid, person in people.items() if person.on_team}
    units = []
    if data.kind == "team":
        if not A.may_call_whole_team(access):
            raise HTTPException(403, "Choose units or people you manage.")
        chosen = team
    elif data.kind == "units":
        known = {unit.id: unit for unit in await open_units(db, access.team_id)}
        if any(unit_id not in known for unit_id in data.unit_ids):
            raise HTTPException(422, "Choose units on this team that are not archived.")
        if data.groups and not A.may_call_whole_team(access):
            raise HTTPException(403, "Choose units or people you manage.")
        if county_leaders.GROUP in data.groups and not A.may_address_county_leaders(access):
            raise HTTPException(422, "Only a section team has county leaders.")
        units, chosen = await group_members(db, access, team, data.groups, data.unit_ids)
    else:
        if any(mid not in team for mid in data.membership_ids):
            raise HTTPException(422, "Choose people who are on the team.")
        chosen = {mid: team[mid] for mid in data.membership_ids}
    if not chosen:
        raise HTTPException(422, "Nobody on the team is in that choice.")
    if not A.may_change_callout(access, [person.target for person in chosen.values()]):
        raise HTTPException(403, "Choose units or people you manage.")
    return units, sorted(chosen.values(), key=lambda person: person.order)


# ========== LOADING ==========

@dataclass
class Callout:
    row: TeamCallout
    revisions: List[TeamCalloutRevision] = field(default_factory=list)  # oldest first
    recipients: Dict[int, List[TeamCalloutRecipient]] = field(default_factory=dict)  # by revision id
    attempts: Dict[int, List[TeamCalloutAttempt]] = field(default_factory=dict)  # by membership, newest first
    answers: Dict[int, List[TeamCalloutAnswer]] = field(default_factory=dict)  # by membership, newest first

    @property
    def current(self) -> TeamCalloutRevision:
        return self.revisions[-1]

    def asked_number(self, shown=None) -> int:
        """The newest revision that asked people to answer, up to the one shown:
        an answer to it or to a later one stands."""
        limit = (shown or self.current).number
        return max(r.number for r in self.revisions if r.asks_again and r.number <= limit)

    @property
    def audience(self) -> List[TeamCalloutRecipient]:
        return self.recipients.get(self.current.id, [])

    def names(self, revision, membership_id) -> bool:
        return any(r.membership_id == membership_id for r in self.recipients.get(revision.id, []))

    def includes(self, membership_id) -> bool:
        return self.names(self.current, membership_id)

    def last_naming(self, membership_id) -> Optional[TeamCalloutRevision]:
        """The newest revision this person was on."""
        return next((r for r in reversed(self.revisions) if self.names(r, membership_id)), None)

    def latest(self, membership_id) -> Optional[TeamCalloutAnswer]:
        return next(iter(self.answers.get(membership_id, [])), None)


async def load_callouts(db, team_id, callout_id=None, *, texts=True) -> List[Callout]:
    """The team's callouts, newest first, in a fixed number of queries.
    texts=False leaves instructions and notes unread, for the list."""
    query = select(TeamCallout).where(TeamCallout.team_id == team_id).order_by(TeamCallout.id.desc())
    if callout_id is not None:
        query = query.where(TeamCallout.id == callout_id)
    found = {row.id: Callout(row) for row in await db.scalars(query)}
    if not found:
        return []

    def without(*columns):
        return [] if texts else [defer(column, raiseload=True) for column in columns]

    by_revision = {}
    for revision in await db.scalars(select(TeamCalloutRevision).where(TeamCalloutRevision.callout_id.in_(found))
                                     .options(*without(TeamCalloutRevision.instructions))
                                     .order_by(TeamCalloutRevision.number)):
        found[revision.callout_id].revisions.append(revision)
        by_revision[revision.id] = found[revision.callout_id]
    for recipient in await db.scalars(select(TeamCalloutRecipient).join(
            TeamCalloutRevision, TeamCalloutRevision.id == TeamCalloutRecipient.revision_id).where(
            TeamCalloutRevision.callout_id.in_(found)).order_by(TeamCalloutRecipient.id)):
        by_revision[recipient.revision_id].recipients.setdefault(recipient.revision_id, []).append(recipient)
    for model, store in ((TeamCalloutAttempt, "attempts"), (TeamCalloutAnswer, "answers")):
        # By when it happened, then by when it was written down: a correction
        # with the same time counts over the row it corrects.
        for row in await db.scalars(select(model).where(model.callout_id.in_(found))
                                    .options(*without(model.note)).order_by(model.at.desc(), model.id.desc())):
            getattr(found[row.callout_id], store).setdefault(row.membership_id, []).append(row)
    return list(found.values())


def visible_revision(access, callout: Callout) -> Optional[TeamCalloutRevision]:
    """The revision this viewer reads as the callout: staff the one in force, a
    member the newest that named them. None: they are not told it exists."""
    if A.may_read_every_callout(access):
        return callout.current
    return callout.last_naming(access.membership_id)


# ========== RESPONSES ==========

def _to_call(callout, membership_id) -> Optional[str]:
    answer = callout.latest(membership_id)
    if answer is None:
        return "no_answer"
    if answer.answer == "needs_call":
        return "asked"
    return "earlier" if answer.revision_number < callout.asked_number() else None


def counts(callout: Callout, people: Dict[int, Person]) -> dict:
    """One fact per number, over the people on the current revision who are
    still on the team. reached reads only attempts and the rest only answers."""
    audience = [r.membership_id for r in callout.audience]
    here = [mid for mid in audience if people[mid].on_team]
    latest = [callout.latest(mid) for mid in here]
    kinds = [answer.answer for answer in latest if answer is not None]
    return {
        "people": len(here), "left_team": len(audience) - len(here),
        "reached": sum(any(a.reached for a in callout.attempts.get(mid, [])) for mid in here),
        "no_answer": len(here) - len(kinds),
        "earlier": sum(answer is not None and answer.revision_number < callout.asked_number() for answer in latest),
        **{kind: kinds.count(kind) for kind in ANSWERS},
    }


OWN_CHANNELS = ("app", "text")  # they answered for themselves


def _answer(row, *, note: bool) -> dict:
    return dict(id=row.id, revision=row.revision_number, answer=row.answer, available_from=row.available_from,
                available_until=row.available_until, note=row.note if note else None, channel=row.channel, at=row.at,
                recorded_at=row.recorded_at, recorded_by=None if row.channel in OWN_CHANNELS else row.recorded_by_label)


def own_answers(callout, membership_id) -> List[dict]:
    """A member's own answers. A note staff typed while recording one is
    staff's, so only the notes the member wrote are included."""
    return [_answer(row, note=row.channel == "app") for row in callout.answers.get(membership_id, [])]


def _person(access, callout, recipient, person: Person, texts, replies) -> dict:
    mid, profile = person.member.id, person.profile
    notes = A.may_see_callout_notes(access, person.target)
    phones = ok_to_call = None
    # A former member is not called, whatever the team still holds.
    if person.on_team and A.may_see_callout_phones(access, person.target):
        phones = [dict(kind=kind, number=number) for kind, number in (
            ("cell", profile and profile.phone_cell), ("home", profile and profile.phone_home)) if number]
        ok_to_call = profile.ok_to_call if profile is not None else None
    return dict(
        **person.identity, left_team=not person.on_team, added_at=recipient.added_at,
        added_by=recipient.added_by_label, emailed_at=recipient.emailed_at, phones=phones, ok_to_call=ok_to_call,
        attempts=[dict(id=row.id, channel=row.channel, reached=row.reached, at=row.at, note=row.note if notes else None,
                       recorded_at=row.recorded_at, recorded_by=row.recorded_by_label)
                  for row in callout.attempts.get(mid, [])],
        answers=[_answer(row, note=notes or (row.channel == "app" and mid == access.membership_id))
                 for row in callout.answers.get(mid, [])],
        text=texts.get(mid),
        # Words that weren't an answer: the time is for every reader, the words for those who read notes.
        replies=[{**reply, "note": reply["note"] if notes else None} for reply in replies.get(mid, [])],
        to_call=_to_call(callout, mid) if person.on_team else None,
        may_record=callout.row.closed_at is None and A.may_record_for_callout(access, person.target),
    )


async def _radio_plans(db, access, version_ids) -> Dict[int, dict]:
    """What to say about the plans a callout names, by version id. A member
    opens a plan's page only while it has an adopted version and is not
    archived, as routers/teams_radio_plans.py decides."""
    version_ids = {v for v in version_ids if v is not None}
    if not version_ids:
        return {}
    versions = (await db.scalars(select(TeamRadioPlanVersion).options(load_only(
        TeamRadioPlanVersion.plan_id, TeamRadioPlanVersion.number, TeamRadioPlanVersion.name)).where(
        TeamRadioPlanVersion.id.in_(version_ids)))).all()
    adopted = {plan_id: (number, archived_at) for plan_id, number, archived_at in await db.execute(
        select(TeamRadioPlan.id, TeamRadioPlanVersion.number, TeamRadioPlan.archived_at)
        .join(TeamRadioPlanVersion, TeamRadioPlanVersion.plan_id == TeamRadioPlan.id)
        .where(TeamRadioPlan.id.in_({v.plan_id for v in versions}), TeamRadioPlanVersion.state == "adopted"))}
    found = {}
    for version in versions:
        number, archived_at = adopted.get(version.plan_id, (None, None))
        found[version.id] = dict(
            plan_id=version.plan_id, version_id=version.id, number=version.number, name=version.name,
            current_number=number if number != version.number else None,
            may_open=A.may_see_radio_plan_drafts(access) or (number is not None and archived_at is None))
    return found


async def linked(db, callout: Callout):
    """The activity and net a callout points to, by name."""
    row, activity, net = callout.row, None, None
    if row.board_id is not None:
        found = (await db.execute(select(TeamTagBoard.id, TeamTagBoard.name, TeamTagBoard.closed_at).where(
            TeamTagBoard.id == row.board_id))).one_or_none()
        activity = found and dict(id=found.id, name=found.name, closed=found.closed_at is not None)
    # A net since moved to another team is no longer this team's to name.
    if row.net_id is not None:
        found = (await db.execute(select(Net.id, Net.name).where(
            Net.id == row.net_id, Net.team_id == row.team_id))).one_or_none()
        net = found and dict(id=found.id, name=found.name)
    return activity, net


def _actions(access, callout, people) -> dict:
    targets = [people[r.membership_id].target for r in callout.audience]
    change = A.may_change_callout(access, targets)
    closed = callout.row.closed_at is not None
    me = A.MemberTarget(access.membership_id, access.stage)
    return dict(change=change and not closed, reopen=change and closed,
                answer=not closed and callout.includes(access.membership_id) and A.may_answer_callout(access, me),
                print=A.may_read_every_callout(access))


async def callout_response(db, access, callout: Callout, request, *, section=None) -> S.CalloutResponse:
    """One callout as this viewer may read it. The caller has checked
    visible_revision. section: its name, for a county's leader who isn't on the
    section's team. The pages it links to aren't theirs to open."""
    staff = A.may_read_every_callout(access)
    shown = visible_revision(access, callout)
    mine = access.membership_id
    everyone = {r.membership_id for rows in callout.recipients.values() for r in rows}
    people = await load_people(db, access, everyone if staff else {mine})
    readable = [r for r in callout.revisions if staff or callout.names(r, mine)]
    plans = await _radio_plans(db, access, [r.radio_plan_version_id for r in readable])
    following = {before.id: after.created_at for before, after in zip(callout.revisions, callout.revisions[1:])}

    def revision(row):
        audience = None
        if staff:
            rows = callout.recipients.get(row.id, [])
            audience = dict(kind=row.audience_kind, unit_ids=[u["id"] for u in row.audience_units if "id" in u],
                            groups=[u["group"] for u in row.audience_units if "group" in u],
                            units=[u["name"] for u in row.audience_units], count=len(rows),
                            people=None if row is callout.current else [
                                p.identity for p in sorted((people[r.membership_id] for r in rows), key=lambda p: p.order)])
        return dict(number=row.number, title=row.title, stage=row.stage, program=row.program,
                    instructions=row.instructions, answer_by=row.answer_by, valid_until=row.valid_until,
                    next_update_at=row.next_update_at, radio_plan=plans.get(row.radio_plan_version_id),
                    created_at=row.created_at, created_by=row.created_by_label, replaced_at=following.get(row.id),
                    audience=audience)

    if section is not None:
        plans = {i: {**plan, "may_open": False} for i, plan in plans.items()}
    activity, net = (None, None) if section is not None else await linked(db, callout)
    row = callout.row
    fields = dict(
        id=row.id, exercise=row.exercise, version=row.version, timezone=access.team_timezone, opened_at=row.opened_at,
        opened_by=row.opened_by_label, closed_at=row.closed_at, revision=revision(shown),
        asked_number=callout.asked_number(shown),
        earlier=[revision(r) for r in reversed(readable) if r is not shown], included=callout.includes(mine),
        my_answers=own_answers(callout, mine), request=request, activity=activity, net=net, section=section)
    if staff:
        fields["actions"] = {**_actions(access, callout, people), "text": await callout_texts.offered(db, access)}
        texts, replies = await callout_texts.for_call_list(db, row.id)
        fields["counts"] = counts(callout, people)
        fields["people"] = [_person(access, callout, r, people[r.membership_id], texts, replies) for r in sorted(
            callout.audience, key=lambda r: people[r.membership_id].order)]
    else:
        # A member no longer on it isn't told what happened to it afterward.
        fields["actions"] = dict(answer=_actions_for_member(access, callout))
        if not fields["included"]:
            fields.update(closed_at=None, request=None, activity=None, net=None)
    return S.CalloutResponse(**fields)


def _actions_for_member(access, callout) -> bool:
    return (callout.row.closed_at is None and callout.includes(access.membership_id)
            and A.may_answer_callout(access, A.MemberTarget(access.membership_id, access.stage)))


async def list_response(db, access) -> S.CalloutList:
    staff = A.may_read_every_callout(access)
    mine = access.membership_id
    callouts = await load_callouts(db, access.team_id, texts=False)
    people = await load_people(db, access, {r.membership_id for c in callouts for r in c.audience}) if staff else {}
    items = [item for callout in callouts if (item := _list_item(access, callout, people if staff else None))]
    # Open ones first; each half stays newest first.
    items.sort(key=lambda item: item.closed_at is not None)
    return S.CalloutList(callouts=items, may_open=A.may_open_callouts(access), sees_all=staff,
                         from_section=await _from_section(db, access), timezone=access.team_timezone)


async def _from_section(db, access):
    """A section's deployments that name this person as a leader of this team."""
    if access.is_section_team or not access.is_teammate:
        return []
    items = []
    for row, member in await county_leaders.addressed(db, access.user_id, county_id=access.team_id):
        team = await db.get(Team, row.team_id)
        callout = (await load_callouts(db, row.team_id, row.id, texts=False))[0]
        item = _list_item(county_leaders.as_named(await A.load_team_access(db, team, None), member), callout, None)
        items.append(S.CalloutFromSection(**item.model_dump(), section=S.TeamIdentity(id=team.id, name=team.name)))
    return sorted(items, key=lambda item: item.closed_at is not None)


def _list_item(access, callout, people):
    """people: for staff, everyone on the callouts listed."""
    staff, mine = people is not None, access.membership_id
    shown = visible_revision(access, callout)
    if shown is None:
        return None
    included = callout.includes(mine)
    latest = callout.latest(mine) if included else None
    return S.CalloutListItem(
        id=callout.row.id, exercise=callout.row.exercise, title=shown.title, stage=shown.stage,
        program=shown.program, number=shown.number, asked_number=callout.asked_number(shown), answer_by=shown.answer_by, valid_until=shown.valid_until,
        opened_at=callout.row.opened_at, closed_at=callout.row.closed_at if staff or included else None,
        included=included, my_answer=_answer(latest, note=False) if latest is not None else None,
        counts=counts(callout, people) if staff else None)


async def options_response(db, access) -> S.CalloutOptions:
    """What the form offers: only the people and units this viewer may call."""
    from app.teams.constants import PROGRAMS
    people = await load_people(db, access)
    whole = A.may_call_whole_team(access)
    callable_ = [p for p in people.values() if p.on_team and A.may_change_callout(access, [p.target])]
    units = await open_units(db, access.team_id)
    covers = unit_covers(units)
    if not whole:
        units = [unit for unit in units if set(covers[unit.id]) <= access.roster_units]
    left_out = defaultdict(int)
    for person in people.values():
        if not person.on_team:
            left_out[person.member.stage] += 1
    plans = await db.execute(
        select(TeamRadioPlanVersion.id, TeamRadioPlanVersion.name, TeamRadioPlanVersion.number)
        .join(TeamRadioPlan, TeamRadioPlan.id == TeamRadioPlanVersion.plan_id)
        .where(TeamRadioPlan.team_id == access.team_id, TeamRadioPlan.archived_at.is_(None),
               TeamRadioPlanVersion.state == "adopted")
        .order_by(func.lower(TeamRadioPlanVersion.name), TeamRadioPlanVersion.id))
    activities = await db.execute(
        select(TeamTagBoard.id, TeamTagBoard.name, TeamTagBoard.closed_at)
        .where(TeamTagBoard.team_id == access.team_id)
        .order_by(TeamTagBoard.closed_at.is_not(None), TeamTagBoard.id.desc()).limit(20))
    nets = await db.execute(select(Net.id, Net.name).where(Net.team_id == access.team_id)
                            .order_by(Net.id.desc()).limit(20))
    return S.CalloutOptions(
        whole_team=whole, units=[S.TeamIdentity(id=unit.id, name=unit.name) for unit in units],
        people=[S.CalloutOptionPerson(**p.identity, unit_ids=sorted(p.target.unit_ids), group=p.group)
                for p in sorted(callable_, key=lambda p: p.order)],
        unit_covers={unit.id: covers[unit.id] for unit in units}, left_out=left_out,
        radio_plans=[S.CalloutOptionPlan(version_id=i, name=name, number=number) for i, name, number in plans],
        activities=[S.CalloutLinkedActivity(id=i, name=name, closed=closed is not None) for i, name, closed in activities],
        nets=[S.CalloutLinkedNet(id=i, name=name) for i, name in nets],
        county_leaders=await county_leaders.offered(db, access.team_id) if A.may_address_county_leaders(access) else None,
        programs=list(PROGRAMS), timezone=access.team_timezone, may_text=await callout_texts.offered(db, access))


# ========== WRITES (the caller holds the team's write lock) ==========

async def check_radio_plan(db, team_id, version_id, *, kept=None):
    """A callout names an adopted version. One already on it may stay after a
    newer version replaces it."""
    if version_id is None or version_id == kept:
        return
    found = await db.scalar(select(TeamRadioPlanVersion.id).join(
        TeamRadioPlan, TeamRadioPlan.id == TeamRadioPlanVersion.plan_id).where(
        TeamRadioPlanVersion.id == version_id, TeamRadioPlanVersion.state == "adopted",
        TeamRadioPlan.team_id == team_id, TeamRadioPlan.archived_at.is_(None)))
    if found is None:
        raise HTTPException(422, "Choose one of the team's adopted radio plans.")


async def check_links(db, row: TeamCallout, activity_id, net_id):
    """Both must be this team's. Nothing about either one is read or changed."""
    if activity_id is not None and activity_id != row.board_id and await db.scalar(select(TeamTagBoard.id).where(
            TeamTagBoard.id == activity_id, TeamTagBoard.team_id == row.team_id)) is None:
        raise HTTPException(422, "Choose one of the team's activities.")
    if net_id is not None and net_id != row.net_id and await db.scalar(select(Net.id).where(
            Net.id == net_id, Net.team_id == row.team_id)) is None:
        raise HTTPException(422, "Choose a net linked to this team.")
    row.board_id, row.net_id = activity_id, net_id


async def add_revision(db, row: TeamCallout, number, data: S.CalloutContent, user, *, kind, units, recipients,
                       asks_again=True):
    """recipients: [TeamCalloutRecipient field dicts]."""
    revision = TeamCalloutRevision(
        callout_id=row.id, number=number, asks_again=asks_again, audience_kind=kind, audience_units=units, created_at=now(),
        created_by_id=user.id, created_by_label=account_label(user),
        **{name: getattr(data, name) for name in CONTENT_FIELDS})
    db.add(revision)
    await db.flush()
    db.add_all(TeamCalloutRecipient(revision_id=revision.id, **fields) for fields in recipients)
    await db.flush()
    return revision


def carried(callout: Callout) -> List[dict]:
    """The people now on it, for a revision that keeps them."""
    return [dict(membership_id=r.membership_id, added_at=r.added_at, added_by_id=r.added_by_id,
                 added_by_label=r.added_by_label) for r in callout.audience]


def same_content(revision, data: S.CalloutContent) -> bool:
    return all(getattr(revision, name) == getattr(data, name) for name in CONTENT_FIELDS)


def asks_again(callout: Callout, data: S.CalloutContent) -> bool:
    """Whether a change needs a new answer from the people who gave one."""
    if data.stage == "closed":
        return False
    return callout.row.closed_at is not None or any(
        getattr(callout.current, name) != getattr(data, name) for name in ASK_FIELDS)


def happened(at):
    """When a call was made or an answer given: now, or an earlier time copied from paper."""
    moment = now()
    if at is None:
        return moment
    if at > moment + CLOCK_SLACK:
        raise HTTPException(422, "Enter a time that has already passed.")
    return at


def add_attempt(db, callout, membership_id, data, at, user):
    db.add(TeamCalloutAttempt(callout_id=callout.row.id, membership_id=membership_id, channel=data.channel,
                              reached=data.reached, at=at, note=data.note, recorded_at=now(), recorded_by_id=user.id,
                              recorded_by_label=account_label(user)))


def add_answer(db, callout, membership_id, data: S.CalloutAnswerFields, channel, at, user):
    db.add(TeamCalloutAnswer(callout_id=callout.row.id, membership_id=membership_id,
                             revision_number=callout.current.number, answer=data.answer,
                             available_from=data.available_from, available_until=data.available_until, note=data.note,
                             channel=channel, at=at, recorded_at=now(), recorded_by_id=user.id,
                             recorded_by_label=account_label(user)))


# ========== A MEMBER'S OWN DOWNLOAD ==========

async def own_download(db, team_id, membership_id) -> List[dict]:
    """The member's answers for "Download my record", without any note."""
    rows = []
    for callout in await load_callouts(db, team_id, texts=False):
        titles = {r.number: r.title for r in callout.revisions}
        rows += [dict(callout=titles[a.revision_number], exercise=callout.row.exercise, answer=a.answer,
                      available_from=a.available_from, available_until=a.available_until, channel=a.channel, at=a.at)
                 for a in callout.answers.get(membership_id, [])]
    # What they answered to their section, as a leader of this team.
    asked = await db.execute(
        select(TeamCalloutAnswer, TeamCallout.exercise, TeamCalloutRevision.title)
        .options(load_only(*(getattr(TeamCalloutAnswer, name) for name in (
            "answer", "available_from", "available_until", "channel", "at"))))
        .join(TeamCallout, TeamCallout.id == TeamCalloutAnswer.callout_id)
        .join(TeamCalloutRevision, (TeamCalloutRevision.callout_id == TeamCallout.id)
              & (TeamCalloutRevision.number == TeamCalloutAnswer.revision_number))
        .where(TeamCalloutAnswer.membership_id == membership_id, TeamCallout.team_id != team_id)
        .order_by(TeamCalloutAnswer.at.desc(), TeamCalloutAnswer.id.desc()))
    return rows + [dict(callout=title, exercise=exercise, answer=a.answer, available_from=a.available_from,
                        available_until=a.available_until, channel=a.channel, at=a.at) for a, exercise, title in asked]
