"""The leaders of the county teams linked to a section, whom it may address in
a deployment or an incident's net reminders (Brad, 2026-12-28).

A leader is a teammate of a linked team holding a current title that
titles.is_county_leader_title knows: EC, assistant EC, backup leader. The list
is worked out from the counties' own rosters each time, so a new EC is on it
with nothing changed by the section.

They stay their county's people. The section reads what section_share.* and the
person's own choice already let it read (access.section_groups) and nothing
else of the record: MemberTarget.section_groups carries that, so no rule meant
for the section's own roster applies to them. A leader the section may not name
is not addressed.

A row already addressed to one keeps pointing at their county membership. Once
the section may no longer name them (link ended, sharing off, left the team),
they are treated as somebody who has left: no email, no answer, no page.
"""
from collections import defaultdict
from dataclasses import replace

from sqlalchemy import or_, select
from sqlalchemy.orm import load_only

from app.models import (
    Team, TeamAppointment, TeamCallout, TeamCalloutRecipient, TeamCalloutRevision, TeamMemberProfile, TeamMembership,
    TeamPolicySetting, TeamSectionCounty, TeamSectionLink, User,
)
from app.teams import access as A
from app.teams.constants import TEAMMATE_STAGES
from app.teams.members import now
from app.teams.people import display_callsign, display_name
from app.teams.policy import settings_dict
from app.teams.titles import is_county_leader_title

GROUP = "county_leaders"
SHARE = "section_share.leadership"


async def _linked(db, section_id):
    """{team id: team} for the section's active links."""
    return {team.id: team for team in await db.scalars(
        select(Team).join(TeamSectionLink, TeamSectionLink.team_id == Team.id).where(
            TeamSectionLink.section_team_id == section_id, TeamSectionLink.status == "active",
            Team.archived_at.is_(None)))}


async def _titles(db, scope):
    """{membership id: [current titles]}, as the section's share reads them (teams_core._share_people)."""
    today, found = now().date(), defaultdict(list)
    for mid, title in await db.execute(
            select(TeamAppointment.membership_id, TeamAppointment.title)
            .join(TeamMembership, TeamMembership.id == TeamAppointment.membership_id)
            .where(*scope, TeamAppointment.pending_since.is_(None),
                   or_(TeamAppointment.starts_on.is_(None), TeamAppointment.starts_on <= today),
                   or_(TeamAppointment.ends_on.is_(None), TeamAppointment.ends_on > today))
            .order_by(TeamAppointment.id)):
        found[mid].append(title)
    return found


async def _load(db, section_id, *, ids=None):
    """({membership id: Person}, linked teams, {team id: settings}). ids: these
    records of other teams, linked or not. Otherwise every leader."""
    from app.teams.callouts import Person
    from app.teams.setup import is_backup_title
    linked = await _linked(db, section_id)
    scope = [TeamMembership.team_id != section_id, TeamMembership.id.in_(ids)] if ids is not None else [
        TeamMembership.team_id.in_(linked), TeamMembership.stage.in_(TEAMMATE_STAGES)]
    kept = defaultdict(list)
    for row in await db.scalars(select(TeamPolicySetting).where(TeamPolicySetting.team_id.in_(linked))):
        kept[row.team_id].append(row)
    share = {team_id: settings_dict(kept[team_id]) for team_id in linked}
    titles = await _titles(db, scope)
    if ids is None:
        scope.append(TeamMembership.id.in_([mid for mid, held in titles.items() if any(map(is_county_leader_title, held))]))
    rows = await db.execute(
        select(TeamMembership, User, TeamMemberProfile, Team.name).join(Team, Team.id == TeamMembership.team_id)
        .outerjoin(User, User.id == TeamMembership.user_id)
        .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
        .options(load_only(User.name, User.callsign), load_only(
            TeamMemberProfile.first_name, TeamMemberProfile.last_name, TeamMemberProfile.callsign,
            TeamMemberProfile.phone_cell, TeamMemberProfile.phone_home, TeamMemberProfile.ok_to_call,
            TeamMemberProfile.participation, TeamMemberProfile.share_with_section))
        .where(*scope))
    people = {}
    for member, user, profile, county in rows:
        target = A.MemberTarget(
            membership_id=member.id, stage=member.stage,
            # As teams_core._share_people: being named backup leader is not by itself on the leadership list.
            is_leader=any(not is_backup_title(title) for title in titles[member.id]),
            share_with_section=bool(profile and profile.share_with_section))
        groups = A.section_groups(target, share[member.team_id]) if member.team_id in linked else frozenset()
        people[member.id] = Person(
            member, replace(target, section_groups=groups), display_name(member, user, profile),
            display_callsign(member, user, profile), profile, county)
    return people, linked, share


async def load_people(db, section_id, ids):
    """The records among ids that belong to another team, for a callout's list."""
    return (await _load(db, section_id, ids=ids))[0] if ids else {}


async def find(db, section_id):
    """({membership id: Person}, linked teams, settings): one row a person. One
    who is also on the section's own team, or leads two counties, is there once."""
    people, linked, share = await _load(db, section_id)
    own = {}
    accounts = {person.member.user_id for person in people.values()} - {None}
    if accounts:
        from app.teams.callouts import load_own_people
        ids = set(await db.scalars(select(TeamMembership.id).where(
            TeamMembership.team_id == section_id, TeamMembership.user_id.in_(accounts),
            TeamMembership.stage.in_(TEAMMATE_STAGES))))
        own = {person.member.user_id: person for person in (await load_own_people(db, section_id, ids)).values()}
    found, seen = {}, set()
    for mid in sorted(people):
        person = people[mid]
        if not person.on_team:
            continue
        account = person.member.user_id
        if account is not None and account in seen:
            continue
        seen.add(account)
        person = own.get(account, person) if account is not None else person
        found[person.member.id] = person
    return found, linked, share, people


async def offered(db, section_id):
    """What a form says about this choice before anything is sent: how many
    people, in how many counties, and which counties are left out and why."""
    found, linked, share, people = await find(db, section_id)
    reached = {person.member.team_id for person in people.values() if person.on_team}
    listed = (await db.scalars(select(TeamSectionCounty).where(TeamSectionCounty.section_team_id == section_id))).all()
    county_of = {row.team_id: row.name for row in listed if row.team_id in linked}
    left_out = [dict(name=row.name, reason="no_team") for row in listed if row.team_id not in linked]
    for team_id, team in linked.items():
        if team_id not in reached:
            left_out.append(dict(name=county_of.get(team_id, team.name),
                                 reason="no_leader" if share[team_id][SHARE] else "not_shared"))
    return dict(membership_ids=sorted(found), counties=len(reached),
                left_out=sorted(left_out, key=lambda row: row["name"].casefold()))


# ========== A LEADER READING THE SECTION'S DEPLOYMENT ==========

async def addressed(db, user_id, *, callout_id=None, county_id=None):
    """[(callout row, membership)] for section deployments whose newest or an
    earlier version named one of this person's memberships of ANOTHER team,
    while that section may still name them."""
    query = (select(TeamCallout, TeamMembership).distinct()
             .join(TeamCalloutRevision, TeamCalloutRevision.callout_id == TeamCallout.id)
             .join(TeamCalloutRecipient, TeamCalloutRecipient.revision_id == TeamCalloutRevision.id)
             .join(TeamMembership, TeamMembership.id == TeamCalloutRecipient.membership_id)
             .join(Team, Team.id == TeamCallout.team_id)
             .where(TeamMembership.user_id == user_id, TeamMembership.team_id != TeamCallout.team_id,
                    TeamMembership.stage.in_(TEAMMATE_STAGES), Team.archived_at.is_(None)))
    if callout_id is not None:
        query = query.where(TeamCallout.id == callout_id)
    if county_id is not None:
        query = query.where(TeamMembership.team_id == county_id)
    rows = (await db.execute(query.order_by(TeamCallout.id.desc(), TeamMembership.id))).all()
    named = {}
    for section_id in {row.team_id for row, _ in rows}:
        named[section_id] = await load_people(db, section_id, {m.id for row, m in rows if row.team_id == section_id})
    return [(row, member) for row, member in rows if named[row.team_id][member.id].on_team]


def as_named(section_access, membership):
    """The access of somebody a section's deployment names, for that deployment
    and nothing else. It holds no grant and no leadership."""
    return replace(A.as_teammate(section_access), user_id=membership.user_id, membership_id=membership.id,
                   stage=membership.stage)
