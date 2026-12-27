"""A reminder a few minutes before every net of an incident, by email and in
the app (Brad, 2026-12-26: a net at the top of the hour is easily remembered
ten minutes late).

Two people choose. A team's leads pick how long ahead and which members:
active, independent support stations, reserve, trainees, or units. Each person
may then choose for themselves, in place of what the team chose, including
none.

It covers the incident's nets run by the team that opened it, and the person's
own team's. Set once, it covers a net added later. A closed incident reminds
nobody.

A team's choice follows "Team deployments" in the person's profile. Their own
choice doesn't, but email turned off altogether is always off. The row in
incident_reminders_sent is committed before the email leaves, so nobody gets
two for one net.
"""
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.models import (
    Incident, IncidentReminder, IncidentReminderSent, IncidentTeam, Net, NetStatus, Team, TeamMemberProfile,
    TeamMembership, TeamSectionLink, User,
)
from app.services.queued_check_ins import as_utc
from app.teams.constants import TEAMMATE_STAGES

LONGEST = timedelta(minutes=60)
WAITING = (NetStatus.DRAFT, NetStatus.SCHEDULED, NetStatus.LOBBY)


async def people_reminded(db, access, part):
    """{user id: (membership, user, profile)} the team chose to remind."""
    from app.teams.callouts import group_members, load_people
    people = await load_people(db, access)
    _, chosen = await group_members(db, access, people, part.remind_groups, part.remind_unit_ids)
    rows = await db.execute(_accounts().where(
        TeamMembership.id.in_(list(chosen)), User.notify_team_deployments.is_(True), User.email_notifications.is_(True)))
    return {user.id: (member, user, profile) for member, user, profile in rows}


def _accounts():
    return (select(TeamMembership, User, TeamMemberProfile).join(User, User.id == TeamMembership.user_id)
            .outerjoin(TeamMemberProfile, TeamMemberProfile.membership_id == TeamMembership.id)
            .where(TeamMembership.stage.in_(TEAMMATE_STAGES), User.is_active.is_(True))
            .execution_options(populate_existing=True))


async def _taking_part(db, incident):
    """The teams whose members may be reminded: the one that opened it, those
    linked to it when it is a section, and any that took part."""
    linked = select(TeamSectionLink.team_id).where(
        TeamSectionLink.section_team_id == incident.team_id, TeamSectionLink.status == "active")
    joined = select(IncidentTeam.team_id).where(IncidentTeam.incident_id == incident.id)
    return {team.id: team for team in await db.scalars(select(Team).where(
        Team.archived_at.is_(None),
        (Team.id == incident.team_id) | Team.id.in_(linked) | Team.id.in_(joined)))}


async def due(db, now, *, user_id=None):
    """[(net, incident, {user id: (membership, user, profile)})] to remind now.
    user_id: only that person."""
    nets = (await db.execute(select(Net, Incident).join(Incident, Incident.id == Net.incident_id).where(
        Incident.closed_at.is_(None), Net.status.in_(WAITING), Net.scheduled_start_time > now,
        Net.scheduled_start_time <= now + LONGEST).order_by(Net.scheduled_start_time, Net.id))).all()
    out, known = [], {}
    for net, incident in nets:
        if incident.id not in known:
            known[incident.id] = await _choices(db, incident, user_id)
        chosen = {}
        for team_id, minutes, person in known[incident.id]:
            wanted = net.team_id in (incident.team_id, team_id)
            if wanted and as_utc(net.scheduled_start_time) - now <= timedelta(minutes=minutes):
                chosen.setdefault(person[1].id, person)
        if chosen:
            out.append((net, incident, chosen))
    return out


async def _choices(db, incident, user_id):
    """[(team id, minutes, person)]. Someone's own choice replaces their team's."""
    teams = await _taking_part(db, incident)
    scope = [IncidentReminder.incident_id == incident.id]
    if user_id is not None:
        scope.append(IncidentReminder.user_id == user_id)
    own = {row.user_id: row.minutes for row in await db.scalars(select(IncidentReminder).where(*scope))}
    found = []
    if own:
        rows = await db.execute(_accounts().where(TeamMembership.user_id.in_(own), TeamMembership.team_id.in_(teams)))
        found += [(member.team_id, own[user.id], (member, user, profile))
                  for member, user, profile in rows if own[user.id]]
    for part in await db.scalars(select(IncidentTeam).where(
            IncidentTeam.incident_id == incident.id, IncidentTeam.remind_minutes.is_not(None),
            IncidentTeam.team_id.in_(teams))):
        # Units in effect today are close enough in any zone for a list of people.
        access = SimpleNamespace(team_id=part.team_id, team_timezone="UTC")
        found += [(part.team_id, part.remind_minutes, person)
                  for uid, person in (await people_reminded(db, access, part)).items()
                  if uid not in own and user_id in (None, uid)]
    return found


async def send_due_reminders(db, now=None):
    """Email everyone due. Returns how many went out."""
    from app.config import settings
    from app.email.incident_reminder import send_incident_reminder
    from app.teams.maintenance import team_zone
    from app.teams.review import reminder_address

    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    letters = []
    for net, incident, people in await due(db, now):
        done = set(await db.scalars(select(IncidentReminderSent.user_id).where(IncidentReminderSent.net_id == net.id)))
        for uid, (member, user, profile) in people.items():
            if uid in done:
                continue
            db.add(IncidentReminderSent(net_id=net.id, user_id=uid, sent_at=now))
            address, token = await reminder_address(db, member, user, profile)
            if address:
                letters.append((address, token, dict(
                    net_id=net.id, net=net.name, incident=incident.name, exercise=incident.kind in ("drill", "exercise"),
                    starts_at=as_utc(net.scheduled_start_time), zone=await team_zone(db, member.team_id))))
    try:
        await db.commit()
    except IntegrityError:  # another process has just claimed the same ones
        await db.rollback()
        return 0
    return sum([await send_incident_reminder(address, token, **about) for address, token, about in letters])
