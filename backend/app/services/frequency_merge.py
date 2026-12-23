"""Merging one shared frequency entry into another (admin only,
routers/frequencies.py MERGE FREQUENCIES).

Frequencies are one list shared by every net and schedule
(models.Frequency). Someone who may not edit an entry adds a near-copy
instead: on production #35 "146.700 FM K1JEK - Northwood, NH" had no offset
or tone, and #50, added later by another operator, was the same repeater
with -0.600 and 88.5. check_duplicate_frequency can't refuse that, because
entries that differ in offset or tone are different repeaters (issue #14).
An admin folds the copy into the entry to keep: everything that used the
copy uses the kept entry, the kept entry takes the field values the admin
picked, and the copy is deleted.

What moves is found from the models, not listed by hand: every column with
a foreign key to frequencies.id (frequency_columns()), the way
services/account_merge.py finds account references, so a table added later
is merged with no change here. Where moving a row would give something a
second copy of the kept entry (a net listing both entries, a radio plan line
for each), the kept entry's row stays and the copy's row is deleted. "Second
copy" means a unique constraint on the table (read from the models) or, for
the association tables that have none, SOFT_UNIQUE below.

Three Text columns hold frequency ids as JSON lists, with no foreign key:
JSON_ID_COLUMNS. tests/test_frequency_merge.py fails if a model gains
another Text column named for frequencies that isn't listed there.

A team radio plan's line moves by its foreign key like any other, and keeps
its own copy of the channel's settings (TeamRadioPlanEntry.channel) exactly
as adopted.
"""
import json
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from sqlalchemy import and_, delete, exists, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import Base
from app.models import CheckInRevision, Frequency

# Tables with no unique constraint that still hold one row per frequency
# per key: a net listing the same entry twice would show it twice. Key
# columns besides the frequency column.
SOFT_UNIQUE: Dict[Tuple[str, str], Tuple[str, ...]] = {
    ("net_frequencies", "frequency_id"): ("net_id",),
    ("net_template_frequencies", "frequency_id"): ("template_id",),
}

# Text columns holding a JSON list of frequency ids. No foreign key, so
# they are rewritten by name.
JSON_ID_COLUMNS: Tuple[Tuple[str, str], ...] = (
    ("nets", "coverage_excluded_frequency_ids"),
    ("net_templates", "coverage_excluded_frequency_ids"),
    ("check_ins", "available_frequencies"),
)

# The entry's own fields the admin picks between, in the dialog's order.
# Everything a person can tell two entries apart by.
MERGE_FIELDS = ("frequency", "mode", "network", "talkgroup", "description",
                "offset", "tx_tone", "rx_tone", "bandwidth")

# What the preview calls each reference; anything else is named from its table.
LABELS = {
    ("net_frequencies", "frequency_id"): "Nets",
    ("net_template_frequencies", "frequency_id"): "Schedules",
    ("nets", "active_frequency_id"): "Nets with it as the active frequency",
    ("check_ins", "frequency_id"): "Check-ins",
    ("channel_plan_entries", "frequency_id"): "ICS-205 radio plan lines",
    ("net_roles", "active_frequency_id"): "Net control stations on it",
    ("coverage_sites", "frequency_id"): "Coverage sites",
    ("coverage_contacts", "frequency_id"): "Coverage contacts",
    ("station_channel_marks", "frequency_id"): "Channels marked offline",
    ("can_hear_reports", "frequency_id"): "Can-hear reports",
    ("team_radio_plan_entries", "frequency_id"): "Team radio plan lines",
    ("nets", "coverage_excluded_frequency_ids"): "Nets not collecting coverage on it",
    ("net_templates", "coverage_excluded_frequency_ids"): "Schedules not collecting coverage on it",
    ("check_ins", "available_frequencies"): "Check-ins listing it as available",
}


_MHZ = re.compile(r"^(\d+(?:\.\d*)?|\.\d+)\s*(?:mhz)?$")


def duplicate_key(freq) -> Optional[tuple]:
    """What two possible duplicates share: the same frequency and mode, or
    for an entry with no frequency, the same network, talkgroup and mode.

    The frequency is compared as a number where it is one, so "053.610"
    and "53.610", or "146.73" and "146.730", match (check_duplicate_frequency
    compares the text, which is right for refusing an entry but misses
    these). Only a hint for the admin: two repeaters far apart share a
    frequency too, and the admin decides. None when there is nothing to
    compare."""
    mode = (freq.mode or "").strip().lower()
    text = (freq.frequency or "").strip().lower()
    if text:
        number = _MHZ.match(text)
        return ("frequency", f"{float(number.group(1)):.4f}" if number else text, mode)
    network = (freq.network or "").strip().lower()
    if not network:
        return None
    return ("network", network, (freq.talkgroup or "").strip().lower(), mode)


def possible_duplicates(frequencies) -> Dict[int, List[int]]:
    """{id: [ids of the other entries sharing its duplicate_key]}, for the
    entries that have any."""
    groups: Dict[tuple, List[int]] = {}
    for f in frequencies:
        key = duplicate_key(f)
        if key is not None:
            groups.setdefault(key, []).append(f.id)
    return {i: [o for o in ids if o != i] for ids in groups.values() if len(ids) > 1 for i in ids}


@dataclass
class FrequencyColumn:
    table: str
    column: str
    unique_keys: List[Tuple[str, ...]]  # other columns of each one-per-frequency rule


def frequency_columns() -> List[FrequencyColumn]:
    """Every column holding a frequencies.id, with the rules that make a
    moved row a duplicate."""
    found = []
    for table in Base.metadata.sorted_tables:
        if table.name == "frequencies":
            continue
        uniques = [tuple(c.name for c in con.columns) for con in table.constraints
                   if con.__class__.__name__ == "UniqueConstraint"]
        uniques += [tuple(c.name for c in ix.columns) for ix in table.indexes if ix.unique]
        for column in table.columns:
            if not any(fk.column.table.name == "frequencies" for fk in column.foreign_keys):
                continue
            keys = {tuple(c for c in u if c != column.name) for u in uniques if column.name in u}
            if (table.name, column.name) in SOFT_UNIQUE:
                keys.add(SOFT_UNIQUE[(table.name, column.name)])
            found.append(FrequencyColumn(table.name, column.name, sorted(keys)))
    return found


def _label(table: str, column: str) -> str:
    if (table, column) in LABELS:
        return LABELS[(table, column)]
    return table.replace("_", " ").capitalize()


def _json_ids(value) -> Optional[list]:
    """The id list stored in a JSON column, or None when it isn't one."""
    try:
        parsed = json.loads(value) if value else []
    except (json.JSONDecodeError, TypeError):
        return None
    return parsed if isinstance(parsed, list) else None


def _is_id(value, frequency_id: int) -> bool:
    """value is frequency_id, stored as a number or a numeric string."""
    return not isinstance(value, bool) and str(value).strip() == str(frequency_id)


async def _json_rows(db: AsyncSession, table_name: str, column_name: str, frequency_id: int):
    """(primary key, id list) for each row whose JSON list names frequency_id."""
    table = Base.metadata.tables[table_name]
    pk = list(table.primary_key.columns)[0]
    col = table.c[column_name]
    rows = []
    # LIKE narrows the scan; the parsed list decides.
    for row_id, value in (await db.execute(
        select(pk, col).where(col.like(f"%{frequency_id}%"))
    )).all():
        ids = _json_ids(value)
        if ids is not None and any(_is_id(i, frequency_id) for i in ids):
            rows.append((row_id, ids))
    return rows


async def uses(db: AsyncSession, frequency_id: int) -> List[dict]:
    """Where an entry is used: [{label, count}], biggest first. Counts rows,
    except Nets and Schedules, which count distinct nets and schedules."""
    rows = []
    for fc in frequency_columns():
        table = Base.metadata.tables[fc.table]
        col = table.c[fc.column]
        if (fc.table, fc.column) in SOFT_UNIQUE:
            key = table.c[SOFT_UNIQUE[(fc.table, fc.column)][0]]
            count = (await db.execute(
                select(func.count(func.distinct(key))).where(col == frequency_id)
            )).scalar_one()
        else:
            count = (await db.execute(
                select(func.count()).select_from(table).where(col == frequency_id)
            )).scalar_one()
        if count:
            rows.append({"label": _label(fc.table, fc.column), "count": count})
    for table_name, column_name in JSON_ID_COLUMNS:
        count = len(await _json_rows(db, table_name, column_name, frequency_id))
        if count:
            rows.append({"label": _label(table_name, column_name), "count": count})
    return sorted(rows, key=lambda r: (-r["count"], r["label"]))


async def in_correction_history(db: AsyncSession, frequency_id: int) -> bool:
    """Whether a saved log correction snapshot names the entry."""
    revisions = (await db.execute(select(CheckInRevision).where(
        CheckInRevision.before.like(f"%{frequency_id}%") | CheckInRevision.after.like(f"%{frequency_id}%")
    ))).scalars().all()
    for rev in revisions:
        for raw in (rev.before, rev.after):
            snap = json.loads(raw) if raw else {}
            ids = _json_ids(snap.get("available_frequencies")) or []
            if _is_id(snap.get("frequency_id"), frequency_id) or any(_is_id(i, frequency_id) for i in ids):
                return True
    return False


def merged_values(keep: Frequency, drop: Frequency, choices: Dict[str, str]) -> Dict[str, Optional[str]]:
    """The kept entry's fields after the merge. choices maps a MERGE_FIELDS
    name to "keep" or "drop". A field left out keeps the kept entry's value,
    unless that is blank and the dropped entry has one (as the account merge
    fills blanks), so keeping an old entry doesn't lose a newer copy's offset
    and tone."""
    def blank(v) -> bool:
        return v is None or (isinstance(v, str) and v.strip() == "")

    def side(f: str) -> Frequency:
        if f in choices:
            return drop if choices[f] == "drop" else keep
        return drop if blank(getattr(keep, f)) and not blank(getattr(drop, f)) else keep

    return {f: getattr(side(f), f) for f in MERGE_FIELDS}


async def merge_frequencies(db: AsyncSession, keep: Frequency, drop: Frequency,
                            values: Dict[str, Optional[str]]) -> None:
    """Point everything that uses drop at keep, give keep *values* (already
    validated by the caller), and delete drop. Does not commit, so the
    caller's activity-log entry lands in the same transaction."""
    kid, did = keep.id, drop.id

    for fc in frequency_columns():
        table = Base.metadata.tables[fc.table]
        col = table.c[fc.column]
        # Keep's row stays: drop each of drop's rows that keep already has
        # an equivalent of. A null key column never matches (as in a unique
        # constraint), so a schedule's radio plan line never collides with
        # a net's.
        for key in fc.unique_keys:
            other = table.alias("other")
            await db.execute(delete(table).where(
                col == did,
                exists().where(and_(other.c[fc.column] == kid, *[other.c[k] == table.c[k] for k in key])),
            ).execution_options(synchronize_session=False))
        await db.execute(update(table).where(col == did).values({fc.column: kid})
                         .execution_options(synchronize_session=False))

    for table_name, column_name in JSON_ID_COLUMNS:
        table = Base.metadata.tables[table_name]
        pk = list(table.primary_key.columns)[0]
        for row_id, ids in await _json_rows(db, table_name, column_name, did):
            rewritten = list(dict.fromkeys(kid if _is_id(i, did) or _is_id(i, kid) else i for i in ids))
            await db.execute(update(table).where(pk == row_id).values({column_name: json.dumps(rewritten)})
                             .execution_options(synchronize_session=False))

    # Saved correction snapshots (services/log_corrections.py) are copies of
    # check-in rows, so their frequency references move too. A merge folds two
    # copies of one repeater together; it is not a correction of anyone's log
    # and records no revision.
    snapshots = (await db.execute(select(CheckInRevision).where(
        CheckInRevision.before.like(f"%{did}%") | CheckInRevision.after.like(f"%{did}%")
    ))).scalars().all()
    for rev in snapshots:
        for attr in ("before", "after"):
            raw = getattr(rev, attr)
            if not raw:
                continue
            snap = json.loads(raw)
            if _is_id(snap.get("frequency_id"), did):
                snap["frequency_id"] = kid
            ids = _json_ids(snap.get("available_frequencies"))
            if ids and any(_is_id(i, did) for i in ids):
                snap["available_frequencies"] = json.dumps(
                    list(dict.fromkeys(kid if _is_id(i, did) or _is_id(i, kid) else i for i in ids)))
            setattr(rev, attr, json.dumps(snap))

    for field, value in values.items():
        setattr(keep, field, value)
    await db.execute(delete(Frequency).where(Frequency.id == did).execution_options(synchronize_session=False))
    db.expunge(drop)
    await db.flush()
