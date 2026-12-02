"""The one lookup for "email every active admin".

Notifications (backup results, security alerts, dependency check, feedback,
change requests) go to accounts that hold the admin role, whether or not an
admin has admin mode open, so this reads the account's role on purpose.
Never copy this query into a caller (Brad: shared logic gets one function).
"""
from typing import List

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserRole


async def active_admin_emails(db: AsyncSession) -> List[str]:
    """Email address of every active admin account, skipping empty ones."""
    result = await db.execute(
        select(User.email).where(
            User.role == UserRole.ADMIN,  # admin-mode-ok: notifications go to the role holders
            User.is_active == True,  # noqa: E712
        )
    )
    return [email for email in result.scalars().all() if email]
