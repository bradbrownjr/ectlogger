"""Read the section's shared calendar directly from each participating team."""
import hmac
from collections.abc import Set
from dataclasses import dataclass
from datetime import datetime, timedelta
from urllib.parse import urlsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.models import Team, TeamPlannedActivity, TeamSectionLink, User
from app.services.ical_feed import _utc_stamp, escape_text, write_calendar
from app.services.schedule_occurrences import get_occurrences
from app.teams.access import activity_team_identities
from app.utils import redact_contact_info


@dataclass(frozen=True)
class CalendarEntry:
    team: str | None  # None: a team that isn't listed, which this reader may not be told of
    name: str
    kind: str
    start: datetime
    end: datetime
    cancelled: bool
    uid: str
    path: str | None = None

    def page_fields(self):
        fields = dict(team=self.team, name=self.name, kind=self.kind, start=self.start,
                      end=self.end, cancelled=self.cancelled)
        if self.path is not None:
            fields["path"] = self.path
        return fields


async def section_entries(
    db: AsyncSession, section: Team, start: datetime, end: datetime, now: datetime,
    *, viewer: User | None = None, member_teams: Set[int] = frozenset(),
) -> list[CalendarEntry]:
    """Make the same calendar entries for all outputs. Only teammates get plan paths.
    viewer: None for the public link. A team that isn't listed keeps its name from
    outsiders here as on its nets' own pages (access.may_see_public_page)."""
    teams = set(await db.scalars(
        select(Team.id).join(TeamSectionLink, TeamSectionLink.team_id == Team.id)
        .where(TeamSectionLink.section_team_id == section.id, TeamSectionLink.status == "active",
               Team.archived_at.is_(None))
    ))
    names = {ident: team.name for ident, team in (await activity_team_identities(db, viewer, team_ids=teams)).items()}
    # Its members read this page, and its administrators named the public link after it.
    names[section.id] = section.name
    teams.add(section.id)
    nets = await get_occurrences(db, start, end, now, public_team_ids=list(teams))
    # The link is public, so names get the same scrub as the personal feed's.
    entries = []
    for net in nets:
        if net.net_id is not None:
            path = f"/nets/{net.net_id}"
            uid = f"net-{net.net_id}"
        else:
            path = f"/scheduler/{net.template_id}"
            uid = f"schedule-{net.template_id}-{_utc_stamp(net.start)}"
        entries.append(CalendarEntry(names.get(net.team_id), redact_contact_info(net.name), "net", net.start,
                                     net.start + timedelta(hours=1), net.is_cancelled, uid, path))

    plan = TeamPlannedActivity
    # Select only the fields that can cross, plus the identity for links and UID.
    rows = await db.execute(select(
        plan.id, plan.team_id, plan.created_at, plan.name, plan.kind, plan.starts_at, plan.ends_at,
        plan.cancelled_at.is_not(None).label("cancelled"),
    ).where(plan.team_id.in_(teams), plan.on_section_calendar.is_(True),
            plan.starts_at >= start, plan.starts_at < end))
    for row in rows:
        path = f"/teams/{row.team_id}/activities/planned/{row.id}" if row.team_id in member_teams else None
        # RFC 7986 §5.3 calls for a persistent UID without disclosing user data.
        # Include creation time so deleting and reusing a row id gives a new UID.
        identity = f"section-calendar:{row.team_id}:{row.id}:{row.created_at.isoformat()}"
        uid = hmac.digest(settings.secret_key.encode(), identity.encode(), "sha256").hex()
        entries.append(CalendarEntry(names.get(row.team_id), redact_contact_info(row.name), row.kind, row.starts_at,
                                     row.ends_at, row.cancelled, uid, path))
    return sorted(entries, key=lambda entry: (entry.start, entry.name, entry.uid))


def section_ical(section: Team, entries: list[CalendarEntry], now: datetime) -> str:
    origin = settings.frontend_url.rstrip("/")
    host = urlsplit(origin).netloc
    stamp = _utc_stamp(now)
    events = []
    for entry in entries:
        if entry.cancelled:
            continue
        # RFC 5545 §3.8 defines the event properties, including categories (§3.8.1.2),
        # description (§3.8.1.5), and summary (§3.8.1.12).
        properties = [
            f"UID:{entry.uid}@{host}", f"DTSTAMP:{stamp}",
            f"DTSTART:{_utc_stamp(entry.start)}", f"DTEND:{_utc_stamp(entry.end)}",
            f"SUMMARY:{escape_text(entry.name)}", f"CATEGORIES:{escape_text(entry.kind)}",
        ]
        if entry.team is not None:
            properties.append(f"DESCRIPTION:{escape_text(entry.team)}")
        if entry.kind == "net":
            properties.append(f"URL:{origin}{entry.path}")
        events.append(properties)
    return write_calendar(events, section.name)
