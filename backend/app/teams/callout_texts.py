"""Deployments by text (TEAM-ACTIVATION-CALLOUTS.md 5.15; M3B-5, M3B-6).

Whoever saves a version chooses "Also text people"; it is off each time. Only
people who agreed to this team's texts get one (texting.agreed). A text is one
more way to be told: like an email, it is never recorded as reaching someone.

- queue() writes a "waiting" row for each text in the same transaction as the
  version, so what was counted is what goes. Over a limit, none go and nothing
  is saved until the box is cleared.
- send_waiting_texts() hands them over one at a time. A row is claimed, and
  committed, before its text leaves, so the request and the five-minute job
  never send the same one. Whether it may still go is asked again then.
- A text says who, what stage, the title and how to answer. Never the
  instructions, which stay behind sign-in.
- A reply is an answer only when it can mean one thing. Anything else is kept
  for the team's staff to read, and the person stays on the call list.
"""
import asyncio
import re
from collections import defaultdict
from datetime import timedelta
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.email.team_callout import STAGES
from app.email.team_planned import clock, day
from app.models import (
    Team, TeamCallout, TeamCalloutAnswer, TeamCalloutRecipient, TeamCalloutRevision, TeamMembership, TextConsent,
    TextMessage, TextNumber, TextReply, User,
)
from app.services import texting as X
from app.services.support import takes_donations
from app.teams import access as A
from app.teams import callout_emails
from app.teams import texting as TX
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history
from app.teams.people import account_label

# One that never went out, after a restart or an outage, is not sent hours
# late, and Twilio drops one still in its own queue after USEFUL.
FRESH, USEFUL = timedelta(minutes=30), timedelta(hours=1)
STUCK = timedelta(minutes=10)
TITLE_LENGTH, NOTE_LENGTH = 100, 500
HEARD_A_DAY = 10
CANT = "ECTLogger can't send texts for this team now. Clear Also text people, and call them."


# ========== THE WORDS ==========

def words(team, row_id, *, exercise, stage, title, answer_by, zone, told_at):
    """The whole text. told_at: when the version was made, so its times read
    the same in the preview, on the first try and after a restart."""
    title = X.plain(title)
    if len(title) > TITLE_LENGTH:
        title = title[:TITLE_LENGTH - 3].rstrip() + "..."
    said = [f"ECTLogger, {TX.short_name(team.name)}:"]
    if exercise:
        said.append("EXERCISE.")
    said.append(f"{STAGES[stage][0]}: {title}" + ("" if title.endswith((".", "!", "?")) else "."))
    if stage == "closed":
        said.append(STAGES[stage][1])
    else:
        if answer_by is not None:
            local, today = answer_by.astimezone(ZoneInfo(zone)), told_at.astimezone(ZoneInfo(zone)).date()
            on = "" if local.date() == today else f"{day(local)}, "
            said.append(f"Answer by {on}{clock(local)} {local:%Z}.")
        said.append(HOW_TO_ANSWER)
    said += [f"{link(team.id, row_id)}", "Reply STOP to opt out."]
    return " ".join(said)


HOW_TO_ANSWER = "Reply 1 if available, 2 if not, 3 to ask your team for a call."
GOT_IT = {"available": "You're marked available", "unavailable": "You're marked unavailable",
          "needs_call": "Your team can see that you want a call"}


def got_it(team, row_id, title, answer, *, changed):
    """What goes back for an answer, so nobody wonders whether it was heard.
    changed: the deployment has asked again since the version they answered.
    The title is left out when it would make a second segment."""
    lead = f"ECTLogger, {TX.short_name(team.name)}: Got it."
    if changed:
        return f"{lead} The deployment has changed since that text. Answer the new version here: {link(team.id, row_id)}"
    end = "To change your answer, reply 1, 2 or 3."
    full = f"{lead} {GOT_IT[answer]}: {X.plain(title)}. {end}"
    return full if X.segments(full) == 1 else f"{lead} {GOT_IT[answer]}. {end}"


def link(team_id, row_id):
    return f"{settings.frontend_url.rstrip('/')}/teams/{team_id}/deployments/{row_id}"


# ========== WHO WOULD GET ONE ==========

async def offered(db, access):
    """Whether this viewer may send this team's deployments by text now."""
    if not A.may_open_callouts(access):
        return False
    enabled = await db.scalar(select(Team.texting_enabled).where(Team.id == access.team_id))
    return A.may_text_callouts(access, bool(enabled)) and X.sending_ready(await X.load_settings(db))


async def _signed_up(db, team_id):
    """{user id: their number} for everyone on the team who may be texted."""
    return {user_id: number for _, user_id, number in (await db.execute(TX.agreed([team_id]))).all()}


async def texted_about(db, callout_id):
    """Who has been sent a text about this callout, by roster record."""
    return set(await db.scalars(select(TextMessage.membership_id).where(
        TextMessage.callout_id == callout_id, TextMessage.membership_id.is_not(None),
        TextMessage.status.not_in(("waiting", "skipped", "failed")))))


async def _had(db, callout_id, version):
    """The phones one version was already texted to, or tried on."""
    return set(await db.scalars(select(TextMessage.number_key).where(
        TextMessage.callout_id == callout_id, TextMessage.revision_number == version)))


async def sort_out(db, team_id, members, had=()):
    """(texts to send as [(member, number)], who gets none as [(member, why)]).
    One text a phone, whoever shares it. had: phones this version went to already."""
    numbers, texts, without, phones = await _signed_up(db, team_id), [], [], set(had)
    for member in members:
        number = numbers.get(member.user_id) if member.user_id is not None else None
        if member.user_id is None:
            without.append((member, "no_account"))
        elif number is None:
            without.append((member, "not_signed_up"))
        elif number.number_key in phones:
            without.append((member, "same_phone"))
        else:
            phones.add(number.number_key)
            texts.append((member, number))
    return texts, without


async def preview(db, team, zone, people, *, exercise, stage, title, answer_by, callout_id=None,
                  adding_to=None):
    """What would go, to how many, who gets none and why, and about how much.
    people: callouts.Person rows. adding_to: the version in force, when they
    are being added to it and nothing else changes. A new callout has no address yet, so its link
    is shown with an ellipsis and counted at a likely length."""
    told_at = X.now()
    if stage == "closed" and callout_id is not None:
        told = await texted_about(db, callout_id)
        people = [p for p in people if p.member.id in told]
    had = await _had(db, callout_id, adding_to) if adding_to is not None else ()
    texts, without = await sort_out(db, team.id, [p.member for p in people], had)
    by_id = {p.member.id: p for p in people}
    say = dict(exercise=exercise, stage=stage, title=title, answer_by=answer_by, zone=zone, told_at=told_at)
    body = words(team, callout_id or 10_000, **say)
    each = X.segments(body)
    site = await X.load_settings(db)
    return dict(
        body=body if callout_id else words(team, "...", **say), segments=each, count=len(texts),
        # One more segment each for the text that says their answer was heard.
        cost=round(len(texts) * (each + (stage != "closed")) * X.SEGMENT_COST, 2), left=await X.left_for(db, site, team) if site else 0,
        support_open=await takes_donations(db),
        # A county's leader agreed to their county's texts, if any. That isn't agreeing to the section's.
        without=[dict(**by_id[member.id].identity, reason="other_team" if by_id[member.id].county and why == "not_signed_up"
                      else why) for member, why in without])


# ========== QUEUEING (inside the transaction that saves the version) ==========

async def queue(db, team, access, callout_id, revision, member_ids):
    """One waiting row for each text. 409, and nothing saved, when texts can't
    go or the month has too few left: a sender who ticked the box must not
    think people were told."""
    site = await X.load_settings(db, lock=True)
    if not A.may_text_callouts(access, team.texting_enabled) or not X.sending_ready(site):
        raise HTTPException(409, CANT)
    if revision.stage == "closed":
        member_ids = set(member_ids) & await texted_about(db, callout_id)
    members = (await db.scalars(select(TeamMembership).where(TeamMembership.id.in_(member_ids))
                                .order_by(TeamMembership.id))).all()
    texts, _ = await sort_out(db, team.id, members, await _had(db, callout_id, revision.number))
    left = await X.left_for(db, site, team)
    if len(texts) > left:
        raise HTTPException(409, f"This needs {len(texts)} texts, and {left} are left this month. "
                                 "Clear Also text people, and call them.")
    db.add_all(TextMessage(
        purpose="deployment", team_id=team.id, user_id=member.user_id, number_key=number.number_key, status="waiting",
        created_at=X.now(), callout_id=callout_id, membership_id=member.id, revision_number=revision.number)
        for member, number in texts)
    if texts:
        exercise = await db.scalar(select(TeamCallout.exercise).where(TeamCallout.id == callout_id))
        record_team_history(db, team.id, "callout.texted", None, actor_label="ECTLogger", details={
            "callout_id": callout_id, "name": revision.title, "number": revision.number, "exercise": exercise,
            "people": len(texts)})
    return len(texts)


# ========== SENDING ==========

async def _claim(db, message_id):
    """Take one waiting text, and ask again whether it may go. Returns
    (account, number, words), or None. The update comes first: it takes the
    write lock, so a STOP or a new version is either seen here or comes after."""
    taken = await db.execute(update(TextMessage).where(TextMessage.id == message_id, TextMessage.status == "waiting")
                             .values(status="sending"))
    if not taken.rowcount:
        await db.rollback()
        return None
    message = await db.scalar(select(TextMessage).where(TextMessage.id == message_id)
                              .execution_options(populate_existing=True))
    site = await X.load_settings(db)
    row = message.callout_id and await db.get(TeamCallout, message.callout_id, populate_existing=True)
    team = row and await db.get(Team, row.team_id, populate_existing=True)
    revision = row and await db.scalar(select(TeamCalloutRevision).where(TeamCalloutRevision.callout_id == row.id)
                                       .order_by(TeamCalloutRevision.number.desc()).limit(1))
    number = None
    if team is not None and X.sending_ready(site) and team.texting_enabled and team.archived_at is None:
        number = (await _signed_up(db, team.id)).get(message.user_id)
        why = ("late" if X.now() - message.created_at > FRESH
               else "replaced" if revision.number != message.revision_number
               else "signed_off" if number is None or number.number_key != message.number_key else None)
    else:
        why = "off"
    if why is not None:
        message.status, message.reason = "skipped", why
        await db.commit()
        return None
    from app.teams.planned_emails import team_zone
    ready = (X.account_of(site), number.number, words(
        team, row.id, exercise=row.exercise, stage=revision.stage, title=revision.title, answer_by=revision.answer_by,
        zone=await team_zone(db, team.id), told_at=revision.created_at))
    await db.commit()
    return ready


async def send_waiting_texts(db, callout_id=None):
    """Hand over what is waiting, for one callout or for all of them. Returns how many Twilio took."""
    waiting = select(TextMessage.id).where(TextMessage.status == "waiting").order_by(TextMessage.id)
    if callout_id is not None:
        waiting = waiting.where(TextMessage.callout_id == callout_id)
    ids, taken = (await db.scalars(waiting)).all(), 0
    await db.rollback()
    for message_id in ids:
        ready = await _claim(db, message_id)
        if ready is None:
            continue
        result = await TX.hand_over(db, (message_id, *ready), useful_for=USEFUL)
        taken += result.status not in ("failed", "unknown")
    return taken


async def _send_later(bind, callout_id):
    from app.logger import logger
    try:
        async with AsyncSession(bind, expire_on_commit=False) as db:
            await send_waiting_texts(db, callout_id)
    except Exception as exc:
        logger.error("TEAMS", f"Texts about deployment {callout_id} failed ({type(exc).__name__})")


async def _side_by_side(*senders):
    await asyncio.gather(*senders)


async def _send_both(bind, callout_id):
    await _side_by_side(_send_later(bind, callout_id), callout_emails._send_later(bind, callout_id))


def schedule_callout_texts(background_tasks: BackgroundTasks, db, callout_id, *, emails=True):
    """Send once the response has gone out, and the emails beside them, each in
    a session of its own. Never one after the other: background tasks run in
    turn, and while Twilio hangs each text waits 15 seconds, long enough for the
    emails to pass their own cutoff and never go."""
    background_tasks.add_task(_send_both if emails else _send_later, db.bind, callout_id)


# ========== WHAT THE CALL LIST SHOWS ==========

SHOWN = {"sent": "sent", "delivered": "delivered", "read": "delivered", "failed": "failed", "undelivered": "failed",
         "canceled": "failed", "unknown": "unknown", "skipped": "not_sent"}


async def for_call_list(db, callout_id):
    """({membership: their latest text}, {membership: [replies that weren't answers]})."""
    texts, replies = {}, defaultdict(list)
    for row in await db.scalars(select(TextMessage).where(
            TextMessage.callout_id == callout_id, TextMessage.membership_id.is_not(None)).order_by(TextMessage.id)):
        status = SHOWN.get(row.status, "sending")
        if row.status == "sending" and row.provider_sid is None and X.now() - row.created_at > STUCK:
            status = "unknown"  # the server stopped before it heard back
        texts[row.membership_id] = dict(status=status, at=row.created_at, revision=row.revision_number,
                                        stopped=row.error_code == X.OPTED_OUT or row.reason == "signed_off")
    for row in await db.scalars(select(TextReply).where(TextReply.callout_id == callout_id, TextReply.meaning == "unclear")
                                .order_by(TextReply.id.desc())):
        replies[row.membership_id].append(dict(id=row.id, at=row.received_at, note=row.note))
    return texts, replies


# ========== REPLIES ==========
# Twilio's own opt-out words (docs/messaging/tutorials/advanced-opt-out, read
# 2026-12-25). It blocks the number itself and passes the text on. A message
# that starts by asking to stop counts too, though Twilio may not block that one.

STOP_WORDS = frozenset("stop unsubscribe end quit stopall revoke optout cancel".split()) | {
    "stop all", "opt out", "please stop", "please stop texting", "no more texts", "quit texting me"}
STOP_FIRST = ("stop", "please stop texting", "unsubscribe", "stopall", "optout", "opt out")
TWILIO_WORDS = frozenset("start unstop help info".split())  # Twilio answers these
# Only these two lift the block on every kind of number, so CONTINUE would sign up
# a phone no text can reach (docs/messaging/tutorials/advanced-opt-out, "Toll-Free",
# read 2026-12-26). YES is an answer here, and doesn't lift it on a toll-free number.
START_WORDS = frozenset(("start", "unstop"))
MEANINGS = {
    "1": "available", "available": "available", "yes": "available", "y": "available",
    "2": "unavailable", "unavailable": "unavailable", "not available": "unavailable", "no": "unavailable",
    "n": "unavailable", "3": "needs_call", "call": "needs_call", "call me": "needs_call",
}


def _said(body):
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (body or "").replace("'", "").replace("\u2019", "").lower()).split())


def asks_to_stop(body):
    said = _said(body)
    return said in STOP_WORDS or any(said.startswith(first + " ") for first in STOP_FIRST)


# Whether a text got to the phone, as far as Twilio has said. One that has only
# been handed over, or got no answer, may have.
ARRIVED = ("sent", "delivered", "read")
NEVER_ARRIVED = ("waiting", "skipped", "failed", "undelivered", "canceled")


def _version_read(texts):
    """The version a reply answers: the newest that got there. While Twilio
    has confirmed none, the oldest that may have. Too old a version leaves the
    person on the call list; too new a one would say they agreed to something
    they never saw. texts: [(version, status)]."""
    arrived = [version for version, status in texts if status in ARRIVED]
    return max(arrived) if arrived else min(version for version, _ in texts)


async def _could_be_about(db, key):
    """The callouts the phone's last text was about, whatever became of them
    since: a late "1" about a drill that has closed must not answer a
    deployment that is still open. More than one when Twilio hasn't said which
    of the last texts got there."""
    about = set()
    for callout_id, status in (await db.execute(
            select(TextMessage.callout_id, TextMessage.status).where(
                TextMessage.number_key == key, TextMessage.purpose == "deployment",
                TextMessage.status.not_in(NEVER_ARRIVED)).order_by(TextMessage.id.desc()))).all():
        about.add(callout_id)
        if status in ARRIVED:
            break
    return about


async def _open_ones(db, key):
    """{callout id: (callout, membership id, person, version)} for the open
    callouts this phone was texted about, while the person is still on them and
    their agreement stands. Texting may have been turned off since: what comes
    back about a text that went is still an answer."""
    rows = (await db.execute(
        select(TeamCallout, TextMessage, User)
        .join(TextMessage, TextMessage.callout_id == TeamCallout.id)
        .join(TeamMembership, TeamMembership.id == TextMessage.membership_id)
        .join(User, User.id == TeamMembership.user_id)
        .join(Team, Team.id == TeamCallout.team_id)
        .join(TextNumber, TextNumber.user_id == User.id)
        .where(TextNumber.number_key == key, TextNumber.confirmed_at.is_not(None), User.is_active.is_(True),
               Team.archived_at.is_(None), select(TextConsent.id).where(
                   TextConsent.user_id == User.id, TextConsent.team_id == Team.id, TextConsent.number_key == key,
                   TextConsent.withdrawn_at.is_(None)).exists(),
               TextMessage.number_key == key, TextMessage.purpose == "deployment", TeamCallout.closed_at.is_(None),
               TextMessage.status.not_in(NEVER_ARRIVED), TeamMembership.stage.in_(TEAMMATE_STAGES))
        .order_by(TextMessage.id))).all()
    found, texts = {}, defaultdict(list)
    for row, message, user in rows:
        texts[row.id].append((message.revision_number, message.status))
        newest = select(func.max(TeamCalloutRevision.number)).where(
            TeamCalloutRevision.callout_id == row.id).scalar_subquery()
        on_it = await db.scalar(select(TeamCalloutRecipient.id).join(
            TeamCalloutRevision, TeamCalloutRevision.id == TeamCalloutRecipient.revision_id).where(
            TeamCalloutRevision.callout_id == row.id, TeamCalloutRevision.number == newest,
            TeamCalloutRecipient.membership_id == message.membership_id))
        if on_it is not None:
            found[row.id] = (row, message.membership_id, user)
    return {i: (*one, _version_read(texts[i])) for i, one in found.items()}


async def receive(db, sid, sender, body, opt_out):
    """One text from a phone, once. Returns what to send back after the commit
    as (message id, account, number, words), or None.

    An answer that was understood gets a short text back (_heard). One a day at
    most says that a reply wasn't recorded."""
    number = X.normalize_number(sender)
    if number is None:
        return None
    key = X.number_key(number)
    site = await X.load_settings(db, lock=True)
    owners = (await db.scalars(select(TextNumber).where(TextNumber.number_key == key))).all()
    if not owners or await db.scalar(select(TextReply.id).where(TextReply.provider_sid == sid)) is not None:
        return None
    reply = TextReply(provider_sid=sid, meaning="stop", received_at=X.now(),
                      user_id=owners[0].user_id if len(owners) == 1 else None)
    if opt_out == "STOP" or asks_to_stop(body):
        await TX.phone_said_stop(db, key)
        db.add(reply)
        return None
    if _said(body) in START_WORDS:
        reply.meaning = "start"
        return await _start_again(db, site, key, number, reply)
    # Twilio may mark YES as its own word for coming back (OptOutType START). From
    # someone whose agreement stands it is an answer; after STOP, nobody is found below.
    if _said(body) in TWILIO_WORDS or (opt_out and _said(body) not in MEANINGS):
        return None
    # Only confirmed phones: anyone can type a number they don't have.
    owners = [owner for owner in owners if owner.confirmed_at is not None]
    waiting = await _open_ones(db, key)
    if not waiting:
        if owners:  # kept without its words, so the same one sent again later answers nothing
            reply.meaning = "none"
            db.add(reply)
        return None
    meaning = MEANINGS.get(_said(body))
    row, membership_id, user, version = next(iter(waiting.values()))
    clear = len(waiting) == 1 and await _could_be_about(db, key) == {row.id}
    if meaning and clear and len(owners) == 1:
        reply.meaning, reply.callout_id, reply.membership_id = "answer", row.id, membership_id
        before = (await db.execute(select(
            TeamCalloutAnswer.answer, TeamCalloutAnswer.revision_number, TeamCalloutAnswer.channel).where(
            TeamCalloutAnswer.callout_id == row.id, TeamCalloutAnswer.membership_id == membership_id)
            .order_by(TeamCalloutAnswer.id.desc()).limit(1))).first()
        db.add(TeamCalloutAnswer(
            callout_id=row.id, membership_id=membership_id, revision_number=version, answer=meaning, channel="text",
            at=X.now(), recorded_at=X.now(), recorded_by_id=user.id, recorded_by_label=account_label(user)))
        db.add(reply)
        return await _heard(db, site, key, number, owners[0], row, membership_id, version, meaning, before)
    reply.meaning = "unclear"
    team = await db.get(Team, row.team_id)
    # Which team it was meant for isn't always known, and then no team is shown the words.
    if len(waiting) > 1:
        back = (f"ECTLogger: More than one deployment is waiting for you, so your reply wasn't recorded. "
                f"Answer each one here: {settings.frontend_url.rstrip('/')}/teams")
    elif not clear:
        back = (f"ECTLogger, {TX.short_name(team.name)}: Your reply may have been about another deployment, so it "
                f"wasn't recorded. Answer this one here: {link(team.id, row.id)}")
    else:
        reply.callout_id = row.id
        if len(owners) == 1:
            reply.membership_id, reply.note = membership_id, (body or "").strip()[:NOTE_LENGTH] or None
        lead = f"ECTLogger, {TX.short_name(team.name)}:"
        back = (f"{lead} Your team can read your reply, but it wasn't recorded as an answer. {HOW_TO_ANSWER} "
                f"{link(team.id, row.id)}" if len(owners) == 1 else
                f"{lead} More than one member uses this phone, so your reply wasn't recorded. "
                f"Answer here: {link(team.id, row.id)}")
    back += " Reply STOP to opt out."
    db.add(reply)
    if not X.sending_ready(site) or await db.scalar(select(TextMessage.id).where(
            TextMessage.purpose == "reply", TextMessage.number_key == key,
            TextMessage.created_at > X.now() - timedelta(days=1)).limit(1)) is not None:
        return None
    message_id = await TX.reserve(db, site, "reply", row.team_id, owners[0])
    return message_id and (message_id, X.account_of(site), number, back)


async def _heard(db, site, key, number, owner, row, membership_id, version, answer, before):
    """The text back for an answer. None for the same answer sent again, which
    was told already, nor past HEARD_A_DAY, so two machines can't go on all
    night. It counts as a small text (texting.small_share)."""
    if before == (answer, version, "text") or not X.sending_ready(site):
        return None
    if await db.scalar(select(func.count(TextMessage.id)).where(
            TextMessage.purpose == "answered", TextMessage.number_key == key,
            TextMessage.created_at > X.now() - timedelta(days=1))) >= HEARD_A_DAY:
        return None
    team = await db.get(Team, row.team_id)
    asked = await db.scalar(select(func.max(TeamCalloutRevision.number)).where(
        TeamCalloutRevision.callout_id == row.id, TeamCalloutRevision.asks_again.is_(True)))
    title = await db.scalar(select(TeamCalloutRevision.title).where(TeamCalloutRevision.callout_id == row.id)
                            .order_by(TeamCalloutRevision.number.desc()).limit(1))
    back = got_it(team, row.id, title, answer, changed=asked is not None and version < asked)
    message_id = await TX.reserve(db, site, "answered", row.team_id, owner)
    return message_id and (message_id, X.account_of(site), number, back)


async def _start_again(db, site, key, number, reply):
    """START: bring back what STOP ended, and say for which teams. Once a day
    at most, so STOP and START in turn can't run up the bill."""
    came_back = await TX.phone_said_start(db, key) if X.sending_ready(site) else None
    if came_back is None:
        return None
    db.add(reply)
    owner, teams = came_back
    if await db.scalar(select(TextMessage.id).where(
            TextMessage.purpose == "restart", TextMessage.number_key == key,
            TextMessage.created_at > X.now() - timedelta(days=1)).limit(1)) is not None:
        return None
    message_id = await TX.reserve(db, site, "restart", None, owner)
    return message_id and (message_id, X.account_of(site), number, TX.restart_text(teams))


async def reported(db, message_id, sid, status, error_code):
    """Twilio's report on one text."""
    known = X.HANDED_OVER[:4] + X.SENT + X.FINISHED
    if status not in known or not await X.settle(db, message_id, status, sid=sid, error_code=error_code):
        return
    message = await db.get(TextMessage, message_id, populate_existing=True)
    # Not for a code: that person has just agreed, and the code's own page says to text START.
    if error_code == X.OPTED_OUT and message.purpose != "code":
        await X.load_settings(db, lock=True)
        await TX.phone_said_stop(db, message.number_key)
