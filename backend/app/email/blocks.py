"""Stop mailing an address its mail server refuses outright.

A refusal counts only when our SMTP relay rejects that one recipient with a
5xx reply while sending (aiosmtplib's SMTPRecipientRefused). RFC 5321
section 4.2.1 calls 5yz a "Permanent Negative Completion reply", and RFC
3463 section 3.1 says a 5.XXX.XXX permanent failure "is not likely to be
resolved by resending the message in the current form": no such mailbox
(5.1.1), no such domain (5.1.2), mailbox disabled (5.2.1), refused by a
filter (5.7.1). A 4xx reply (greylisting, a full mailbox) never blocks, and
neither does a sign-in, sender or connection error: those are ours.

What this cannot see: a message the relay accepts and the recipient's
server bounces later. That bounce goes to the sender mailbox, not here.

The circuit breaker: more than BREAKER_LIMIT new blocks inside
BREAKER_WINDOW looks like our mail server refusing everyone (a relay or
sender problem), not that many bad addresses, so blocking pauses and the
activity log says so once per window.

Every send passes through base._deliver, which calls skip_if_blocked before
connecting and record_refusals on a refusal. A send the person asked for
(base.send_email(always_send=True): sign-in links, address confirmations,
the profile's test email) skips the check, and lift_after_accepted clears
the block when the relay takes it.
"""
from datetime import datetime, timedelta, timezone
from typing import Optional

from aiosmtplib import SMTPRecipientRefused, SMTPRecipientsRefused
from sqlalchemy import delete, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.audit import record_event
from app.database import AsyncSessionLocal
from app.logger import logger
from app.models import AuditEvent, EmailBlock, User
from app.utils import normalize_email

BREAKER_LIMIT = 5
BREAKER_WINDOW = timedelta(hours=1)
SYSTEM_LABEL = "ECTLogger"


def permanent_refusals(exc: BaseException) -> list[tuple[str, int, str]]:
    """(address, code, reply) for each recipient refused with a 5xx code."""
    if isinstance(exc, SMTPRecipientsRefused):
        refused = exc.recipients
    elif isinstance(exc, SMTPRecipientRefused):
        refused = [exc]
    else:
        return []
    return [
        (normalize_email(r.recipient), r.code, " ".join(str(r.message).split())[:500])
        for r in refused if 500 <= r.code < 600
    ]


async def _account_for(db: AsyncSession, email: str) -> Optional[User]:
    from app.services.account_email import find_user_by_email  # imports app.email via services
    return await find_user_by_email(db, email)


async def skip_if_blocked(to_email: str, subject: str) -> bool:
    """True when the address is blocked; counts the skipped email."""
    email = normalize_email(to_email)
    async with AsyncSessionLocal() as db:
        block = (await db.execute(select(EmailBlock).where(EmailBlock.email == email))).scalar_one_or_none()
        if block is None:
            return False
        block.skipped_count = (block.skipped_count or 0) + 1
        block.last_skipped_at = datetime.now(timezone.utc)
        await db.commit()
    logger.info("EMAIL", f"Skipped email to {email} (blocked after a {block.smtp_code} refusal): {subject}")
    return True


async def record_refusals(exc: BaseException) -> None:
    """Block each address in exc that was refused permanently."""
    refusals = permanent_refusals(exc)
    if not refusals:
        return
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        recent = (await db.execute(
            select(func.count()).select_from(EmailBlock).where(EmailBlock.blocked_at >= now - BREAKER_WINDOW)
        )).scalar_one()
        for email, code, reply in refusals:
            if (await db.execute(select(EmailBlock.id).where(EmailBlock.email == email))).first():
                continue
            if recent >= BREAKER_LIMIT:
                logger.error("EMAIL", f"Not blocking {email}: {recent} addresses blocked in the last hour; "
                                      "check the mail server")
                await _note_pause(db, now, recent)
                continue
            db.add(EmailBlock(email=email, smtp_code=code, smtp_reply=reply, blocked_at=now, skipped_count=0))
            account = await _account_for(db, email)
            record_event(db, "email.blocked", actor_label=SYSTEM_LABEL, target_type="email",
                         target_label=email, subject=account, details={"code": code, "reply": reply})
            recent += 1
            logger.warning("EMAIL", f"Blocked {email} after a {code} refusal: {reply}")
        try:
            await db.commit()
        except IntegrityError:
            # Another send blocked the same address a moment earlier.
            await db.rollback()


async def _note_pause(db: AsyncSession, now: datetime, recent: int) -> None:
    """Record the paused-blocking event once per window."""
    already = (await db.execute(
        select(AuditEvent.id).where(AuditEvent.action == "email.blocking_paused",
                                    AuditEvent.created_at >= now - BREAKER_WINDOW).limit(1)
    )).first()
    if not already:
        record_event(db, "email.blocking_paused", actor_label=SYSTEM_LABEL,
                     details={"blocked_last_hour": recent, "limit": BREAKER_LIMIT})


async def lift_block(db: AsyncSession, email: str, actor: Optional[User], how: str) -> bool:
    """Delete the block on email and log it. The caller commits.

    how: "admin", "test" (the person's own test email was accepted) or
    "accepted" (a sign-in link or confirmation was accepted)."""
    email = normalize_email(email)
    block = (await db.execute(select(EmailBlock).where(EmailBlock.email == email))).scalar_one_or_none()
    if block is None:
        return False
    await db.execute(delete(EmailBlock).where(EmailBlock.id == block.id))
    record_event(db, "email.unblocked", actor, actor_label=None if actor else SYSTEM_LABEL,
                 target_type="email", target_label=email, subject=await _account_for(db, email),
                 details={"how": how, "code": block.smtp_code, "skipped": block.skipped_count or 0})
    return True


async def lift_after_accepted(to_email: str) -> None:
    """The relay took a send the person asked for: lift any block."""
    async with AsyncSessionLocal() as db:
        if await lift_block(db, to_email, None, "accepted"):
            await db.commit()
            logger.info("EMAIL", f"Unblocked {normalize_email(to_email)}: the mail server accepted a sign-in email")


async def block_for(db: AsyncSession, email: Optional[str]) -> Optional[EmailBlock]:
    """The block on an address, if any."""
    if not email:
        return None
    return (await db.execute(
        select(EmailBlock).where(EmailBlock.email == normalize_email(email))
    )).scalar_one_or_none()
