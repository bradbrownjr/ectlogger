"""Addresses whose mail server refused our email outright (app/email/blocks.py).

GET    /email-blocks             admin: every blocked address, and whether blocking is paused
DELETE /email-blocks/{id}        admin: unblock one address
GET    /email-blocks/me          the signed-in person's own block, or null
POST   /email-blocks/me/test     send that person a test email; accepted lifts the block
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

import aiosmtplib
from fastapi import APIRouter, Depends, HTTPException, Request
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.dependencies import get_admin_user, get_current_user
from app.email import blocks
from app.email_service import EmailService
from app.logger import logger
from app.models import AuditEvent, EmailBlock, User
from app.schemas import EmailBlockAccount, EmailBlockList, EmailBlockResponse, EmailTestResult
from app.services.account_email import find_user_by_email

router = APIRouter(prefix="/email-blocks", tags=["email blocks"])
_limiter = Limiter(key_func=get_remote_address)

# How long Admin keeps showing that blocking paused, so an admin who looks
# the next day still sees it.
PAUSE_NOTICE = timedelta(hours=24)


@router.get("", response_model=EmailBlockList)
async def list_blocks(
    current_user: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Every blocked address, newest first, with the account it belongs to."""
    rows = (await db.execute(select(EmailBlock).order_by(EmailBlock.blocked_at.desc()))).scalars().all()
    out = []
    for block in rows:
        item = EmailBlockResponse.model_validate(block)
        account = await find_user_by_email(db, block.email)
        if account is not None:
            item.account = EmailBlockAccount(id=account.id, callsign=account.callsign, name=account.name)
        out.append(item)
    paused_at = (await db.execute(
        select(AuditEvent.created_at)
        .where(AuditEvent.action == "email.blocking_paused",
               AuditEvent.created_at >= datetime.now(timezone.utc) - PAUSE_NOTICE)
        .order_by(AuditEvent.created_at.desc()).limit(1)
    )).scalar_one_or_none()
    return EmailBlockList(blocks=out, paused_at=paused_at)


@router.delete("/{block_id}", status_code=204)
async def unblock(
    block_id: int,
    current_user: User = Depends(get_admin_user),
    db: AsyncSession = Depends(get_db),
):
    """Send to this address again. Logged as email.unblocked."""
    block = await db.get(EmailBlock, block_id)
    if block is None:
        raise HTTPException(status_code=404, detail="That address isn't blocked.")
    await blocks.lift_block(db, block.email, current_user, "admin")
    await db.commit()


@router.get("/me", response_model=Optional[EmailBlockResponse])
async def my_block(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """The block on the signed-in person's own address, or null."""
    block = await blocks.block_for(db, current_user.email)
    return EmailBlockResponse.model_validate(block) if block else None


@router.post("/me/test", response_model=EmailTestResult)
@_limiter.limit("3/hour")
async def send_test(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Send a test email to a blocked address. If the mail server accepts it,
    the block is lifted (base.send_email always_send); if it refuses again,
    the block stays and the reply is returned."""
    block = await blocks.block_for(db, current_user.email)
    if block is None:
        raise HTTPException(status_code=400, detail="Email to your address isn't blocked.")
    await db.commit()  # end this session's read before the send writes from its own
    try:
        await EmailService.send_test_email(current_user.email)
    except (aiosmtplib.SMTPRecipientRefused, aiosmtplib.SMTPRecipientsRefused) as e:
        refusals = blocks.permanent_refusals(e)
        reply = refusals[0][2] if refusals else str(e)
        return EmailTestResult(delivered=False, message=f"Your mail server refused it again: {reply}")
    except Exception as e:
        logger.error("EMAIL", f"Test email to {current_user.email} failed: {type(e).__name__}: {e}")
        raise HTTPException(status_code=503, detail="Couldn't reach our mail server. Try again later.")
    if await blocks.block_for(db, current_user.email) is not None:
        # Nothing reached the mail server: email is switched off here
        # (base._send_suppressed), so there is no answer either way.
        return EmailTestResult(delivered=False, message="Email is switched off on this server, so no test was sent.")
    return EmailTestResult(delivered=True, message="Your mail server accepted it. You'll get email from us again.")
