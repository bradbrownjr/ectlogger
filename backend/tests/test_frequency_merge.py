"""
Merging one shared frequency entry into another (services/frequency_merge.py,
routers/frequencies.py MERGE FREQUENCIES).

Production, 2026-12: #35 "146.700 FM K1JEK - Northwood, NH" had no offset or
tone; #50, added by another operator who couldn't edit #35, was the same
repeater with -0.600 and 88.5. An admin folds one into the other: every net,
schedule, check-in and radio plan line moves to the kept entry, which takes
the values the admin picked, and the copy is deleted.
"""
import json

from sqlalchemy import Text, insert, select

from app.database import Base
from app.models import (
    AuditEvent, CanHearReport, ChannelPlanEntry, CheckIn, CoverageContact, CoverageSite, Frequency, Net,
    NetRole, NetTemplate, StationChannelMark, net_frequencies, net_template_frequencies,
)
from app.services.frequency_merge import JSON_ID_COLUMNS, LABELS, SOFT_UNIQUE, frequency_columns
from tests.conftest import auth_headers

OLD = dict(frequency="146.700", mode="FM", description="K1JEK - Northwood, NH")
NEW = dict(frequency="146.700", mode="FM", description="K1JEK - Northwood, NH", offset="-0.600", tx_tone="88.5")


async def _freq(db, **fields) -> Frequency:
    freq = Frequency(**fields)
    db.add(freq)
    await db.commit()
    await db.refresh(freq)
    return freq


async def _net(db, owner, name="Net", **kwargs) -> Net:
    net = Net(name=name, owner_id=owner.id, **kwargs)
    db.add(net)
    await db.commit()
    await db.refresh(net)
    return net


async def _template(db, owner, **kwargs) -> NetTemplate:
    tpl = NetTemplate(name="Schedule", owner_id=owner.id, **kwargs)
    db.add(tpl)
    await db.commit()
    await db.refresh(tpl)
    return tpl


async def _fresh(db, model, row_id):
    """The row as the database has it now (the request used its own session)."""
    return (await db.execute(
        select(model).where(model.id == row_id).execution_options(populate_existing=True)
    )).scalar_one_or_none()


async def _merge(client, user, keep, drop, choices=None):
    body = {"keep_id": keep.id, "drop_id": drop.id, "choices": choices or {}}
    return await client.post("/api/frequencies/admin/merge", json=body, headers=auth_headers(user))


async def _references_to(db, frequency_id):
    """Every (table, column) still naming frequency_id, foreign key or JSON."""
    left = []
    for fc in frequency_columns():
        table = Base.metadata.tables[fc.table]
        if (await db.execute(select(table).where(table.c[fc.column] == frequency_id))).first():
            left.append((fc.table, fc.column))
    for table_name, column_name in JSON_ID_COLUMNS:
        col = Base.metadata.tables[table_name].c[column_name]
        for (value,) in (await db.execute(select(col).where(col.is_not(None)))).all():
            if frequency_id in (json.loads(value) or []):
                left.append((table_name, column_name))
    return left


# ========== EVERY FREQUENCY REFERENCE IS COVERED ==========

def test_every_foreign_key_to_frequencies_is_merged():
    """frequency_columns() reads the foreign keys, so a new table is merged
    with no change. Each needs a preview label, and a table that has no
    primary key or unique constraint (an association table) needs a
    SOFT_UNIQUE key, or a net listing both entries would list the kept one
    twice."""
    expected = set()
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if any(fk.column.table.name == "frequencies" for fk in column.foreign_keys):
                expected.add((table.name, column.name))
    found = {(c.table, c.column) for c in frequency_columns()}
    assert found == expected
    assert expected - set(LABELS) == set()
    for table_name, column_name in expected:
        table = Base.metadata.tables[table_name]
        if not list(table.primary_key.columns):
            assert (table_name, column_name) in SOFT_UNIQUE, table_name


def test_every_frequency_id_text_column_is_listed():
    """A Text column holding frequency ids has no foreign key, so the merge
    finds it only through JSON_ID_COLUMNS. Name a new one there (and give
    it a preview label) or rename it."""
    suspects = set()
    for table in Base.metadata.sorted_tables:
        for column in table.columns:
            if "frequenc" in column.name and isinstance(column.type, Text):
                suspects.add((table.name, column.name))
    assert suspects == set(JSON_ID_COLUMNS)
    assert set(JSON_ID_COLUMNS) - set(LABELS) == set()


# ========== WHAT MOVES ==========

async def test_every_reference_is_repointed(client, db, admin, owner):
    keep = await _freq(db, **NEW)
    drop = await _freq(db, **OLD)
    other = await _freq(db, frequency="147.090", mode="FM")
    net = await _net(db, owner, active_frequency_id=drop.id, coverage_excluded_frequency_ids=json.dumps([drop.id]))
    tpl = await _template(db, owner, coverage_excluded_frequency_ids=json.dumps([drop.id, other.id]))
    await db.execute(insert(net_frequencies).values(net_id=net.id, frequency_id=drop.id))
    await db.execute(insert(net_template_frequencies).values(template_id=tpl.id, frequency_id=drop.id))
    reporter = CheckIn(net_id=net.id, callsign="W1PINE", name="Alex Reed", location="Bridgton, ME",
                       frequency_id=drop.id, available_frequencies=json.dumps([drop.id, other.id]))
    heard = CheckIn(net_id=net.id, callsign="K1BIRCH", name="Sam Cole", location="Naples, ME", frequency_id=other.id)
    db.add_all([reporter, heard])
    await db.flush()
    db.add_all([
        ChannelPlanEntry(net_id=net.id, frequency_id=drop.id, position=0, plan_role="primary"),
        ChannelPlanEntry(template_id=tpl.id, frequency_id=drop.id, position=0, plan_role="primary"),
        NetRole(net_id=net.id, user_id=owner.id, role="NCS", active_frequency_id=drop.id),
        CoverageSite(net_id=net.id, name="Repeater", site_type="infrastructure", frequency_id=drop.id),
        CoverageContact(net_id=net.id, reporter_check_in_id=reporter.id, frequency_id=drop.id, station="York EOC"),
        StationChannelMark(net_id=net.id, station_key="W1PINE|", frequency_id=drop.id),
        CanHearReport(net_id=net.id, reporter_check_in_id=reporter.id, heard_check_in_id=heard.id, frequency_id=drop.id),
    ])
    await db.commit()

    r = await _merge(client, admin, keep, drop)
    assert r.status_code == 200, r.text
    assert r.json()["id"] == keep.id

    assert await _references_to(db, drop.id) == []
    assert (await db.execute(select(Frequency).where(Frequency.id == drop.id))).first() is None
    assert (await _fresh(db, Net, net.id)).active_frequency_id == keep.id
    assert json.loads((await _fresh(db, Net, net.id)).coverage_excluded_frequency_ids) == [keep.id]
    assert json.loads((await _fresh(db, NetTemplate, tpl.id)).coverage_excluded_frequency_ids) == [keep.id, other.id]
    assert json.loads((await _fresh(db, CheckIn, reporter.id)).available_frequencies) == [keep.id, other.id]
    assert (await _fresh(db, CheckIn, reporter.id)).frequency_id == keep.id
    lines = (await db.execute(select(ChannelPlanEntry).execution_options(populate_existing=True))).scalars().all()
    assert {(l.net_id, l.template_id, l.frequency_id) for l in lines} == {
        (net.id, None, keep.id), (None, tpl.id, keep.id)}


async def test_a_net_listing_both_entries_keeps_one(client, db, admin, owner):
    """Rows that would become copies of the kept entry's are dropped: the
    net's list, the schedule's list, the net's radio plan line, and a
    can-hear report on the same pair of stations."""
    keep = await _freq(db, **NEW)
    drop = await _freq(db, **OLD)
    net = await _net(db, owner)
    tpl = await _template(db, owner)
    for fid in (keep.id, drop.id):
        await db.execute(insert(net_frequencies).values(net_id=net.id, frequency_id=fid))
        await db.execute(insert(net_template_frequencies).values(template_id=tpl.id, frequency_id=fid))
    a = CheckIn(net_id=net.id, callsign="W1PINE", name="Alex Reed", location="Bridgton, ME",
                available_frequencies=json.dumps([keep.id, drop.id]))
    b = CheckIn(net_id=net.id, callsign="K1BIRCH", name="Sam Cole", location="Naples, ME")
    db.add_all([a, b])
    await db.flush()
    db.add_all([
        ChannelPlanEntry(net_id=net.id, frequency_id=keep.id, position=0, assignment="Kept line"),
        ChannelPlanEntry(net_id=net.id, frequency_id=drop.id, position=1, assignment="Dropped line"),
        CanHearReport(net_id=net.id, reporter_check_in_id=a.id, heard_check_in_id=b.id, frequency_id=keep.id),
        CanHearReport(net_id=net.id, reporter_check_in_id=a.id, heard_check_in_id=b.id, frequency_id=drop.id),
    ])
    await db.commit()

    r = await _merge(client, admin, keep, drop)
    assert r.status_code == 200, r.text

    assert (await db.execute(select(net_frequencies.c.frequency_id).where(net_frequencies.c.net_id == net.id))
            ).scalars().all() == [keep.id]
    assert (await db.execute(select(net_template_frequencies.c.frequency_id)
                             .where(net_template_frequencies.c.template_id == tpl.id))).scalars().all() == [keep.id]
    lines = (await db.execute(select(ChannelPlanEntry).execution_options(populate_existing=True))).scalars().all()
    assert [(l.frequency_id, l.assignment) for l in lines] == [(keep.id, "Kept line")]
    assert len((await db.execute(select(CanHearReport))).scalars().all()) == 1
    assert json.loads((await _fresh(db, CheckIn, a.id)).available_frequencies) == [keep.id]


# ========== THE KEPT ENTRY'S VALUES ==========

async def test_unpicked_fields_keep_values_and_fill_blanks(client, db, admin):
    """Untapped: where both have a value the kept one stays; where the kept
    entry is blank, the merged entry's value fills it (as the account merge
    does), so keeping #35 doesn't lose #50's offset and tone."""
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "description": "K1JEK Northwood"})
    r = await _merge(client, admin, keep, drop)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["description"] == "K1JEK - Northwood, NH"
    assert body["offset"] == "-0.600" and body["tx_tone"] == "88.5"


async def test_an_explicit_keep_holds_a_blank(client, db, admin):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "description": "K1JEK Northwood"})
    r = await _merge(client, admin, keep, drop, {"offset": "keep", "tx_tone": "keep"})
    assert r.status_code == 200, r.text
    assert r.json()["offset"] is None and r.json()["tx_tone"] is None


async def test_picked_fields_come_from_the_merged_entry(client, db, admin):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "description": "K1JEK Northwood", "rx_tone": "88.5", "bandwidth": "W"})
    r = await _merge(client, admin, keep, drop, {"offset": "drop", "tx_tone": "drop", "rx_tone": "drop",
                                                 "bandwidth": "drop", "description": "keep"})
    assert r.status_code == 200, r.text
    kept = await _fresh(db, Frequency, keep.id)
    assert (kept.description, kept.offset, kept.tx_tone, kept.rx_tone, kept.bandwidth) == (
        "K1JEK - Northwood, NH", "-0.600", "88.5", "88.5", "W")


async def test_chosen_values_are_validated_like_a_normal_edit(client, db, admin):
    """A value stored before the tone list was checked is refused, not
    copied onto the kept entry."""
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "tx_tone": "123.4"})
    r = await _merge(client, admin, keep, drop, {"tx_tone": "drop"})
    assert r.status_code == 422
    assert "CTCSS" in r.json()["detail"][0]["msg"]
    assert await _fresh(db, Frequency, drop.id) is not None  # nothing changed


async def test_offset_without_a_sign_is_refused(client, db, admin):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "offset": "0.600"})
    r = await _merge(client, admin, keep, drop, {"offset": "drop"})
    assert r.status_code == 422
    assert "sign" in r.json()["detail"][0]["msg"]


async def test_refused_when_the_result_matches_a_third_entry(client, db, admin):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "description": "Northwood"})
    third = await _freq(db, **NEW)
    r = await _merge(client, admin, keep, drop, {"offset": "drop", "tx_tone": "drop"})
    assert r.status_code == 409
    assert "K1JEK - Northwood, NH" in r.json()["detail"]
    assert await _fresh(db, Frequency, drop.id) is not None
    assert await _fresh(db, Frequency, third.id) is not None


async def test_same_entry_and_unknown_field_are_refused(client, db, admin):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **NEW)
    assert (await _merge(client, admin, keep, keep)).status_code == 400
    assert (await _merge(client, admin, keep, drop, {"created_by_id": "drop"})).status_code == 400


async def test_missing_entry_is_404(client, db, admin):
    keep = await _freq(db, **OLD)
    r = await client.post("/api/frequencies/admin/merge", json={"keep_id": keep.id, "drop_id": 9999},
                          headers=auth_headers(admin))
    assert r.status_code == 404


# ========== WHO MAY, AND THE RECORD ==========

async def test_non_admin_is_refused(client, db, owner):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **NEW)
    assert (await _merge(client, owner, keep, drop)).status_code == 403
    r = await client.post("/api/frequencies/admin/merge/preview", json={"keep_id": keep.id, "drop_id": drop.id},
                          headers=auth_headers(owner))
    assert r.status_code == 403
    assert await _fresh(db, Frequency, drop.id) is not None


async def test_merge_is_logged(client, db, admin):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **NEW)
    r = await _merge(client, admin, keep, drop, {"offset": "drop"})
    assert r.status_code == 200
    event = (await db.execute(select(AuditEvent).where(AuditEvent.action == "frequency.merged"))).scalar_one()
    details = json.loads(event.details) if isinstance(event.details, str) else event.details
    assert event.target_id == keep.id and event.actor_user_id == admin.id
    assert details["merged"].startswith(f"#{drop.id} 146.700 FM")
    assert details["kept"].startswith(f"#{keep.id} 146.700 FM")
    # tx_tone was left untapped; the kept entry had none, so it fills too.
    assert details["changes"] == {"offset": [None, "-0.600"], "tx_tone": [None, "88.5"]}


async def test_preview_shows_both_entries_and_their_uses(client, db, admin, owner):
    keep = await _freq(db, **OLD)
    drop = await _freq(db, **{**NEW, "created_by_id": owner.id})
    net = await _net(db, owner)
    await db.execute(insert(net_frequencies).values(net_id=net.id, frequency_id=drop.id))
    db.add(CheckIn(net_id=net.id, callsign="W1PINE", name="Alex Reed", location="Bridgton, ME", frequency_id=drop.id))
    db.add(ChannelPlanEntry(net_id=net.id, frequency_id=drop.id, position=0))
    await db.commit()
    r = await client.post("/api/frequencies/admin/merge/preview", json={"keep_id": keep.id, "drop_id": drop.id},
                          headers=auth_headers(admin))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["keep"]["uses"] == []
    assert body["drop"]["created_by"] == "KC1OWN"
    assert body["drop"]["offset"] == "-0.600"
    assert {u["label"]: u["count"] for u in body["drop"]["uses"]} == {
        "Nets": 1, "Check-ins": 1, "ICS-205 radio plan lines": 1}
    assert await _fresh(db, Frequency, drop.id) is not None


# ========== POSSIBLE DUPLICATES ==========

async def test_possible_duplicates_are_flagged(client, db, admin):
    a = await _freq(db, **OLD)
    b = await _freq(db, **NEW)
    c = await _freq(db, frequency="053.610", mode="FM")
    d = await _freq(db, frequency="53.610", mode="FM")
    e = await _freq(db, frequency="146.700", mode="SSB")
    f = await _freq(db, mode="DMR", network="NEDECN", talkgroup="759")
    g = await _freq(db, mode="DMR", network="NEDECN", talkgroup="3123")
    h = await _freq(db, mode="DMR", network="nedecn ", talkgroup="759")
    r = await client.get("/api/frequencies/admin/with-usage", headers=auth_headers(admin))
    assert r.status_code == 200
    flagged = {row["id"]: row["possible_duplicate_ids"] for row in r.json()}
    assert flagged[a.id] == [b.id] and flagged[b.id] == [a.id]
    assert flagged[c.id] == [d.id] and flagged[d.id] == [c.id]
    assert flagged[e.id] == []
    assert flagged[f.id] == [h.id] and flagged[g.id] == []
