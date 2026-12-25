"""The Support page: what the site costs to run, and donations on Ko-fi.

  GET  /support                          for anyone; {"open": false} until an
                                         administrator saves a Ko-fi page name
  /admin/support                         the page's settings and costs, and what
                                         came in by month (admin mode)

The site contacts nobody: the page only links to Ko-fi, and an administrator
types in each month's total. No donor's name, email or message is kept.
"""
import re
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app import schemas as S
from app.audit import field_changes, record_event
from app.database import get_db
from app.dependencies import get_admin_user
from app.models import SupportCost, SupportDonation, SupportSettings, User

router = APIRouter(prefix="/support", tags=["support"])
admin_router = APIRouter(prefix="/admin/support", tags=["admin"])

# Unverified: Ko-fi's own rule for page names could not be read (it refuses automated requests, 2026-12-25).
# Letters, digits and underscore is what its page addresses are seen to use.
KOFI = re.compile(r"(?:(?:https?://)?(?:www\.)?ko-fi\.com/)?([A-Za-z0-9_]{1,50})/?", re.IGNORECASE | re.ASCII)
MONTH = re.compile(r"20[0-9]{2}-(0[1-9]|1[0-2])", re.ASCII)


async def load_support(db):
    """The one settings row, or None before anyone has saved it."""
    return await db.get(SupportSettings, 1)


async def _costs(db):
    return (await db.scalars(select(SupportCost).order_by(SupportCost.position, SupportCost.id))).all()


def _donations():
    return select(SupportDonation).order_by(SupportDonation.month.desc())


@router.get("", response_model=S.SupportPublic, response_model_exclude_none=True)
async def about_support(db: AsyncSession = Depends(get_db)):
    row = await load_support(db)
    if row is None or not row.kofi_name:
        return S.SupportPublic(open=False)
    return S.SupportPublic(open=True, kofi_name=row.kofi_name, message=row.message, currency=row.currency,
                           costs=await _costs(db), donations=(await db.scalars(_donations().limit(12))).all())


# ========== ADMIN > SUPPORT ==========

async def _view(db):
    row = await load_support(db)
    return S.SupportAdmin(
        kofi_name=row.kofi_name if row else None, message=row.message if row else None,
        currency=row.currency if row else "USD",
        costs=await _costs(db), donations=(await db.scalars(_donations())).all())


def _cost_line(cost):
    """For the activity log: "Server 12.00 a month (Linode)"."""
    return f"{cost.name} {_amount(cost.amount_cents)} a {cost.per}" + (f" ({cost.note})" if cost.note else "")


def _amount(cents):
    return f"{cents // 100}.{cents % 100:02d}"


@admin_router.get("", response_model=S.SupportAdmin)
async def read_support(_: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)):
    return await _view(db)


@admin_router.put("", response_model=S.SupportAdmin)
async def save_support(payload: S.SupportUpdate, admin: User = Depends(get_admin_user),
                       db: AsyncSession = Depends(get_db)):
    """Save the page's settings and its costs together."""
    name = None
    if payload.kofi_name:
        found = KOFI.fullmatch(payload.kofi_name)
        if found is None:
            raise HTTPException(422, "Enter the name of your Ko-fi page, or its address, such as https://ko-fi.com/example.")
        name = found[1]
    row = await load_support(db)
    if row is None:
        row = SupportSettings(id=1, message="", currency="USD")
        db.add(row)
    values = dict(kofi_name=name, message=payload.message, currency=payload.currency)
    changes = field_changes(row, values, values)
    for field, value in values.items():
        setattr(row, field, value)
    before, after = [_cost_line(c) for c in await _costs(db)], [_cost_line(c) for c in payload.costs]
    if before != after:
        changes["costs"] = [before, after]
        await db.execute(delete(SupportCost))
        db.add_all(SupportCost(**{**cost.model_dump(), "note": cost.note or None}, position=i)
                   for i, cost in enumerate(payload.costs))
    if changes:
        row.updated_at, row.updated_by_id = datetime.now(timezone.utc), admin.id
        record_event(db, "admin.support_changed", admin, details={"changes": changes})
    await db.commit()
    return await _view(db)


async def _set_month(db, admin, month, cents):
    if not MONTH.fullmatch(month):
        raise HTTPException(422, "Give the month as 2026-12.")
    row = await db.scalar(select(SupportDonation).where(SupportDonation.month == month))
    before = row.amount_cents if row else None
    if cents == before:
        return await _view(db)
    if cents is None:
        await db.delete(row)
    elif row:
        row.amount_cents = cents
    else:
        db.add(SupportDonation(month=month, amount_cents=cents))
    record_event(db, "admin.support_changed", admin, details={"changes": {
        f"donations {month}": [None if v is None else _amount(v) for v in (before, cents)]}})
    try:
        await db.commit()
    except IntegrityError:  # two people entering the same month for the first time
        await db.rollback()
        raise HTTPException(409, "Someone else just saved that month. Load the page again.")
    return await _view(db)


@admin_router.put("/donations/{month}", response_model=S.SupportAdmin)
async def save_month(month: str, payload: S.SupportMonthUpdate, admin: User = Depends(get_admin_user),
                     db: AsyncSession = Depends(get_db)):
    """What came in that month. Saving a month again replaces it."""
    # 14 hours ahead, so the month has started wherever the administrator is.
    if month > (datetime.now(timezone.utc) + timedelta(hours=14)).strftime("%Y-%m"):
        raise HTTPException(422, "That month hasn't started yet.")
    return await _set_month(db, admin, month, payload.amount_cents)


@admin_router.delete("/donations/{month}", response_model=S.SupportAdmin)
async def remove_month(month: str, admin: User = Depends(get_admin_user), db: AsyncSession = Depends(get_db)):
    return await _set_month(db, admin, month, None)
