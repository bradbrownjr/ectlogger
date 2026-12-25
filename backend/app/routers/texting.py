"""The site's texting account (app/services/texting.py).

  GET  /texting               who runs the texts and what they are, public, for
                              the pages a phone company or Twilio reads
  /admin/texting              the settings, which teams have texting, and a check
                              that sends no text (admin mode)

The API key secret and auth token are never sent back: the answer only says
whether each is saved and can still be read.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import schemas as S
from app.audit import field_changes, record_event
from app.config import settings
from app.database import get_db
from app.dependencies import get_admin_user
from app.models import Team, TextingSettings, User
from app.services import texting as X
from app.teams import texting as TX

router = APIRouter(prefix="/texting", tags=["texting"])
admin_router = APIRouter(prefix="/admin/texting", tags=["admin"])
SECRETS = ("api_key_secret", "auth_token")
SAMPLE_TEAM = "your team"


@router.get("", response_model=S.TextingPublic)
async def about_texts(db: AsyncSession = Depends(get_db)):
    """For the public pages. Nothing but "open: false" while texting is off."""
    site = await X.load_settings(db)
    if not X.signup_open(site):
        return S.TextingPublic(open=False)
    return S.TextingPublic(
        open=True, operator_name=site.operator_name, support_email=site.support_email, from_number=site.from_number,
        notice_text=TX.notice(site, SAMPLE_TEAM)[1],
        code_sample=TX.code_text("Example County ARES", "123456"),
        welcome_sample=TX.welcome_text("Example County ARES"))


# ========== ADMIN > TEXTING ==========

async def _view(db, row):
    counts = {}
    for team_id, _, _ in (await db.execute(TX.agreed(select(Team.id)))).all():
        counts[team_id] = counts.get(team_id, 0) + 1
    teams = (await db.execute(select(Team.id, Team.name, Team.texting_enabled).where(Team.archived_at.is_(None))
                              .order_by(func.lower(Team.name), Team.id))).all()
    names = ("account_sid", "api_key_sid", "from_number", "operator_name", "support_email")
    return S.TextingAdmin(
        mode=row.mode if row else "off", monthly_limit=row.monthly_limit if row else 500,
        **{name: getattr(row, name) if row else None for name in names},
        **{f"has_{name}": bool(row and getattr(row, name)) for name in SECRETS},
        missing=X.missing(row), outgoing_off=not settings.email_enabled, sent_this_month=await X.texts_this_month(db),
        teams=[S.TextingTeam(id=i, name=n, enabled=e, signed_up=counts.get(i, 0)) for i, n, e in teams])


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
    """Let one team's members sign up, or stop. Stopping keeps what they agreed to."""
    from app.teams.locks import lock_team
    team = await lock_team(db, team_id)
    if team is None:
        raise HTTPException(404, "Team not found.")
    if team.texting_enabled != payload.enabled:
        team.texting_enabled = payload.enabled
        record_event(db, "admin.team_texting_changed", admin, target_type="team", target_id=team.id,
                     target_label=team.name, details={"enabled": payload.enabled})
    await db.commit()
    return await _view(db, await X.load_settings(db))


@admin_router.post("/check", response_model=S.TextingCheck)
async def check_settings(_: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)):
    """Ask Twilio whether the saved settings work. Sends no text."""
    return S.TextingCheck(problems=await X.check(await X.load_settings(db)))
