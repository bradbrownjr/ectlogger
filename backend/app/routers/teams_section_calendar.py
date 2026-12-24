"""The section calendar and its public, revocable subscription URL."""
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import AwareDatetime
from sqlalchemy import delete, select, update

from app.audit import record_event
from app.auth import decrypt_mfa_secret, encrypt_mfa_secret
from app.config import settings
from app.models import Team, TeamCalendarFeed
from app.routers.ical_feed import _token_hash
from app.routers.teams_core import Db, Viewer, _team_for
from app.security import limiter
from app.services.section_calendar import section_entries, section_ical
from app.teams import access as A

router = APIRouter()
public_router = APIRouter(tags=["section calendar"])
CALENDAR = "/{section_id}/calendar"
PUBLIC_PATH = "/section-calendar-feed"
NO_STORE = {"Cache-Control": "private, no-store"}
MEDIA_TYPE = "text/calendar; charset=utf-8"


async def _get_feed(db, team):
    feed = await db.get(TeamCalendarFeed, team.id)
    return feed if feed is not None and feed.created_at >= team.created_at else None


def _feed_fields(feed):
    token = decrypt_mfa_secret(feed.token_encrypted) if feed else None
    return dict(enabled=feed is not None,
                url=f"{settings.frontend_url.rstrip('/')}/api{PUBLIC_PATH}/{token}.ics" if token else None,
                last_fetched_at=feed.last_fetched_at if feed else None)


def _window(start, end):
    # A viewer's six-week grid can span 42 days plus a clock change.
    if not timedelta(0) < end - start <= timedelta(days=43):
        raise HTTPException(422, "Choose a calendar range of up to six weeks.")


@router.get(CALENDAR)
async def read_calendar(section_id: int, start: AwareDatetime, end: AwareDatetime,
                        response: Response, db: Db, user: Viewer):
    """The viewer's month grid and the section's current subscription link."""
    team, access = await _team_for(db, section_id, user, A.may_see_section_calendar)
    _window(start, end)
    now = datetime.now(timezone.utc)
    member_teams = set(await db.scalars(A.teammate_team_ids(user.id)))
    entries = await section_entries(db, team, start, end, now, viewer=user, member_teams=member_teams)
    response.headers.update(NO_STORE)
    return dict(section=team.name, entries=[entry.page_fields() for entry in entries],
                feed=_feed_fields(await _get_feed(db, team)),
                actions=dict(manage_feed=A.may_manage_section_calendar_feed(access)))


@router.get(CALENDAR + "/download.ics", response_class=Response)
async def download_calendar(section_id: int, start: AwareDatetime, end: AwareDatetime, db: Db, user: Viewer):
    """Download the requested month as iCalendar."""
    team, _ = await _team_for(db, section_id, user, A.may_see_section_calendar)
    _window(start, end)
    now = datetime.now(timezone.utc)
    entries = await section_entries(db, team, start, end, now, viewer=user)
    return Response(section_ical(team, entries, now), media_type=MEDIA_TYPE,
                    headers={**NO_STORE, "Content-Disposition": 'attachment; filename="section-calendar.ics"'})


@router.post(CALENDAR + "/feed")
async def issue_feed(section_id: int, response: Response, db: Db, user: Viewer):
    """Create a public link or replace the current link."""
    team, _ = await _team_for(db, section_id, user, A.may_manage_section_calendar_feed, write=True)
    old = await _get_feed(db, team)
    await db.execute(delete(TeamCalendarFeed).where(TeamCalendarFeed.team_id == team.id))
    token = secrets.token_urlsafe(32)
    feed = TeamCalendarFeed(team_id=team.id, token_hash=_token_hash(token), token_encrypted=encrypt_mfa_secret(token),
                            created_at=datetime.now(timezone.utc))
    db.add(feed)
    event = "regenerated" if old else "created"
    record_event(db, f"section_calendar_feed.{event}", user, target_type="team", target_id=team.id,
                 target_label=team.name)
    result = _feed_fields(feed)
    await db.commit()
    response.headers.update(NO_STORE)
    return result


@router.delete(CALENDAR + "/feed", status_code=204)
async def revoke_feed(section_id: int, db: Db, user: Viewer):
    """Turn off the current public link."""
    team, _ = await _team_for(db, section_id, user, A.may_manage_section_calendar_feed, write=True)
    removed = await db.execute(delete(TeamCalendarFeed).where(TeamCalendarFeed.team_id == team.id))
    if removed.rowcount:
        record_event(db, "section_calendar_feed.revoked", user, target_type="team", target_id=team.id,
                     target_label=team.name)
    await db.commit()
    return Response(status_code=204, headers=NO_STORE)


@public_router.get(PUBLIC_PATH + "/{token}.ics", response_class=Response)
@limiter.shared_limit("120/minute", scope="section_calendar_feed")
async def fetch_feed(request: Request, token: str, db: Db):
    """Fetch a rolling window with only the path token as the credential."""
    digest = _token_hash(token)
    live_team = (Team.kind == "section", Team.archived_at.is_(None))
    team = await db.scalar(select(Team).join(TeamCalendarFeed, TeamCalendarFeed.team_id == Team.id)
                           .where(*live_team, TeamCalendarFeed.token_hash == digest,
                                  TeamCalendarFeed.created_at >= Team.created_at))
    if team is None:
        raise HTTPException(404, headers=NO_STORE)
    now = datetime.now(timezone.utc)
    entries = await section_entries(db, team, now - timedelta(days=7), now + timedelta(days=90), now)
    # A read racing revocation, replacement, or archive must not mark a new link.
    current_team = select(Team.id).where(Team.id == team.id, Team.created_at == team.created_at, *live_team)
    fetched = await db.execute(update(TeamCalendarFeed)
        .where(TeamCalendarFeed.token_hash == digest, TeamCalendarFeed.team_id.in_(current_team))
        .values(last_fetched_at=now))
    if not fetched.rowcount:
        raise HTTPException(404, headers=NO_STORE)
    await db.commit()
    return Response(section_ical(team, entries, now), media_type=MEDIA_TYPE, headers=NO_STORE)
