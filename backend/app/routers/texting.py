"""The site's texting account (app/services/texting.py).

  GET  /texting               who runs the texts and what they are, public, for
                              the pages a phone company or Twilio reads
  POST /texting/webhook/...   replies, and what became of a text, from Twilio
                              alone: each is checked against its signature
  /admin/texting              the settings, which teams have texting, and a check
                              that sends no text (admin mode)

The API key secret and auth token are never sent back: the answer only says
whether each is saved and can still be read.
"""
from datetime import timedelta
from urllib.parse import parse_qsl

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import schemas as S
from app.audit import field_changes, record_event
from app.config import settings
from app.database import get_db
from app.dependencies import get_admin_user, get_current_user_optional
from app.models import Team, TextingSettings, TextMessage, User
from app.services import texting as X
from app.teams import callout_texts as T
from app.teams import texting as TX

router = APIRouter(prefix="/texting", tags=["texting"])
admin_router = APIRouter(prefix="/admin/texting", tags=["admin"])
SECRETS = ("api_key_secret", "auth_token")
SAMPLE_TEAM = "your team"


@router.get("", response_model=S.TextingPublic)
async def about_texts(user: User | None = Depends(get_current_user_optional), db: AsyncSession = Depends(get_db)):
    """For the public pages. Nothing but "open: false" while texting is off.
    The number texts come from is for people who are signed in."""
    site = await X.load_settings(db)
    if not X.signup_open(site):
        return S.TextingPublic(open=False)
    return S.TextingPublic(
        open=True, operator_name=site.operator_name, support_email=site.support_email,
        from_number=site.from_number if user else None,
        notice_text=TX.notice(site, SAMPLE_TEAM)[1],
        code_sample=TX.code_text("Example County ARES", "123456"),
        welcome_sample=TX.welcome_text("Example County ARES"),
        deployment_sample=T.words(
            Team(id=1, name="Example County ARES"), 1, exercise=False, stage="standby",
            title="Coastal storm, Tuesday night", answer_by=X.now() + timedelta(hours=2), zone="America/New_York",
            told_at=X.now() + timedelta(hours=2)))


# ========== FROM TWILIO ==========

MAX_BODY = 64 * 1024
EMPTY = "<Response/>"  # TwiML for "send nothing back"


async def _from_twilio(request, db, path):
    """The form's fields, once it is certain that Twilio sent them about this
    site's account. Everything else is refused alike, before any row is read."""
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_BODY:
            raise HTTPException(413, "Too large.")
    try:
        fields = parse_qsl(body.decode(), keep_blank_values=True, max_num_fields=200)
    except ValueError:
        raise HTTPException(403, "Not allowed.")
    query = f"?{request.url.query}" if request.url.query else ""
    site = await X.load_settings(db)
    found = dict(fields)
    if (site is None or not X.signed_by_twilio(site.auth_token, X.public_url(path) + query, fields,
                                               request.headers.get("X-Twilio-Signature"))
            or found.get("AccountSid") != site.account_sid):
        raise HTTPException(403, "Not allowed.")
    return site, found


@router.post("/webhook/reply", include_in_schema=False)
async def text_received(request: Request, background: BackgroundTasks, db: AsyncSession = Depends(get_db)):
    """A text somebody sent to the site's number."""
    site, found = await _from_twilio(request, db, X.REPLY_PATH)
    sid = found.get("MessageSid") or ""
    if not sid or len(sid) > 34:
        raise HTTPException(403, "Not allowed.")
    # STOP is honored on any number of the account: one the site used before is
    # still in people's phones. Anything else has to be to the number in use.
    if found.get("To") != site.from_number and not T.asks_to_stop(found.get("Body")) and found.get("OptOutType") != "STOP":
        raise HTTPException(403, "Not allowed.")
    prepared = await T.receive(db, sid, found.get("From") or "", found.get("Body") or "", found.get("OptOutType"))
    await db.commit()
    if prepared:
        background.add_task(_send_back, db.bind, prepared)
    return Response(content=EMPTY, media_type="text/xml", background=background)


async def _send_back(bind, prepared):
    async with AsyncSession(bind, expire_on_commit=False) as db:
        await TX.hand_over(db, prepared)


@router.post("/webhook/status", include_in_schema=False)
async def text_reported(request: Request, m: int, db: AsyncSession = Depends(get_db)):
    """What became of a text this site sent. m is its own id, which was in the
    address Twilio signed."""
    _, found = await _from_twilio(request, db, X.STATUS_PATH)
    code = found.get("ErrorCode") or ""
    await T.reported(db, m, found.get("MessageSid"), found.get("MessageStatus"), int(code) if code.isdigit() else None)
    await db.commit()
    return Response(content=EMPTY, media_type="text/xml")


# ========== ADMIN > TEXTING ==========

async def _view(db, row):
    counts = {}
    for team_id, _, _ in (await db.execute(TX.agreed(select(Team.id)))).all():
        counts[team_id] = counts.get(team_id, 0) + 1
    teams = (await db.execute(select(Team.id, Team.name, Team.texting_enabled, Team.texting_limit).where(
        Team.archived_at.is_(None)).order_by(func.lower(Team.name), Team.id))).all()
    start = X.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    sent = dict((await db.execute(select(TextMessage.team_id, func.count(TextMessage.id)).where(
        TextMessage.purpose == "deployment", TextMessage.created_at >= start,
        TextMessage.status.not_in(("failed", "skipped"))).group_by(TextMessage.team_id))).all())
    names = ("account_sid", "api_key_sid", "from_number", "operator_name", "support_email")
    return S.TextingAdmin(
        mode=row.mode if row else "off", monthly_limit=row.monthly_limit if row else 500,
        **{name: getattr(row, name) if row else None for name in names},
        **{f"has_{name}": bool(row and getattr(row, name)) for name in SECRETS},
        missing=X.missing(row), outgoing_off=not settings.email_enabled, sent_this_month=await X.texts_this_month(db),
        reply_url=X.public_url(X.REPLY_PATH) + X.RETRY,
        teams=[S.TextingTeam(id=i, name=n, enabled=e, signed_up=counts.get(i, 0), limit=limit,
                             sent_this_month=sent.get(i, 0)) for i, n, e, limit in teams])


@admin_router.get("", response_model=S.TextingAdmin)
async def read_settings(_: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)):
    return await _view(db, await X.load_settings(db))


@admin_router.put("", response_model=S.TextingAdmin)
async def save_settings(payload: S.TextingSettingsUpdate, admin: User = Depends(get_admin_user),
                        db: AsyncSession = Depends(get_db)):
    """Save what was sent; a field left out keeps its value. Turning texting on
    needs every setting, and sign-ups need the name and address people see."""
    row = await X.load_settings(db, lock=True)
    if row is None:
        row = TextingSettings(id=1, mode="off", monthly_limit=500)
        db.add(row)
    values = payload.model_dump(exclude_unset=True)
    entered = {name: values.pop(name) for name in SECRETS if name in values}
    for name in ("mode", "monthly_limit"):
        if values.get(name, "") is None:
            values.pop(name)
    if values.get("from_number"):
        number = "".join(c for c in values["from_number"] if c.isdigit())
        number = number[1:] if len(number) == 11 and number.startswith("1") else number
        if len(number) != 10:
            raise HTTPException(422, "Enter the Twilio phone number with its area code.")
        values["from_number"] = "+1" + number
    changes = field_changes(row, values, values.keys())
    for name in changes:
        setattr(row, name, values[name])
    for name, secret in entered.items():
        if secret:
            changes[name] = ["(saved)" if getattr(row, name) else "(none)", "(replaced)"]
            setattr(row, name, secret)
    left = X.missing(row)
    if row.mode == "on" and left:
        raise HTTPException(422, f"Fill these in before turning texting on: {', '.join(left)}.")
    if row.mode == "signup" and (not row.operator_name or not row.support_email):
        raise HTTPException(422, "Fill in Run by and Help email first. People see both before they agree.")
    if changes:
        row.updated_at, row.updated_by_id = X.now(), admin.id
        record_event(db, "admin.texting_changed", admin, details={"changes": changes})
    await db.commit()
    return await _view(db, await X.load_settings(db))


@admin_router.put("/teams/{team_id}", response_model=S.TextingAdmin)
async def set_team(team_id: int, payload: S.TextingTeamUpdate, admin: User = Depends(get_admin_user),
                   db: AsyncSession = Depends(get_db)):
    """Let one team use texts, or stop, and set how many deployment texts it
    may send a month. Stopping keeps what its members agreed to."""
    from app.teams.locks import lock_team
    team = await lock_team(db, team_id)
    if team is None:
        raise HTTPException(404, "Team not found.")
    changes = {}
    if payload.enabled is not None and team.texting_enabled != payload.enabled:
        changes["enabled"] = team.texting_enabled = payload.enabled
    if payload.limit is not None and team.texting_limit != payload.limit:
        changes["limit"] = team.texting_limit = payload.limit
    if changes:
        record_event(db, "admin.team_texting_changed", admin, target_type="team", target_id=team.id,
                     target_label=team.name, details=changes)
    await db.commit()
    return await _view(db, await X.load_settings(db))


@admin_router.post("/check", response_model=S.TextingCheck)
async def check_settings(_: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)):
    """Ask Twilio whether the saved settings work. Sends no text."""
    return S.TextingCheck(problems=await X.check(await X.load_settings(db)))
