"""Tells an activity's keeper who is overdue (TEAM-ACTIVATION-CALLOUTS.md 5.19),
or the team's administrators when no email can reach the keeper.

One message listing everyone, never one per person. It goes when someone
becomes overdue, then at most once per check interval while anyone still is.
The job reads tags and never changes one: nobody is tagged out automatically.

collect_overdue decides who is on the list and deliver sends it. SMS (M3B)
adds a second delivery beside the email and leaves the list alone.
"""
import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, update

from app.models import Team, TeamGrant, TeamMembership, TeamTagBoard, User
from app.teams import access as A
from app.teams import tag_boards as boards
from app.teams.constants import GRANT_TEAM_ADMIN
from app.teams.history import record_team_history
from app.teams.locks import lock_team
from app.teams.people import account_label
from app.teams.policy import REGISTER

DIGEST_ACTOR = "ECTLogger"
# A roll call starts with everyone unanswered. Give people time to answer
# before it is a reason to send by itself; the keeper is at the board calling.
ROLL_CALL_GRACE = timedelta(minutes=5)


@dataclass(frozen=True)
class OverduePerson:
    name: str | None
    callsign: str | None
    en_route: bool
    place: str | None
    expected_out_at: datetime | None
    last_heard_at: datetime
    source: str | None
    # not_heard, past_arrival, past_expected, unanswered
    reasons: tuple
    expected_in_at: datetime | None = None


@dataclass(frozen=True)
class Unreached:
    """Why the administrators got it. keeper is None when nobody is running
    the activity, or the account that is and can't be emailed."""
    keeper: str | None


# ========== WHO IS OVERDUE ==========

async def collect_overdue(db, access, board, now):
    """Everyone the keeper should check on, with where and when they were last
    heard from. No notes and no task labels: retention can't reach a message
    already sent."""
    visits, status = await boards.open_visits(db, board, now)
    late = []
    for visit in visits:
        reasons = tuple(reason for reason, applies in (
            ("not_heard", status[visit.id].not_heard),
            ("past_arrival", boards.past_arrival(visit, now)),
            ("past_expected", boards.past_expected_out(visit, now)),
            ("unanswered", status[visit.id].unanswered)) if applies)
        if reasons:
            late.append((visit, reasons))
    if not late:
        return []
    people = await boards._people(db, access, {visit.membership_id for visit, _ in late})
    places = await boards._places(db, board.team_id)
    result = []
    for visit, reasons in late:
        identity = people[visit.membership_id][2]
        heard = status[visit.id].heard
        result.append(OverduePerson(
            identity["name"], identity["callsign"], visit.state == "en_route", boards._place(visit, places), visit.expected_out_at,
            heard.at, heard.source, reasons, visit.expected_in_at))
    return result


# Any teammate may start an activity and choose its interval, and the list can
# fall back to the administrators, so a one-minute interval must not mean an
# email a minute.
MIN_REPEAT_MINUTES = 15


def digest_due(board, people, now):
    """Whether this list should go out at `now`."""
    if not people:
        return False
    # With the timer off, the other two reasons repeat at the register's default.
    minutes = board.check_minutes or REGISTER["tag_board.check_minutes"].default
    minutes = max(minutes, MIN_REPEAT_MINUTES)
    if board.digest_sent_at is not None and now - board.digest_sent_at < timedelta(minutes=minutes):
        return False
    return (any(person.reasons != ("unanswered",) for person in people)
            or now - board.roll_call_started_at >= ROLL_CALL_GRACE)


# ========== DELIVERY ==========

async def _reachable(db, viewers):
    """Those of these viewers an email may go to: [(account, their access)]."""
    from app.email.blocks import block_for

    found = []
    for user_id, (access, _) in viewers.items():
        user = await db.get(User, user_id)
        # A send to a blocked address is skipped silently; don't record it as sent.
        if user.email_notifications is not False and user.email and await block_for(db, user.email) is None:
            found.append((user, access))
    return found


async def _recipients(db, board):
    """([(account, their access)], why it isn't the keeper or None). The list
    carries whereabouts, so it goes only to somebody's own sign-in address,
    never one typed on the team record (that mailbox may be shared), and only
    while they may still see the board.

    With no keeper to reach, the team's administrators get it. Otherwise people
    could be overdue for hours and nobody would be told."""
    keeper = await A.tag_board_viewers(db, board, {board.keeper_id}) if board.keeper_id is not None else {}
    reached = await _reachable(db, keeper)
    if reached:
        return reached, None
    admins = set(await db.scalars(select(TeamMembership.user_id).join(
        TeamGrant, TeamGrant.membership_id == TeamMembership.id).where(
        TeamMembership.team_id == board.team_id, TeamMembership.user_id.is_not(None),
        TeamGrant.kind == GRANT_TEAM_ADMIN, TeamGrant.revoked_at.is_(None))))
    why = Unreached(account_label(await db.get(User, board.keeper_id)) if keeper else None)
    return await _reachable(db, await A.tag_board_viewers(db, board, admins - {board.keeper_id})), why


async def deliver(address, token, url, board_name, people, zone, now, unreached=None):
    from app.email.tag_board_digest import send_tag_board_digest
    await send_tag_board_digest(address, token, url, board_name, people, zone, now, unreached)


async def _check(db, board, now):
    """(recipients, why not the keeper, people overdue, whether to send now). Reads only."""
    recipients, why = await _recipients(db, board)
    if not recipients:
        return [], why, [], False
    people = await collect_overdue(db, recipients[0][1], board, now)
    return recipients, why, people, digest_due(board, people, now)


async def _send_for_board(db, team_id, board_id, now):
    """One board. The time is committed before the send, so a crash or restart
    never sends twice; when no send works the old time goes back and it is
    tried on the next pass."""
    from app.logger import logger

    async def current():
        return await db.scalar(select(TeamTagBoard).where(
            TeamTagBoard.id == board_id, TeamTagBoard.closed_at.is_(None)).execution_options(populate_existing=True))

    def spell_over(recipients, people, board):
        # Nobody is overdue any more, so the next person is reported at once.
        return recipients and not people and board.digest_sent_at is not None

    # Look first without the team's write lock: most passes find nothing to do.
    board = await current()
    if board is None:
        return False
    recipients, _, people, due = await _check(db, board, now)
    if not due and not spell_over(recipients, people, board):
        return False

    team = await lock_team(db, team_id)
    board = await current() if team is not None and team.archived_at is None else None
    if board is None:
        await db.commit()
        return False
    recipients, why, people, due = await _check(db, board, now)
    if not due:
        if spell_over(recipients, people, board):
            board.digest_sent_at = None
        await db.commit()
        return False
    before = board.digest_sent_at
    to = [(user.email, user.unsubscribe_token) for user, _ in recipients]
    zone, name = ZoneInfo(recipients[0][1].team_timezone), board.name
    board.digest_sent_at = now
    await db.commit()

    delivered = 0
    for address, token in to:
        try:
            await deliver(address, token, boards.activity_url(team_id, board_id), name, people, zone, now, why)
            delivered += 1
        except Exception as exc:
            # Never the address or a name: this goes to the server's log.
            logger.error("TEAMS", f"Overdue digest failed for tag board {board_id} ({type(exc).__name__})")
    if not delivered:
        await db.execute(update(TeamTagBoard).where(
            TeamTagBoard.id == board_id, TeamTagBoard.digest_sent_at == now).values(digest_sent_at=before))
        await db.commit()
        return False
    # Team history is permanent and team-visible: counts only.
    record_team_history(db, team_id, "team.tag_overdue_digest", None, details={
        "board_id": board_id, "overdue": len(people)}, actor_label=DIGEST_ACTOR)
    await db.commit()
    return True


async def send_overdue_digests(db, now=None):
    """Every open activity's digest as of `now`, one list for each. Returns how many went out.
    Does nothing while outbound email is off. One board failing is logged and
    does not stop the others."""
    from app.config import settings
    from app.logger import logger

    if not settings.email_enabled:
        return 0
    now = now or datetime.now(timezone.utc)
    open_boards = (await db.execute(
        select(TeamTagBoard.team_id, TeamTagBoard.id).join(Team, Team.id == TeamTagBoard.team_id).where(
            TeamTagBoard.closed_at.is_(None), Team.archived_at.is_(None)).order_by(TeamTagBoard.id))).all()
    sent = 0
    for team_id, board_id in open_boards:
        try:
            sent += await _send_for_board(db, team_id, board_id, now)
        except Exception as exc:
            await db.rollback()
            logger.error("TEAMS", f"Overdue digest failed for tag board {board_id} ({type(exc).__name__})")
    return sent


class TagDigestService:
    """Once a minute in the web service: send_overdue_digests. Same shape as
    teams/retention.py::TeamRetentionService, and started beside it."""

    INTERVAL_SECONDS = 60

    def __init__(self):
        self._task = None

    async def start(self):
        if self._task is None:
            self._task = asyncio.create_task(self._run_loop())

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

    async def _run_loop(self):
        from app.database import AsyncSessionLocal
        from app.logger import logger

        while True:
            await asyncio.sleep(self.INTERVAL_SECONDS)
            try:
                async with AsyncSessionLocal() as db:
                    await send_overdue_digests(db)
            except Exception as exc:
                logger.error("TEAMS", f"Overdue digests failed ({type(exc).__name__})")


tag_digest_service = TagDigestService()
