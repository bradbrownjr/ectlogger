"""Team announcements (app/teams/announcements.py)."""
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query, Response

from app import schemas as S
from app.routers.teams_core import Db, Viewer, _team_for
from app.teams import access as A, announcements as N

router = APIRouter()
ALL = "/{team_id}/announcements"
ONE = ALL + "/{announcement_id}"


@router.get("/announcements-now", response_model=list[S.AnnouncementNow])
async def announcements_now(db: Db, user: Viewer):
    """The ones to show this person in the app now, on any of their teams."""
    return await N.in_the_app(db, user) if user is not None else []


@router.get(ALL, response_model=S.AnnouncementPage)
async def list_announcements(team_id: int, db: Db, user: Viewer, before: int | None = Query(default=None, gt=0)):
    """Newest first, 50 at a time. A member gets the ones sent to them."""
    _, access = await _team_for(db, team_id, user, A.may_see_callouts)
    return await N.page(db, access, before)


@router.post(ALL, response_model=S.AnnouncementPage, status_code=201)
async def send_announcement(team_id: int, data: S.AnnouncementSend, db: Db, user: Viewer, background: BackgroundTasks):
    """Tell people something. Those with an account are emailed the whole message."""
    team, access = await _team_for(db, team_id, user, A.may_open_callouts, write=True)
    row = await N.send(db, team, access, user, data)
    N.schedule_emails(background, db, row.id)
    await db.commit()
    return await N.page(db, access, None)


@router.delete(ONE, status_code=204)
async def delete_announcement(team_id: int, announcement_id: int, db: Db, user: Viewer):
    """Take it out of the app. Emails already sent stay sent."""
    team, access = await _team_for(db, team_id, user, A.may_open_callouts, write=True)
    await N.delete(db, team, access, user, announcement_id)
    await db.commit()
    return Response(status_code=204)


@router.post(ONE + "/hide", status_code=204)
async def hide_announcement(team_id: int, announcement_id: int, db: Db, user: Viewer):
    """Stop showing it to this person. Nobody is told."""
    if user is None:
        raise HTTPException(404, N.MISSING)
    await N.hide(db, user, team_id, announcement_id)
    await db.commit()
    return Response(status_code=204)
