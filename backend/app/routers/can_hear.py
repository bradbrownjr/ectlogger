"""
"Can hear" inter-station propagation logging (Phase 1 - Schema and API).

Records directional "who can hear whom" reports during a net. Settled data
model: directional edges (not a blob), no separate report-header row, and
reconcile-on-save semantics (insert new / delete unchecked / touch
reported_at on ones that stay checked). The per-net report is the single
source of truth; any coverage summary is a read-time rollup over these rows,
never a second maintained table. The roadmap item carrying that rationale
was pruned when this shipped; the Teams-dependent half of the feature lives
in docs/concepts/TEAM-MANAGEMENT-NOTES.md section 5.6. The NULL-frequency case (a NULL does
not participate in the main UNIQUE constraint) is closed by a partial unique
index (see migration 049); a concurrent-save duplicate on either that index
or the main unique constraint surfaces as an IntegrityError, which is caught
below and reported as a 409 rather than a 500.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.exc import IntegrityError
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from typing import List, Optional
from datetime import datetime
from app.database import get_db
from app.models import CanHearReport, CheckIn, Frequency, Net, User, net_frequencies
from app.schemas import CanHearReportResponse, CanHearReportSave, CanHearReportFrequencyUpdate
from app.dependencies import get_current_user, get_current_user_optional
from app.permissions import may_record_coverage, net_access
from app.band_utils import band_from_frequency_string
from app.services.station_place import station_place_key
from app.services.station_rows import station_row_ids
from app.services.log_corrections import lock_sent_log, record_check_in_changes, snapshot_check_in
from app.services.site_coverage import CheckInIn, ReportIn, parse_excluded_frequency_ids, station_reach

router = APIRouter(prefix="/nets", tags=["can-hear"])


async def may_report_coverage_for(db: AsyncSession, net: Net, reporter_check_in: Optional[CheckIn], user: User) -> bool:
    """Who may record or correct what a station reached: the station itself
    (unless the net turned self-reporting off), or net staff
    (permissions.may_record_coverage). Shared by "can hear" reports and
    contacts outside the net, so the two can't disagree."""
    is_own_check_in = reporter_check_in is not None and reporter_check_in.user_id == user.id
    if is_own_check_in and net.self_can_hear_enabled is not False:
        return True
    return may_record_coverage(await net_access(db, net, user))


async def validate_coverage_frequency(db: AsyncSession, net: Net, frequency_id: Optional[int]) -> None:
    """400 unless frequency_id is null or one of this net's frequencies that
    collects coverage reports (not a repeater or talkgroup it excluded)."""
    if frequency_id is None:
        return
    result = await db.execute(
        select(net_frequencies.c.frequency_id).where(
            net_frequencies.c.net_id == net.id,
            net_frequencies.c.frequency_id == frequency_id,
        )
    )
    if result.scalar_one_or_none() is None:
        raise HTTPException(status_code=400, detail="Frequency does not belong to this net")
    if frequency_id in parse_excluded_frequency_ids(net.coverage_excluded_frequency_ids):
        raise HTTPException(status_code=400, detail="This net doesn't collect coverage reports on that frequency")


async def _build_report_responses(db: AsyncSession, net: Net, reports: List[CanHearReport]) -> List[CanHearReportResponse]:
    """Attach reporter/heard callsigns and a derived band to a list of
    CanHearReport rows. `net` must have `frequencies` loaded (selectinload) -
    it's the source for the single-frequency fallback below."""
    if not reports:
        return []

    # Every row and report on the net, not just these: whether a report is
    # two-way depends on the rest of the net (site_coverage.station_reach).
    net_check_ins = (await db.execute(select(CheckIn).where(CheckIn.net_id == net.id))).scalars().all()
    callsigns_by_id = {c.id: c.callsign for c in net_check_ins}
    net_reports = (await db.execute(
        select(CanHearReport.reporter_check_in_id, CanHearReport.heard_check_in_id, CanHearReport.frequency_id)
        .where(CanHearReport.net_id == net.id)
    )).all()
    rows = [
        CheckInIn(c.id, c.callsign, c.coverage_site_id, c.user_id, c.checked_in_by_id, c.frequency_id,
                  c.checked_in_at, c.checked_out_at, bool(c.time_not_recorded),
                  c.operating_position, c.status, c.location)
        for c in net_check_ins
    ]
    reach, proved = station_reach(rows, [ReportIn(*r) for r in net_reports])
    place_by_id = {
        c.id: station_place_key(c.callsign, c.coverage_site_id, c.operating_position, c.status, c.location)
        for c in net_check_ins
    }

    reported = {
        (place_by_id.get(x.reporter_check_in_id), place_by_id.get(x.heard_check_in_id), x.frequency_id)
        for x in net_reports
    }

    def _reverse(report: CanHearReport) -> tuple:
        return (place_by_id.get(report.heard_check_in_id), place_by_id.get(report.reporter_check_in_id), report.frequency_id)

    freq_ids = {r.frequency_id for r in reports if r.frequency_id is not None}
    frequencies_by_id = {}
    if freq_ids:
        result = await db.execute(select(Frequency).where(Frequency.id.in_(freq_ids)))
        frequencies_by_id = {f.id: f for f in result.scalars().all()}

    # A report with no specific frequency (the reporter picked "No specific
    # frequency" in the dialog) still happened on *some* frequency - if the
    # net's PACE plan has exactly one, that's unambiguously what was used.
    # With more than one frequency there's no way to tell which, so band
    # stays unknown for those reports.
    sole_net_frequency = net.frequencies[0] if len(net.frequencies) == 1 else None

    def _band_for(report: CanHearReport) -> Optional[str]:
        if report.frequency_id is not None:
            freq = frequencies_by_id.get(report.frequency_id)
            return band_from_frequency_string(freq.frequency) if freq else None
        if sole_net_frequency is not None:
            return band_from_frequency_string(sole_net_frequency.frequency)
        return None

    return [
        CanHearReportResponse(
            id=r.id,
            net_id=r.net_id,
            reporter_check_in_id=r.reporter_check_in_id,
            heard_check_in_id=r.heard_check_in_id,
            reporter_callsign=callsigns_by_id.get(r.reporter_check_in_id, ""),
            heard_callsign=callsigns_by_id.get(r.heard_check_in_id, ""),
            frequency_id=r.frequency_id,
            band=_band_for(r),
            reported_by_user_id=r.reported_by_user_id,
            reported_at=r.reported_at,
            two_way=_reverse(r) in reach,
            two_way_by_check_in=_reverse(r) in proved and _reverse(r) not in reported,
        )
        for r in reports
    ]


@router.get("/{net_id}/can-hear-reports", response_model=List[CanHearReportResponse])
async def list_can_hear_reports(
    net_id: int,
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: AsyncSession = Depends(get_db)
):
    """List all 'can hear' reports for a net. Reading is not more sensitive
    than the check-in list, which requires no auth at all -- so this is
    open to guests too, matching every other net-view read endpoint."""
    result = await db.execute(select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    result = await db.execute(select(CanHearReport).where(CanHearReport.net_id == net_id))
    reports = result.scalars().all()

    return await _build_report_responses(db, net, reports)


@router.put("/{net_id}/can-hear-reports", response_model=List[CanHearReportResponse])
async def save_can_hear_report(
    net_id: int,
    payload: CanHearReportSave,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Reconcile the set of stations reporter_check_in_id can hear on
    frequency_id: insert newly-checked edges, delete unchecked ones, and
    touch reported_at on edges that stay checked (a reconfirmation is a
    more current data point than the one it replaced)."""
    result = await db.execute(select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    if not net.propagation_logging_enabled:
        raise HTTPException(status_code=403, detail="Station-to-station coverage logging is not enabled for this net")

    result = await db.execute(select(CheckIn).where(CheckIn.id == payload.reporter_check_in_id))
    reporter_check_in = result.scalar_one_or_none()
    if not reporter_check_in:
        raise HTTPException(status_code=404, detail="Check-in not found")
    if reporter_check_in.net_id != net_id:
        raise HTTPException(status_code=400, detail="Check-in does not belong to this net")

    await lock_sent_log(db, net)
    if net.log_sent_at is not None:
        await db.refresh(reporter_check_in)

    # A station can report what it itself can hear, unless self-reporting is
    # turned off for this net; staff can always report on behalf of any station.
    if not await may_report_coverage_for(db, net, reporter_check_in, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to record coverage reports")

    if payload.reporter_check_in_id in payload.heard_check_in_ids:
        raise HTTPException(status_code=400, detail="A station cannot report hearing itself")

    if payload.heard_check_in_ids:
        result = await db.execute(
            select(CheckIn.id).where(
                CheckIn.id.in_(payload.heard_check_in_ids),
                CheckIn.net_id == net_id,
            )
        )
        valid_heard_ids = {r for r in result.scalars().all()}
        if valid_heard_ids != set(payload.heard_check_in_ids):
            raise HTTPException(status_code=400, detail="One or more heard check-ins do not belong to this net")

    await validate_coverage_frequency(db, net, payload.frequency_id)

    if payload.operating_position is not None and payload.coverage_site_id is not None:
        # Same rule as placing a station at a site from the check-in form.
        from app.routers.check_ins import coverage_site_for_net
        await coverage_site_for_net(db, net_id, payload.coverage_site_id, current_user)

    # The report belongs to the station at its place, not to one check-in
    # row: a station that rechecked on another channel there has a row per
    # channel, and a report saved from any of them is the same station's
    # report (known issue #10, until 2026-10-31: opening the dialog from a
    # recheck row showed none of the reports saved on the first row).
    reporter_row_ids = await station_row_ids(db, reporter_check_in)
    freq_filter = (
        CanHearReport.frequency_id.is_(None)
        if payload.frequency_id is None
        else CanHearReport.frequency_id == payload.frequency_id
    )
    result = await db.execute(
        select(CanHearReport).where(
            CanHearReport.reporter_check_in_id.in_(reporter_row_ids),
            freq_filter,
        )
    )
    existing_reports = result.scalars().all()
    existing_ids = {r.heard_check_in_id for r in existing_reports}
    incoming_ids = set(payload.heard_check_in_ids)

    to_insert = incoming_ids - existing_ids

    now = datetime.utcnow()

    # Unticked: gone. Still ticked: reconfirmed, on whichever row holds it.
    for report in existing_reports:
        if report.heard_check_in_id in incoming_ids:
            report.reported_at = now
        else:
            await db.delete(report)

    for heard_id in to_insert:
        db.add(CanHearReport(
            net_id=net_id,
            reporter_check_in_id=payload.reporter_check_in_id,
            heard_check_in_id=heard_id,
            frequency_id=payload.frequency_id,
            reported_by_user_id=current_user.id,
            reported_at=now,
        ))

    # The radio is part of the check-in, so changing it takes the same people
    # and the same field checks as Edit check-in. A Relay records who hears
    # whom, which this doesn't touch.
    radio = {
        field: (getattr(payload, field) or "").strip() or None
        for field in ("radio_placement", "radio_model", "power") if field in payload.model_fields_set
    }
    radio = {field: value for field, value in radio.items() if value != (getattr(reporter_check_in, field) or None)}
    if radio:
        from app.routers.check_ins import _enforce_spam_guard, may_edit_check_in
        if not await may_edit_check_in(db, net, reporter_check_in, current_user):
            raise HTTPException(status_code=403, detail="Not authorized to change this station's radio. Net control or a Logger can.")
        await _enforce_spam_guard(db, radio)

    correction_before = snapshot_check_in(reporter_check_in)
    if payload.operating_position is not None:
        reporter_check_in.operating_position = payload.operating_position
        reporter_check_in.coverage_site_id = payload.coverage_site_id
    for field, value in radio.items():
        setattr(reporter_check_in, field, value)

    try:
        await record_check_in_changes(db, net, current_user, [(reporter_check_in, correction_before, "edit")])
        await db.commit()
    except IntegrityError:
        # A concurrent save for the same (reporter, frequency) pair raced
        # this one and won (caught by the main unique constraint or the
        # NULL-frequency partial index). Reconcile-on-save has no safe way
        # to merge two overlapping writes, so surface a conflict rather
        # than silently dropping or corrupting either one.
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="This coverage report was updated by someone else at the same time. Please reopen the dialog and try again."
        )

    # Broadcast so every viewer of the net sees the change live
    from app.main import manager
    import datetime as dt
    await manager.broadcast({
        "type": "can_hear_changed",
        "data": {"net_id": net_id, "reporter_check_in_id": payload.reporter_check_in_id},
        "timestamp": dt.datetime.utcnow().isoformat()
    }, net_id)
    if radio:
        # can_hear_changed refetches the reports only; this refetches check-ins
        await manager.broadcast({"type": "status_change", "data": {"net_id": net_id}}, net_id)

    result = await db.execute(
        select(CanHearReport).where(
            CanHearReport.reporter_check_in_id.in_(reporter_row_ids),
            freq_filter,
        )
    )
    refreshed_reports = result.scalars().all()

    return await _build_report_responses(db, net, refreshed_reports)


@router.patch("/{net_id}/can-hear-reports/{report_id}", response_model=CanHearReportResponse)
async def update_can_hear_report_frequency(
    net_id: int,
    report_id: int,
    payload: CanHearReportFrequencyUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    """Correct a single report's frequency after the fact - e.g. one logged
    with 'no specific frequency' (see the single-list dialog's dropdown)
    before it's clear which of the net's frequencies it was actually on.
    Does not touch heard_check_in_id or reported_at, and unlike the reconcile
    endpoint above this is scoped to one report, not a full (reporter,
    frequency) set."""
    result = await db.execute(select(Net).options(selectinload(Net.frequencies)).where(Net.id == net_id))
    net = result.scalar_one_or_none()
    if not net:
        raise HTTPException(status_code=404, detail="Net not found")

    result = await db.execute(select(CanHearReport).where(CanHearReport.id == report_id))
    report = result.scalar_one_or_none()
    if not report or report.net_id != net_id:
        raise HTTPException(status_code=404, detail="Coverage report not found")

    result = await db.execute(select(CheckIn).where(CheckIn.id == report.reporter_check_in_id))
    reporter_check_in = result.scalar_one_or_none()

    # Same self-report-or-staff rule as saving a report in the first place -
    # the reporting station (or whoever is currently allowed to report on
    # its behalf) can correct its own past entry.
    if not await may_report_coverage_for(db, net, reporter_check_in, current_user):
        raise HTTPException(status_code=403, detail="Not authorized to edit this coverage report")

    await validate_coverage_frequency(db, net, payload.frequency_id)

    report.frequency_id = payload.frequency_id

    try:
        await db.commit()
    except IntegrityError:
        # A report already exists for (reporter, heard, new frequency) -
        # can't merge, so surface the conflict instead of silently dropping
        # one of the two.
        await db.rollback()
        raise HTTPException(
            status_code=409,
            detail="A report already exists for this station pair on that frequency."
        )

    from app.main import manager
    import datetime as dt
    await manager.broadcast({
        "type": "can_hear_changed",
        "data": {"net_id": net_id, "reporter_check_in_id": report.reporter_check_in_id},
        "timestamp": dt.datetime.utcnow().isoformat()
    }, net_id)

    responses = await _build_report_responses(db, net, [report])
    return responses[0]
