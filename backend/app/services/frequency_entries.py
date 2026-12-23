"""Adding an entry to the shared frequency list: the duplicate check and the
row it creates. One copy, used by POST /frequencies (routers/frequencies.py)
and the radio plan import (teams/imports/radio_plans.py).
"""
from typing import Iterable, Optional

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Frequency
from app.schemas import FrequencyCreate


def _same(column, value: Optional[str], fold: bool = False):
    """column equals value, with None and "" alike; *fold* also ignores case
    and surrounding spaces (the description)."""
    value = (value or "").strip()
    stored = func.trim(func.coalesce(column, ""))
    if fold:
        return func.lower(stored) == value.lower()
    return stored == value


async def check_duplicate_frequency(
    db: AsyncSession, data: FrequencyCreate, exclude_id: Optional[int] = None,
    exclude_ids: Iterable[int] = (),
) -> Optional[Frequency]:
    """Return an entry identical to *data*, or None.

    Identical means every field a person can tell two entries apart by:
    frequency, mode, network, talkgroup, description, offset and both tones.
    Repeaters far apart share frequencies, so two entries on 147.090 FM with
    different names or tones are different repeaters. Until 2026-11-17 the
    description, offset and tones weren't compared, so the second repeater on
    a frequency was refused as a duplicate (issue #14).
    """
    conditions = [
        _same(Frequency.frequency, data.frequency),
        Frequency.mode == data.mode,
        _same(Frequency.network, data.network),
        _same(Frequency.talkgroup, data.talkgroup),
        _same(Frequency.description, data.description, fold=True),
        _same(Frequency.offset, data.offset),
        _same(Frequency.tx_tone, data.tx_tone),
        _same(Frequency.rx_tone, data.rx_tone),
    ]
    excluded = set(exclude_ids) | ({exclude_id} if exclude_id is not None else set())
    if excluded:
        conditions.append(Frequency.id.not_in(excluded))
    return (await db.execute(select(Frequency).where(*conditions).limit(1))).scalars().first()


async def new_frequency(db: AsyncSession, data: FrequencyCreate, user_id: int) -> Frequency:
    """Add the entry, recording who added it. The caller checks for a
    duplicate first and commits."""
    frequency = Frequency(
        frequency=data.frequency,
        mode=data.mode,
        network=data.network,
        talkgroup=data.talkgroup,
        description=data.description,
        offset=data.offset,
        tx_tone=data.tx_tone,
        rx_tone=data.rx_tone,
        bandwidth=data.bandwidth,
        created_by_id=user_id,
    )
    db.add(frequency)
    await db.flush()
    return frequency
