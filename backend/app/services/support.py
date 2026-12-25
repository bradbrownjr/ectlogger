"""The Support page's settings (routers/support.py)."""
from sqlalchemy import select

from app.models import SupportSettings


async def takes_donations(db) -> bool:
    """Whether the Support page is open, for whatever links to it."""
    return bool(await db.scalar(select(SupportSettings.kofi_name).where(SupportSettings.id == 1)))
