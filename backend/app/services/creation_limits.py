"""Anti-spam limits on creating a schedule or a team.

One check for both (M1-8): the account-age and net-participation minimums and
the admin early access (``User.schedule_age_bypass``) are the same settings,
and the daily limit is the same number counted separately for each. The setting
and column names still say "schedule" from when schedules were all it covered.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional

from fastapi import HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import InstrumentedAttribute

from app.models import AppSettings, CheckIn, NetTemplate, Team, User
from app.permissions import is_admin
from app.services.demo_nets import not_on_demo_net
from app.utils import user_callsigns

# Code sent in a 403's detail when the account-age or net-participation
# requirement refused. The app keys off it to offer "Request early access"
# (POST /templates/early-access-request), for schedules and teams alike. The
# daily limit does not carry it, since early access does not lift that limit.
SCHEDULE_REQUIREMENTS_NOT_MET = "schedule_requirements_not_met"


@dataclass(frozen=True)
class CreationKind:
    """What is being created: the word the messages use, and the columns that
    say who created one and when."""
    noun: str
    creator_column: InstrumentedAttribute
    created_column: InstrumentedAttribute


SCHEDULES = CreationKind("schedules", NetTemplate.owner_id, NetTemplate.created_at)
# created_by_id, not the team administrator grant: handing a team to someone
# else or archiving it does not free a slot in the daily limit.
TEAMS = CreationKind("teams", Team.created_by_id, Team.created_at)


@dataclass
class CreationEligibility:
    """Outcome of check_creation_eligibility.

    ``early_access_would_help`` is True when the refusal is one an admin's
    early access (User.schedule_age_bypass) clears: account age or net
    participation, never the daily limit. The counts and minimums are filled in
    for every non-admin so the early access request email can quote them.
    """
    eligible: bool
    message: str = ""
    early_access_would_help: bool = False
    account_age_days: int = 0
    min_age_days: int = 0
    nets_participated: int = 0
    min_participations: int = 0


class CreationEligibilityResponse(BaseModel):
    eligible: bool
    message: str = ""
    # SCHEDULE_REQUIREMENTS_NOT_MET when early access would lift the refusal
    # (the same code the create endpoint's 403 carries), else None.
    code: Optional[str] = None


def _count(number, word):
    return f"{number} {word if number == 1 else word + 's'}"


async def count_nets_participated(db: AsyncSession, user: User) -> int:
    """Distinct nets this user has checked into, under any of their callsigns.

    Matches by callsign like the profile's own net count (utils.user_callsigns),
    so a station logged by voice before registering still counts.
    """
    callsigns = user_callsigns(user)
    if not callsigns:
        return 0
    # Demo nets don't count: checking into your own throwaway net must not
    # meet the participation requirement (services/demo_nets.py).
    result = await db.execute(
        select(func.count(func.distinct(CheckIn.net_id)))
        .where(CheckIn.callsign.in_(callsigns))
        .where(not_on_demo_net(CheckIn.net_id))
    )
    return result.scalar() or 0


async def check_creation_eligibility(db: AsyncSession, user: User, kind: CreationKind) -> CreationEligibility:
    """Check if user is eligible to create a *kind* based on app settings.

    Admins bypass all checks. Early access (``schedule_age_bypass``) bypasses
    the account-age and participation requirements but not the daily limit.
    """
    if is_admin(user):
        return CreationEligibility(eligible=True)

    result = await db.execute(select(AppSettings).where(AppSettings.id == 1))
    settings = result.scalar_one_or_none()

    if not settings:
        min_age_days = 7
        min_participations = 1
        max_per_day = 5
    else:
        min_age_days = settings.schedule_min_account_age_days if settings.schedule_min_account_age_days is not None else 7
        min_participations = settings.schedule_min_net_participations if settings.schedule_min_net_participations is not None else 1
        max_per_day = settings.schedule_max_per_day if settings.schedule_max_per_day is not None else 5

    account_age_days = 0
    if user.created_at:
        account_age_days = (datetime.now(timezone.utc) - user.created_at.replace(tzinfo=timezone.utc)).days
    outcome = CreationEligibility(
        eligible=True,
        account_age_days=account_age_days,
        min_age_days=min_age_days,
        nets_participated=await count_nets_participated(db, user),
        min_participations=min_participations,
    )

    if not user.schedule_age_bypass:
        if min_age_days > 0 and user.created_at and account_age_days < min_age_days:
            days_remaining = min_age_days - account_age_days
            outcome.eligible = False
            outcome.early_access_would_help = True
            outcome.message = f"Your account must be at least {_count(min_age_days, 'day')} old to create {kind.noun}. Please wait {_count(days_remaining, 'more day')}."
            return outcome

        if min_participations > 0 and outcome.nets_participated < min_participations:
            outcome.eligible = False
            outcome.early_access_would_help = True
            outcome.message = f"You must participate in at least {_count(min_participations, 'net')} before creating {kind.noun}. You have participated in {outcome.nets_participated}."
            return outcome

    if max_per_day > 0:
        today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        created_today_result = await db.execute(
            select(func.count(kind.created_column))
            .where(kind.creator_column == user.id)
            .where(kind.created_column >= today_start)
        )
        created_today = created_today_result.scalar() or 0
        if created_today >= max_per_day:
            outcome.eligible = False
            outcome.message = f"You have reached the daily limit of {max_per_day} {kind.noun}. Please try again tomorrow."

    return outcome


async def require_creation_eligibility(db: AsyncSession, user: User, kind: CreationKind) -> None:
    """The create endpoints' refusal: 403 with {code, message} when early
    access would lift it, and with the message alone for the daily limit."""
    outcome = await check_creation_eligibility(db, user, kind)
    if outcome.eligible:
        return
    if outcome.early_access_would_help:
        raise HTTPException(status_code=403, detail={
            "code": SCHEDULE_REQUIREMENTS_NOT_MET,
            "message": outcome.message,
        })
    raise HTTPException(status_code=403, detail=outcome.message)


async def creation_eligibility_response(db: AsyncSession, user: User, kind: CreationKind) -> CreationEligibilityResponse:
    """What an eligibility endpoint answers, asked before the form is filled in."""
    outcome = await check_creation_eligibility(db, user, kind)
    return CreationEligibilityResponse(
        eligible=outcome.eligible,
        message=outcome.message,
        code=SCHEDULE_REQUIREMENTS_NOT_MET if outcome.early_access_would_help else None,
    )
