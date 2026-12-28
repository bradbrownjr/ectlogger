"""Incidents: one record tying an operation's nets, activities and deployments
together (docs/ROADMAP.md, "Incident Operations Log").

An incident is a name and a status. It opens nothing, closes nothing, and needs
no net; none of its records needs an incident. It holds no roster, shift or
clock of its own.

Every read is made as one team, whose page it is opened from:

- The team that opened it sees its own records on it, and, for a section, the
  nets a county attached (until that county turns off "Share section net
  participation").
- A county team linked to the section sees the incident, the section's nets,
  its own records, its own check-ins and its own status. Never another county's
  records, and never the section's activities or deployments.

A county takes part from the first thing it does: attaching a record, reporting
its status, or choosing whom to remind. Nobody is added by being linked.
"""
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import func, or_, select
from sqlalchemy.orm import selectinload

from app.models import (
    CheckIn, Incident, IncidentPeriod, IncidentReminder, IncidentTeam, Net, NetRole, NetStatus, NetTemplate, Team,
    TeamCallout, TeamCalloutRevision, TeamPolicySetting, TeamSectionCounty, TeamSectionLink, TeamTagBoard,
    User, net_frequencies,
)
from app.permissions import is_active_template_staff, is_admin
from app.services import section_participation as P
from app.services.queued_check_ins import as_utc
from app.teams import access as A, county_leaders, incident_status
from app.teams.history import record_team_history
from app.teams.members import check_version
from app.teams.people import account_label
from app.teams.policy import settings_dict

NOT_FOUND = "Incident not found."
CLOSED = "This incident is closed. Reopen it first."
SHARE = "section_share.net_participation"
RECORDS = {"net": Net, "activity": TeamTagBoard, "deployment": TeamCallout}
SAME_SLOT = timedelta(minutes=5)


def now():
    return datetime.now(timezone.utc)


# ========== WHICH ONES A TEAM SEES ==========

async def section_id_of(db, team):
    if team.kind == "section" or team.archived_at is not None:
        return None
    return await db.scalar(select(TeamSectionLink.section_team_id).join(
        Team, Team.id == TeamSectionLink.section_team_id).where(
        TeamSectionLink.team_id == team.id, TeamSectionLink.status == "active", Team.archived_at.is_(None)))


async def seen_by(db, team):
    """WHERE clause on Incident: the team's own, its section's, and any it took part in."""
    taking_part = select(IncidentTeam.incident_id).where(IncidentTeam.team_id == team.id)
    rules = [Incident.team_id == team.id, Incident.id.in_(taking_part)]
    section_id = await section_id_of(db, team)
    if section_id is not None:
        rules.append(Incident.team_id == section_id)
    return or_(*rules)


async def get_incident(db, team, incident_id):
    row = await db.scalar(select(Incident).where(Incident.id == incident_id, await seen_by(db, team)))
    if row is None:
        raise HTTPException(404, NOT_FOUND)
    return row


async def list_incidents(db, team, access):
    rows = (await db.execute(
        select(Incident, Team).join(Team, Team.id == Incident.team_id).where(await seen_by(db, team))
        .order_by(Incident.closed_at.is_not(None), Incident.opened_at.desc(), Incident.id.desc()).limit(200))).all()
    counts = dict((await db.execute(
        select(Net.incident_id, func.count(Net.id)).where(
            Net.incident_id.in_([row.id for row, _ in rows]), Net.status != NetStatus.CANCELLED,
            or_(Net.team_id == team.id, Net.team_id.in_({row.team_id for row, _ in rows})))
        .group_by(Net.incident_id))).all())
    return dict(timezone=access.team_timezone, may_open=A.may_manage_incidents(access), incidents=[dict(
        id=row.id, name=row.name, kind=row.kind, opened_at=row.opened_at, closed_at=row.closed_at,
        team=dict(id=owner.id, name=owner.name), nets=counts.get(row.id, 0)) for row, owner in rows])


# ========== ONE INCIDENT ==========

async def periods_of(db, incident_id):
    return (await db.scalars(select(IncidentPeriod).where(IncidentPeriod.incident_id == incident_id)
                             .order_by(IncidentPeriod.starts_at, IncidentPeriod.id))).all()


def net_time(net):
    """When a net counts from: its start, or the time it is planned for. A
    draft may have neither."""
    at = net.started_at or net.scheduled_start_time
    return as_utc(at) if at else None


def period_at(periods, at):
    """The operational period a time falls in. The end belongs to the next one."""
    if at is None:
        return None
    return next((period.id for period in periods if period.starts_at <= at < period.ends_at), None)


async def nets_seen(db, incident, team):
    """The nets this team sees on the incident, in order, without cancelled ones."""
    seen = {incident.team_id, team.id}
    if team.id == incident.team_id and team.kind == "section":
        linked = set(await db.scalars(select(TeamSectionLink.team_id).where(
            TeamSectionLink.section_team_id == team.id, TeamSectionLink.status == "active")))
        kept = defaultdict(list)
        for row in await db.scalars(select(TeamPolicySetting).where(
                TeamPolicySetting.team_id.in_(linked), TeamPolicySetting.key == SHARE)):
            kept[row.team_id].append(row)
        seen |= {team_id for team_id in linked if settings_dict(kept[team_id])[SHARE]}
    nets = (await db.scalars(select(Net).where(
        Net.incident_id == incident.id, Net.team_id.in_(seen), Net.status != NetStatus.CANCELLED))).all()
    late = datetime.max.replace(tzinfo=timezone.utc)
    return sorted(nets, key=lambda net: (net_time(net) or late, net.id))


async def _records(db, team_id, incident_id=None, *, unattached=False):
    """The team's activities and deployments: on the incident, or free to attach."""
    def scope(model):
        return [model.team_id == team_id, model.incident_id.is_(None) if unattached else model.incident_id == incident_id]
    boards = await db.execute(select(TeamTagBoard.id, TeamTagBoard.name, TeamTagBoard.closed_at)
                              .where(*scope(TeamTagBoard)).order_by(TeamTagBoard.id.desc()).limit(50))
    newest = select(func.max(TeamCalloutRevision.number)).where(
        TeamCalloutRevision.callout_id == TeamCallout.id).correlate(TeamCallout).scalar_subquery()
    callouts = await db.execute(
        select(TeamCallout.id, TeamCalloutRevision.title, TeamCallout.closed_at)
        .join(TeamCalloutRevision, TeamCalloutRevision.callout_id == TeamCallout.id)
        .where(*scope(TeamCallout), TeamCalloutRevision.number == newest).order_by(TeamCallout.id.desc()).limit(50))
    return [dict(kind=kind, id=i, name=name, closed=closed is not None)
            for kind, rows in (("activity", boards), ("deployment", callouts)) for i, name, closed in rows]


async def runs_a_net(db, incident, user):
    """An NCS or Logger on one of the opening team's nets may enter what a county says on the air."""
    return await db.scalar(select(NetRole.id).join(Net, Net.id == NetRole.net_id).where(
        Net.incident_id == incident.id, Net.team_id == incident.team_id, NetRole.user_id == user.id,
        NetRole.is_active.is_(True), NetRole.role.in_(("NCS", "LOGGER"))).limit(1)) is not None


async def county_of(db, incident, team):
    """The county a linked team covers on the section's list."""
    if team.id == incident.team_id:
        return None
    return await db.scalar(select(TeamSectionCounty).where(
        TeamSectionCounty.section_team_id == incident.team_id, TeamSectionCounty.team_id == team.id)
        .order_by(TeamSectionCounty.id).limit(1))


async def may_report(db, incident, team, access, user):
    """(may enter a status, the only county it may be for, or None for any)."""
    owner = await db.get(Team, incident.team_id)
    if owner.kind != "section" or access.archived or incident.closed_at is not None:
        return False, None
    manages = A.may_manage_incidents(access)
    if team.id == owner.id:
        return manages or await runs_a_net(db, incident, user), None
    county = await county_of(db, incident, team)
    return manages and county is not None, county.id if county else None


async def detail(db, team, access, user, incident):
    from app.teams import incident_after_actions
    from app.teams.county_sheets import county_teams
    own = team.id == incident.team_id
    owner = team if own else await db.get(Team, incident.team_id)
    section = owner.kind == "section"
    periods, nets = await periods_of(db, incident.id), await nets_seen(db, incident, team)
    manages = A.may_manage_incidents(access)
    teams = {row.id: row for row in await db.scalars(select(Team).where(Team.id.in_({net.team_id for net in nets})))}
    # One per station per net, as every total here counts them.
    counts = dict((await db.execute(select(
        CheckIn.net_id, func.count(func.distinct(func.upper(CheckIn.callsign)))).where(
        CheckIn.net_id.in_([net.id for net in nets])).group_by(CheckIn.net_id))).all())
    opener = await db.get(User, incident.opened_by_id) if incident.opened_by_id else None
    reports, only = await may_report(db, incident, team, access, user)
    part = await db.scalar(select(IncidentTeam).where(
        IncidentTeam.incident_id == incident.id, IncidentTeam.team_id == team.id))
    mine = await db.scalar(select(IncidentReminder).where(
        IncidentReminder.incident_id == incident.id, IncidentReminder.user_id == user.id))
    out = dict(
        id=incident.id, name=incident.name, kind=incident.kind, agency=incident.agency,
        agency_reference=incident.agency_reference, team=dict(id=owner.id, name=owner.name),
        timezone=access.team_timezone, opened_at=incident.opened_at, opened_by=account_label(opener),
        closed_at=incident.closed_at, version=incident.version,
        periods=[dict(id=p.id, starts_at=p.starts_at, ends_at=p.ends_at) for p in periods],
        nets=[dict(id=net.id, name=net.name, status=net.status.value, starts_at=net_time(net),
                   team=dict(id=net.team_id, name=teams[net.team_id].name), period_id=period_at(periods, net_time(net)),
                   check_ins=counts.get(net.id, 0)) for net in nets],
        records=await _records(db, team.id, incident.id), teams=[],
        own_minutes=mine.minutes if mine else None, team_minutes=part.remind_minutes if part else None,
        actions=dict(manage=own and manages, attach=manages and incident.closed_at is None, report_status=reports))
    if manages:
        out["reminders"] = await reminder_settings(db, access, part)
    if own:
        out["teams"] = [dict(id=i, name=name) for i, name in await db.execute(
            select(Team.id, Team.name).join(IncidentTeam, IncidentTeam.team_id == Team.id).where(
                IncidentTeam.incident_id == incident.id, Team.id != team.id).order_by(Team.name))]
    pairs, participation = [], None
    held = [net for net in nets if net.team_id == owner.id and net.started_at is not None]
    if section:
        out["questions"] = (await incident_status.questions(db, owner.id))[0]
    if section and own:
        # Archived section leads still see the report counts.
        show_status = manages or reports or access.is_support_admin
        if show_status or A.may_read_received(access, incident):
            pairs = await county_teams(db, owner)
            participation = await P.tally(db, pairs, held)
        if show_status:
            out["participation"] = participation
            out["status"] = await incident_status.boards(db, incident, periods)
        # Only real nets held by the section count toward the waiting list.
        if A.may_read_received(access, incident):
            counted = [net for net in held if not net.is_demo and net.status in P.HELD]
            if len(counted) != len(held):
                participation = await P.tally(db, pairs, counted)
    elif section:
        county = await county_of(db, incident, team)
        out["own_check_ins"] = await P.county_nets(db, county, team, held)
        out["own_county_id"] = county.id if county else None
        out["status"] = await incident_status.boards(db, incident, periods, [county.id]) if county else []
    out["after_action"] = await incident_after_actions.summary(
        db, incident, access, pairs, {item["id"] for item in out["teams"]}, participation)
    return out


async def reminder_settings(db, access, part):
    from app.teams.incident_reminders import people_reminded
    if part is None:
        return dict(version=0, minutes=None, groups=[], unit_ids=[])
    return dict(version=part.version, minutes=part.remind_minutes, groups=part.remind_groups,
                unit_ids=part.remind_unit_ids,
                people=len(await people_reminded(db, access, part)) if part.remind_minutes else None)


async def options(db, team, user, access):
    from app.teams.callouts import open_units
    nets = await db.execute(select(Net.id, Net.name, Net.status, Net.started_at, Net.scheduled_start_time).where(
        Net.team_id == team.id, Net.incident_id.is_(None), Net.is_demo.is_(False), Net.status != NetStatus.CANCELLED)
        .order_by(Net.id.desc()).limit(50))
    templates = (await db.execute(select(NetTemplate.id, NetTemplate.name).where(
        NetTemplate.team_id == team.id, NetTemplate.is_active.is_(True), NetTemplate.schedule_type != "demo")
        .order_by(func.lower(NetTemplate.name)))).all()
    return dict(
        records=[dict(kind="net", id=net.id, name=net.name, starts_at=net_time(net),
                      closed=net.status in (NetStatus.CLOSED, NetStatus.ARCHIVED)) for net in nets]
        + await _records(db, team.id, unattached=True),
        schedules=[dict(id=i, name=name) for i, name in templates if await may_create_from(db, i, user)],
        units=[dict(id=unit.id, name=unit.name) for unit in await open_units(db, team.id)],
        county_leaders=await county_leaders.offered(db, team.id) if access.is_section_team else None)


# ========== WRITES (the caller holds the team's write lock) ==========

async def take_part(db, incident, team, user):
    part = await db.scalar(select(IncidentTeam).where(
        IncidentTeam.incident_id == incident.id, IncidentTeam.team_id == team.id))
    if part is None:
        part = IncidentTeam(incident_id=incident.id, team_id=team.id, joined_at=now(), joined_by_id=user.id,
                            remind_groups=[], remind_unit_ids=[])
        db.add(part)
        await db.flush()
    return part


def _about(incident, **more):
    return {"incident_id": incident.id, "name": incident.name, **more}


async def open_incident(db, team, user, data):
    row = Incident(team_id=team.id, opened_at=now(), opened_by_id=user.id,
                   **{**data.model_dump(), "agency": data.agency or None, "agency_reference": data.agency_reference or None})
    db.add(row)
    await db.flush()
    await take_part(db, row, team, user)
    record_team_history(db, team.id, "incident.opened", user, details=_about(row, kind=row.kind))
    return row


async def update_incident(db, team, user, incident, data):
    check_version(incident, data.version)
    was_closed = incident.closed_at is not None
    for name in ("name", "kind", "agency", "agency_reference"):
        setattr(incident, name, getattr(data, name) or None)
    if data.closed != was_closed:
        incident.closed_at = now() if data.closed else None
        incident.closed_by_id = user.id if data.closed else None
    incident.version += 1
    if data.closed == was_closed:
        record_team_history(db, team.id, "incident.changed", user, details=_about(incident))
    elif data.closed:
        record_team_history(db, team.id, "incident.closed", user, details=_about(incident))
    else:
        record_team_history(db, team.id, "incident.reopened", user, details=_about(incident))


async def set_periods(db, team, user, incident, data):
    """Replace the list. A period kept by its id keeps its status reports."""
    check_version(incident, data.version)
    wanted = sorted(data.periods, key=lambda period: period.starts_at)
    for period in wanted:
        if period.ends_at <= period.starts_at:
            raise HTTPException(422, "A period has to end after it starts.")
    if any(later.starts_at < earlier.ends_at for earlier, later in zip(wanted, wanted[1:])):
        raise HTTPException(422, "Two periods overlap.")
    have = {period.id: period for period in await periods_of(db, incident.id)}
    kept = [period.id for period in wanted if period.id is not None]
    if len(set(kept)) != len(kept) or not set(kept) <= set(have):
        raise HTTPException(422, "Reload the page. The periods have changed.")
    gone = set(have) - set(kept)
    if gone:
        from app.models import IncidentStatusReport
        if await db.scalar(select(IncidentStatusReport.id).where(IncidentStatusReport.period_id.in_(gone)).limit(1)):
            raise HTTPException(409, "A period with status reports can't be removed.")
        for period_id in gone:
            await db.delete(have[period_id])
    for period in wanted:
        row = have.get(period.id)
        if row is None:
            db.add(IncidentPeriod(incident_id=incident.id, starts_at=period.starts_at, ends_at=period.ends_at))
        else:
            row.starts_at, row.ends_at = period.starts_at, period.ends_at
    incident.version += 1
    record_team_history(db, team.id, "incident.periods_set", user, details=_about(incident, count=len(wanted)))


async def link(db, team, user, incident, data):
    model = RECORDS[data.kind]
    row = await db.scalar(select(model).where(model.id == data.id, model.team_id == team.id))
    if row is None or (data.attached and row.incident_id not in (None, incident.id)) or (
            not data.attached and row.incident_id != incident.id):
        raise HTTPException(404, "That isn't one of the team's records, or it belongs to another incident.")
    if (row.incident_id == incident.id) == data.attached:
        return
    row.incident_id = incident.id if data.attached else None
    await take_part(db, incident, team, user)
    if data.attached:
        record_team_history(db, team.id, "incident.attached", user, details=_about(incident, record=data.kind))
    else:
        record_team_history(db, team.id, "incident.detached", user, details=_about(incident, record=data.kind))


async def may_create_from(db, template_id, user):
    """The same people who may click Create on the schedule."""
    return is_admin(user) or await is_active_template_staff(db, template_id, user.id)


async def create_nets(db, team, user, incident, data):
    """One scheduled net per time, with no NCS: whoever runs it takes it, as
    with any net a schedule makes. A time that already has a net from the
    schedule attaches that one, so doing this twice adds nothing."""
    from app.services.net_from_template import build_net_from_template
    template = await db.scalar(select(NetTemplate).options(selectinload(NetTemplate.frequencies)).where(
        NetTemplate.id == data.template_id, NetTemplate.team_id == team.id, NetTemplate.is_active.is_(True),
        NetTemplate.schedule_type != "demo"))
    if template is None:
        raise HTTPException(422, "Choose one of the team's schedules.")
    if not await may_create_from(db, template.id, user):
        raise HTTPException(403, "Only the schedule's manager or staff can make nets from it.")
    starts = sorted(set(data.starts))
    if starts[0] < now() - SAME_SLOT:
        raise HTTPException(422, "Choose times that haven't passed.")
    there = (await db.scalars(select(Net).where(
        Net.template_id == template.id, Net.status.not_in((NetStatus.CLOSED, NetStatus.ARCHIVED, NetStatus.CANCELLED)),
        Net.scheduled_start_time >= starts[0] - SAME_SLOT, Net.scheduled_start_time <= starts[-1] + SAME_SLOT))).all()
    made = 0
    for start in starts:
        net = next((net for net in there if abs(as_utc(net.scheduled_start_time) - start) <= SAME_SLOT), None)
        if net is None:
            net = build_net_from_template(template, owner_id=template.owner_id, status=NetStatus.SCHEDULED,
                                          scheduled_start_time=start, topic_of_week_prompt=None)
            db.add(net)
            await db.flush()
            for frequency in template.frequencies:
                await db.execute(net_frequencies.insert().values(net_id=net.id, frequency_id=frequency.id))
            there.append(net)
            made += 1
        elif net.team_id != team.id or net.incident_id not in (None, incident.id):
            raise HTTPException(409, "One of those times already has a net on another incident.")
        net.incident_id = incident.id
    await take_part(db, incident, team, user)
    record_team_history(db, team.id, "incident.nets_made", user, details=_about(incident, count=made))


async def set_reminders(db, team, access, user, incident, data):
    from app.teams.callouts import open_units
    part = await take_part(db, incident, team, user)
    # Version 0 is a page opened before the team took part.
    if data.version not in ((0, 1) if part.version == 1 else (part.version,)):
        raise HTTPException(409, "Someone else changed this. Reload to see their change.")
    if data.minutes is not None and not data.groups and not data.unit_ids:
        raise HTTPException(422, "Choose who to remind.")
    if county_leaders.GROUP in data.groups and not access.is_section_team:
        raise HTTPException(422, "Only a section team has county leaders.")
    if set(data.unit_ids) - {unit.id for unit in await open_units(db, team.id)}:
        raise HTTPException(422, "Choose units on this team that are not archived.")
    part.remind_minutes = data.minutes
    part.remind_groups, part.remind_unit_ids = list(dict.fromkeys(data.groups)), list(dict.fromkeys(data.unit_ids))
    part.version += 1
    record_team_history(db, team.id, "incident.reminders_set", user, details=_about(incident, minutes=data.minutes))


async def set_own_reminder(db, user, incident, minutes):
    row = await db.scalar(select(IncidentReminder).where(
        IncidentReminder.incident_id == incident.id, IncidentReminder.user_id == user.id))
    if minutes is None:
        if row is not None:
            await db.delete(row)
    elif row is None:
        db.add(IncidentReminder(incident_id=incident.id, user_id=user.id, minutes=minutes))
    else:
        row.minutes = minutes
    await db.flush()
