"""Long stays: a station credited with many hours because nobody recorded
when it left.

Closing a net ends everyone's participation. On a net left open for days, or
a two-day event where somebody forgot to check out on Saturday, that credits
stations with hours they were not there for. Judged per person, never per
net: a two-day net whose stations check out each evening has nothing to ask.

A row's time runs from the later of its check-in and the net's start to its
check-out, or to the net's close. Each row is one of (row_states, which other
features may call for any net):

- stated: it has its own check-out. Trusted at any length.
- assumed: nobody said when it ended. Either it has no check-out time, or
  its check-out was copied from another of the station's rows: checking a
  station out also stamps every row it still has open
  (check_ins.update_check_in), and logging it somewhere new does the same
  (create_check_in), so Saturday's forgotten row reads Sunday's time.
- confirmed: net control answered for it (CheckIn.stay_confirmed_at).

An assumed row of more than LONG_STAY is a long stay, and net control is
asked about it: in the Close window, else by one email
(ask_about_long_stays), and from the net's page afterwards
(routers/long_stays.py). Nothing here changes a time by itself.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, Iterable, List, Optional, Sequence, Tuple

from fastapi import HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.logger import logger
from app.models import ChatMessage, CheckIn, Net, NetStatus, StationStatus, User
from app.services.log_corrections import snapshot_check_in

# More than this, with no stated end, is asked about. This project's choice
# (Brad, 2026-12-22): no standard sets one.
LONG_STAY = timedelta(hours=12)
# A station silent this long before checking in again had left in between, so
# the two are separate stays. Also this project's choice: shorter than a
# night, longer than a quiet afternoon. It only decides what is suggested and
# how a person's rows are put together, never what is asked about.
QUIET_GAP = timedelta(hours=6)
# A check-out this close to the station's next check-in was made by that
# check-in: create_check_in stamps the old rows as it saves the new one, whose
# own time is the database's, in whole seconds.
SAME_MOMENT = timedelta(seconds=5)
# Times are typed to the minute, so 09:02 stands for a check-in at 09:02:39.
MINUTE = timedelta(minutes=1)

ENDED = (NetStatus.CLOSED, NetStatus.ARCHIVED)

STATED, ASSUMED, CONFIRMED = "stated", "assumed", "confirmed"


def as_utc(value: datetime) -> datetime:
    """A stored time (UTC, usually with no zone) or one from a request."""
    return value.astimezone(timezone.utc) if value.tzinfo else value.replace(tzinfo=timezone.utc)


# ========== ROWS (pure) ==========

@dataclass(frozen=True)
class RowStay:
    """One check-in row's time on the net."""
    check_in_id: int
    state: str              # STATED, ASSUMED or CONFIRMED
    started_at: datetime
    ended_at: datetime

    @property
    def duration(self) -> timedelta:
        return max(self.ended_at - self.started_at, timedelta(0))

    @property
    def is_long(self) -> bool:
        """A long stay nobody has answered for."""
        return self.state == ASSUMED and self.duration > LONG_STAY


def net_start(net, rows: Iterable) -> Optional[datetime]:
    """When the net started, as closing it settles it
    (net_closure.close_net_and_notify): its start, else its scheduled time,
    else its first check-in."""
    if net.started_at or net.scheduled_start_time:
        return as_utc(net.started_at or net.scheduled_start_time)
    times = [as_utc(r.checked_in_at) for r in rows if r.checked_in_at and not r.time_not_recorded]
    return min(times) if times else None


def _own_out(row) -> Optional[datetime]:
    if row.status != StationStatus.CHECKED_OUT or row.checked_out_at is None:
        return None
    return as_utc(row.checked_out_at)


def _is_copied(row, out: datetime, same_station: Iterable) -> bool:
    """Whether this row's check-out came from a later row of the station and
    says nothing about when this one ended.

    It came from a later row when that row was checked out in the same
    instant, or its check-in is what ended this one. The station's newest row
    is the one a check-out was about, whichever row was clicked (a station's
    own Check out button acts on its oldest open row).

    It is still trusted when the station kept checking in between the two,
    never QUIET_GAP apart: a long shift with rechecks, checked out at the end,
    was one visit."""
    order = (as_utc(row.checked_in_at), row.id)
    later = sorted(
        (r for r in same_station if not r.time_not_recorded and (as_utc(r.checked_in_at), r.id) > order),
        key=lambda r: (as_utc(r.checked_in_at), r.id))
    copied, heard, one_visit = False, order[0], True
    for other in later:
        at = as_utc(other.checked_in_at)
        one_visit = one_visit and at - heard < QUIET_GAP
        heard = at
        if _own_out(other) == out or abs(at - out) <= SAME_MOMENT:
            copied = not one_visit  # the newest such row decides
    return copied


def row_states(net, rows: Iterable, ended_at: Optional[datetime] = None) -> Dict[int, RowStay]:
    """{check-in id: RowStay} for every row of one net. *ended_at* reads the
    net as if it had ended then; the default is its close, or now while it
    runs. Works on any net, including ones never asked about."""
    rows = list(rows)
    closed = as_utc(net.closed_at) if net.closed_at and net.status in ENDED else None
    end = as_utc(ended_at) if ended_at else (closed or datetime.now(timezone.utc))
    start = net_start(net, rows)
    stations: Dict[str, list] = {}
    for row in rows:
        stations.setdefault((row.callsign or "").upper(), []).append(row)

    states: Dict[int, RowStay] = {}
    for callsign, own_rows in stations.items():
        for row in own_rows:
            began = as_utc(row.checked_in_at)
            if start and start > began:
                began = start
            out = _own_out(row)
            if row.stay_confirmed_at is not None:
                state = CONFIRMED
            elif out is None or (closed and out > closed):
                # A check-out clicked after the net closed says nothing about
                # when the station left.
                state = ASSUMED
            else:
                state = ASSUMED if _is_copied(row, out, own_rows) else STATED
            states[row.id] = RowStay(row.id, state, began, min(out or end, end))
    return states


# ========== PEOPLE (pure) ==========

@dataclass
class Stay:
    """One person's unanswered time on the net, over the rows an answer sets.
    A person has more than one only when they left and came back."""
    rows: list
    started_at: datetime
    ended_at: datetime
    last_heard_at: datetime
    last_heard_in: str      # "check_in" or "chat"
    earliest_at: datetime   # a check-out time falls between these
    latest_at: datetime
    row_ends: Dict[int, datetime] = field(default_factory=dict)

    @property
    def duration(self) -> timedelta:
        return self.ended_at - self.started_at

    @property
    def suggested_at(self) -> datetime:
        return min(max(self.last_heard_at, self.earliest_at), self.latest_at)


@dataclass
class Person:
    callsign: str
    name: Optional[str]
    stays: List[Stay]


def _people_rows(rows: Iterable) -> "OrderedDict[object, list]":
    """The net's rows by person: an account's rows, whatever callsign each is
    under, together with rows logged under those callsigns with no account."""
    rows = sorted(rows, key=lambda r: (as_utc(r.checked_in_at), r.id))
    account = {(r.callsign or "").upper(): r.user_id for r in rows if r.user_id is not None}
    people: "OrderedDict[object, list]" = OrderedDict()
    for row in rows:
        callsign = (row.callsign or "").upper()
        user_id = row.user_id if row.user_id is not None else account.get(callsign)
        people.setdefault(user_id if user_id is not None else callsign, []).append(row)
    return people


def _visits(rows: Sequence, states: Dict[int, RowStay], chats: Sequence[datetime]) -> List[list]:
    """One person's rows split where they left and came back: after their own
    check-out, or after QUIET_GAP with no check-in and no chat."""
    visits: List[list] = []
    for row in rows:
        at = as_utc(row.checked_in_at)
        if visits:
            current = visits[-1]
            heard = [as_utc(r.checked_in_at) for r in current] + [c for c in chats if c < at]
            left = all(states[r.id].state != ASSUMED and states[r.id].ended_at <= at for r in current)
            if not left and at - max(heard) < QUIET_GAP:
                current.append(row)
                continue
        visits.append([row])
    return visits


def _ending_together(visit: Sequence, states: Dict[int, RowStay]) -> List[list]:
    """A visit's assumed rows, grouped by when they end. One answer sets a
    group: a morning row and an afternoon recheck, both still open, ended
    when the station left. A row that ended when the station was logged
    somewhere new keeps that time."""
    groups: List[list] = []
    for row in sorted((r for r in visit if states[r.id].state == ASSUMED), key=lambda r: states[r.id].ended_at):
        if groups and states[row.id].ended_at - states[groups[-1][-1].id].ended_at <= SAME_MOMENT:
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups


def people_to_ask(net, rows: Iterable, chats: Iterable[Tuple[int, datetime]] = (),
                  ended_at: Optional[datetime] = None) -> List[Person]:
    """Everyone with a long stay nobody has answered for, by callsign.
    *chats* are (user id, sent at) for the net's chat."""
    rows = list(rows)
    states = row_states(net, rows, ended_at)
    if not any(s.is_long for s in states.values()):
        return []
    said: Dict[int, List[datetime]] = {}
    for user_id, at in chats:
        said.setdefault(user_id, []).append(as_utc(at))

    people = []
    for key, own in _people_rows(rows).items():
        own = [r for r in own if not r.time_not_recorded]
        chatted = sorted(said.get(key, [])) if isinstance(key, int) else []
        visits = _visits(own, states, chatted)
        stays = []
        for i, visit in enumerate(visits):
            back = as_utc(visits[i + 1][0].checked_in_at) if i + 1 < len(visits) else None
            for group in _ending_together(visit, states):
                if not any(states[r.id].is_long for r in group):
                    continue
                ends = {r.id: states[r.id].ended_at for r in group}
                ended = max(ends.values())
                until = min(back, ended) if back else ended
                earliest = max(states[r.id].started_at for r in group)
                # A check-in that ended this one (logged somewhere new) is not
                # the station being heard here.
                check_in = max(as_utc(r.checked_in_at) for r in visit
                               if r in group or as_utc(r.checked_in_at) < until - SAME_MOMENT)
                chat = max((c for c in chatted if as_utc(visit[0].checked_in_at) <= c <= until), default=None)
                by_chat = chat is not None and chat > check_in
                stays.append(Stay(
                    rows=group, row_ends=ends,
                    started_at=min(states[r.id].started_at for r in group), ended_at=ended,
                    last_heard_at=chat if by_chat else check_in, last_heard_in="chat" if by_chat else "check_in",
                    earliest_at=earliest, latest_at=max(until, earliest),
                ))
        if stays:
            name = next((r.name for r in reversed(own) if (r.name or "").strip()), None)
            people.append(Person(own[-1].callsign, name, stays))
    return sorted(people, key=lambda p: p.callsign.upper())


# ========== CHANGES ==========

class RowChanges:
    """Rows as they were before this request, one snapshot each, in the shape
    log_corrections.record_check_in_changes takes."""

    def __init__(self):
        self._before: "OrderedDict[int, tuple]" = OrderedDict()

    def touch(self, row) -> None:
        self._before.setdefault(row.id, (row, snapshot_check_in(row)))

    def as_list(self) -> list:
        return [(row, before, "edit") for row, before in self._before.values()]


def move_check_outs_to_end(rows: Iterable, ended_at: datetime, changes: RowChanges) -> int:
    """The net ended at *ended_at*: any check-out later than that moves to
    it, confirmed or not, since nobody can leave a net that is over. A row
    checked in later still keeps its own check-in time as its end. Rows with
    no check-out need nothing. Returns how many moved."""
    end = as_utc(ended_at)
    moved = 0
    for row in rows:
        if row.checked_out_at is not None and as_utc(row.checked_out_at) > end:
            changes.touch(row)
            row.checked_out_at = max(end, as_utc(row.checked_in_at))
            moved += 1
    return moved


def last_check_in(rows: Iterable) -> Optional[object]:
    timed = [r for r in rows if not r.time_not_recorded]
    return max(timed, key=lambda r: as_utc(r.checked_in_at)) if timed else None


def check_end(net, rows: Iterable, ended_at: datetime, now: datetime) -> datetime:
    """A corrected end for the net, refused (400) when it is in the future,
    before the net started, or before somebody checked in."""
    rows = list(rows)
    end = as_utc(ended_at)
    if end > now + MINUTE:
        raise HTTPException(status_code=400, detail="The net can't end in the future.")
    end = min(end, now)
    last = last_check_in(rows)
    if last is not None and end < as_utc(last.checked_in_at):
        if as_utc(last.checked_in_at) - end >= MINUTE:
            raise HTTPException(
                status_code=400,
                detail=f"{last.callsign} checked in after that time. Pick a later end for the net.")
        end = as_utc(last.checked_in_at)
    start = net_start(net, rows)
    if start and end < start:
        if start - end >= MINUTE:
            raise HTTPException(status_code=400, detail="The net can't end before it started.")
        end = start
    return end


def apply_answers(net, rows: Sequence, chats, answers: Iterable, user: User, now: datetime,
                  changes: RowChanges, ended_at: Optional[datetime] = None) -> List[str]:
    """Save each answer (schemas.LongStayAnswer) on the stay it names: the
    rows get a check-out, and who confirmed it and when. Returns the
    callsigns already answered for, which are left alone: two people can have
    the list open. An impossible time is refused (400) before any is saved."""
    by_id = {r.id: r for r in rows}
    waiting = [(p, s) for p in people_to_ask(net, rows, chats, ended_at) for s in p.stays]
    already: List[str] = []
    settled = []
    for answer in answers:
        ids = set(answer.check_in_ids)
        if not ids <= by_id.keys():
            raise HTTPException(status_code=400, detail="That check-in isn't on this net")
        found = next(((p, s) for p, s in waiting if ids & {r.id for r in s.rows}), None)
        if found is None:
            callsign = by_id[answer.check_in_ids[0]].callsign
            if callsign not in already:
                already.append(callsign)
            continue
        person, stay = found
        waiting.remove(found)
        if answer.whole_time:
            settled.append((stay, None))
            continue
        out = as_utc(answer.checked_out_at)
        if stay.earliest_at - MINUTE < out < stay.earliest_at:
            out = stay.earliest_at
        if not stay.earliest_at <= out <= stay.latest_at:
            raise HTTPException(
                status_code=400,
                detail=f"{person.callsign}'s check-out has to be after they checked in, "
                       "and before they checked in again or the net ended.")
        settled.append((stay, out))
    for stay, out in settled:
        for row in stay.rows:
            changes.touch(row)
            # Whole time keeps the end the row has now: the close, or for a
            # copied check-out the one it was given.
            end = out or stay.row_ends[row.id]
            if row.checked_out_at is None or as_utc(row.checked_out_at) != end:
                row.checked_out_at = end  # left alone when it is already that
            row.status = StationStatus.CHECKED_OUT
            row.stay_confirmed_at = now
            row.stay_confirmed_by_id = user.id
    return already


# ========== DATABASE ==========

async def load_chats(db: AsyncSession, net_id: int) -> List[Tuple[int, datetime]]:
    """(user id, sent at) for every message somebody typed on the net."""
    return [tuple(r) for r in (await db.execute(
        select(ChatMessage.user_id, ChatMessage.created_at).where(
            ChatMessage.net_id == net_id, ChatMessage.user_id.isnot(None),
            ChatMessage.is_system != True,  # noqa: E712
        )
    )).all()]


async def load_rows(db: AsyncSession, net_id: int) -> List[CheckIn]:
    """The net's rows as the database has them now."""
    return list((await db.execute(
        select(CheckIn).where(CheckIn.net_id == net_id).order_by(CheckIn.checked_in_at, CheckIn.id)
        .execution_options(populate_existing=True)
    )).scalars().all())


async def load_row_states(db: AsyncSession, net: Net) -> Dict[int, RowStay]:
    """row_states for a stored net."""
    return row_states(net, await load_rows(db, net.id))


async def _could_have_long_stay(db: AsyncSession, net: Net) -> bool:
    """One small query that spares every ordinary net the rest: no row can be
    longer than the net's first check-in to its close."""
    first = (await db.execute(
        select(func.min(CheckIn.checked_in_at)).where(CheckIn.net_id == net.id)
    )).scalar_one_or_none()
    if first is None:
        return False
    began = max(as_utc(first), as_utc(net.started_at)) if net.started_at else as_utc(first)
    end = as_utc(net.closed_at) if net.closed_at and net.status in ENDED else datetime.now(timezone.utc)
    return end - began > LONG_STAY


async def load_people_to_ask(db: AsyncSession, net: Net, rows: Optional[Sequence] = None,
                             ended_at: Optional[datetime] = None) -> List[Person]:
    if net.status in ENDED and net.closed_at is None:
        return []  # archived without ever running
    if not await _could_have_long_stay(db, net):
        return []
    rows = rows if rows is not None else await load_rows(db, net.id)
    return people_to_ask(net, rows, await load_chats(db, net.id), ended_at)


async def settle_at_close(db: AsyncSession, net: Net, actor: User, answers: Sequence,
                          ended_at: Optional[datetime] = None) -> datetime:
    """Save what the Close window answered, before the net closes in the same
    transaction. Returns when the net ends (UTC, no zone, as closed_at is
    stored). Does not commit. The caller has loaded net.check_ins."""
    now = datetime.now(timezone.utc)
    rows = list(net.check_ins)
    end = check_end(net, rows, ended_at, now) if ended_at else now
    chats = await load_chats(db, net.id)
    asked = bool(people_to_ask(net, rows, chats, now))
    changes = RowChanges()  # nothing is recorded: the log hasn't been sent
    move_check_outs_to_end(rows, end, changes)
    apply_answers(net, rows, chats, answers, actor, now, changes, end)
    if asked and not people_to_ask(net, rows, chats, end):
        net.long_stays_asked_at = now  # all answered; else ask_about_long_stays stamps it
    return end.replace(tzinfo=None)


async def long_stay_recipients(db: AsyncSession, net: Net, closer: Optional[User] = None) -> List[User]:
    """Whoever closed the net, its manager and its schedule's manager, once
    each, less anyone with email turned off (net_log_hold.managers_to_email).
    Not co-managers: they can't correct a closed log without a role on the
    net (permissions.may_confirm_stays). Nobody on a demo net."""
    from app.services.net_log_hold import managers_to_email
    if net.is_demo:
        return []
    return await managers_to_email(db, net, {closer.id} if closer else (), co_managers=False)


async def ask_about_long_stays(db: AsyncSession, nets: Iterable[Net], *, closer: Optional[User] = None,
                               background_tasks=None) -> List[int]:
    """Ask about the unanswered long stays on one or several ended nets:
    record that each was asked, choose who hears about it, and email each
    person once, however many of the nets are theirs. *closer* is whoever just
    closed them. Returns the ids of the nets asked about.

    A net is asked about once, ever: long_stays_asked_at is claimed in the
    database first, so a second call, or a second server process, skips it. A
    net with nobody to ask about is not claimed. Commits."""
    asked, recipients = [], OrderedDict()
    for net in nets:
        if net.status not in ENDED or net.long_stays_asked_at is not None:
            continue
        if not await load_people_to_ask(db, net):
            continue
        claimed = (await db.execute(
            update(Net).where(Net.id == net.id, Net.long_stays_asked_at.is_(None))
            .values(long_stays_asked_at=datetime.now(timezone.utc)).returning(Net.id)
            .execution_options(synchronize_session=False)
        )).scalar_one_or_none()
        if claimed is None:
            continue
        await db.refresh(net, ["long_stays_asked_at"])
        asked.append(net.id)
        for user in await long_stay_recipients(db, net, closer):
            recipients.setdefault(user.id, []).append(net.id)
    if not asked:
        return []
    await db.commit()
    if recipients:
        if background_tasks is not None:
            background_tasks.add_task(_send_questions, db.bind, dict(recipients))
        else:
            await _send_questions(db.bind, dict(recipients))
    return asked


async def _send_questions(bind, nets_by_user: Dict[int, List[int]]) -> None:
    """One email per person. In a session of its own, since a request's is
    closed by the time its background tasks run (net_closure.schedule_net_log).
    A failed send is logged and the rest go on."""
    from app.config import settings
    from app.email_service import EmailService
    from app.services.net_figures import format_duration
    from app.utils import display_callsign, net_date_label, net_time_zone, resolve_display_tz

    async with AsyncSession(bind, expire_on_commit=False) as db:
        for user_id, net_ids in nets_by_user.items():
            try:
                user = await db.get(User, user_id)
                if user is None or not user.email:
                    continue
                tz = resolve_display_tz(user) or timezone.utc

                def when(at: datetime) -> str:
                    return at.astimezone(tz).strftime("%a, %b %-d at %-I:%M %p %Z")

                entries = []
                for net_id in net_ids:
                    net = await db.get(Net, net_id)
                    people = await load_people_to_ask(db, net) if net else []
                    if not people:
                        continue
                    entries.append({
                        "name": net.name,
                        "date": net_date_label(net, await net_time_zone(db, net)),
                        "url": f"{settings.frontend_url}/nets/{net.id}?long_stays=1",
                        "stations": len(people),
                        "stays": [{
                            "callsign": p.callsign,
                            "person": p.name,
                            "time": format_duration(int(s.duration.total_seconds() // 60)),
                            "since": when(s.started_at),
                            "last_heard": when(s.last_heard_at),
                        } for p in people for s in p.stays],
                    })
                if entries:
                    await EmailService.send_long_stays_question(
                        to_email=user.email,
                        recipient_name=user.name or display_callsign(user),
                        nets=entries,
                        unsubscribe_token=getattr(user, "unsubscribe_token", None),
                    )
            except Exception as e:
                logger.error("LONG_STAYS", f"Check-out times email to user {user_id} failed: {e}")
