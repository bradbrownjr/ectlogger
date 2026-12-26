"""Who has agreed to get a team's texts (TEAM-ACTIVATION-CALLOUTS.md 5.15, M3B-4).

- Only the member agrees, signed in, on their own record. "Okay to text" on the
  roster says a teammate may text them from their own phone; it is not this.
- The agreement keeps the exact words shown beside the box, the number they
  were about (as a keyed hash) and the time. Taking it back keeps the row.
- One number an account, confirmed by a code sent to it. Changing it withdraws
  every agreement, since each was about the old number.
- Agreeing comes first and the code second: the code is itself a text, and the
  site can't send any until its number is approved.

agreed() is the only test of whether someone may be texted, and has to be asked
again when a text goes out: signing up is no promise that still holds then.

Every write takes the team's lock, then the settings row's (texting.load_settings),
so two pages can't spend the same last text or leave two numbers on one account.

Wording follows Twilio's toll-free checklist, read 2026-12-25
(help.twilio.com/articles/13264118705051): who texts, what about, "Message
frequency varies", "Message and data rates may apply", HELP, STOP, a box that
starts empty, consent that nothing else depends on, and links to the terms and
the privacy policy beside it.
"""
import hashlib
import hmac
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import func, or_, select, update

from app.models import Team, TeamCallout, TeamMembership, TeamMemberProfile, TextConsent, TextMessage, TextNumber, TextReply, User
from app.services import texting as X
from app.teams import access as A
from app.teams.constants import TEAMMATE_STAGES
from app.teams.history import record_team_history

NOTICE_DATE = "2026-12-25"  # change with the words below
CODE_TRIES = 5
CODES_A_DAY = 5
CODE_GAP = timedelta(minutes=1)
CLOSED = "This team isn't taking sign-ups for texts."
NOT_READY = "ECTLogger can't send texts yet. Your agreement is saved, and you can confirm your number once it can."
MONTH_FULL = "ECTLogger has sent all the texts it can this month. Try again next month."


# ========== THE WORDS ==========

def notice(site, team_name):
    """(version, text) of what the member agrees to. The version changes with
    any word of it, the team's name and who runs the site included."""
    text = (
        f"I agree to get recurring text messages from ECTLogger, run by {site.operator_name}, at this number, "
        f"about deployments, exercises and drills for {team_name}, and a code to confirm the number. "
        "Message frequency varies. Message and data rates may apply. Reply STOP to opt out or HELP for help. "
        "Texts are optional, and saying no changes nothing else on the team."
    )
    return f"{NOTICE_DATE}.{hashlib.sha256(text.encode()).hexdigest()[:8]}", text


def short_name(team_name):
    team_name = X.plain(team_name)
    return team_name if len(team_name) <= 60 else team_name[:57].rstrip() + "..."


def code_text(team_name, code):
    return (f"ECTLogger: {code} is your code to confirm this number for texts from {short_name(team_name)}. "
            "It works for 10 minutes. Reply STOP to opt out.")


def restart_text(team_names):
    shown = [short_name(name) for name in team_names[:3]]
    more = len(team_names) - len(shown)
    return (f"ECTLogger: You're signed up again for texts from {', '.join(shown)}"
            + (f" and {more} more" if more else "") + ". Msg frequency varies. Msg & data rates may apply. "
            "Reply HELP for help, STOP to opt out.")


def welcome_text(team_name):
    return (f"ECTLogger, {short_name(team_name)}: You're signed up for texts about deployments, exercises and drills. "
            "Msg frequency varies. Msg & data rates may apply. Reply HELP for help, STOP to opt out.")


# ========== READING ==========

def _live(user_id):
    """The agreements that still count: not withdrawn, and about the number the account has now."""
    return (select(TextConsent).join(TextNumber, TextNumber.user_id == TextConsent.user_id)
            .where(TextConsent.user_id == user_id, TextConsent.withdrawn_at.is_(None),
                   TextConsent.number_key == TextNumber.number_key))


async def own_consent(db, user_id, team_id):
    return await db.scalar(_live(user_id).where(TextConsent.team_id == team_id)
                           .order_by(TextConsent.id.desc()).limit(1))


async def own_number(db, user_id):
    return await db.scalar(select(TextNumber).where(TextNumber.user_id == user_id)
                           .execution_options(populate_existing=True))


def agreed(team_ids):
    """Rows of (team_id, user_id, TextNumber) for everyone who may be texted
    now: a teammate with a working account and a confirmed number, whose
    agreement stands, on a team that has texting on."""
    return (select(TextConsent.team_id, TextConsent.user_id, TextNumber).distinct()
            .join(TextNumber, TextNumber.user_id == TextConsent.user_id)
            .join(User, User.id == TextConsent.user_id)
            .join(Team, Team.id == TextConsent.team_id)
            .join(TeamMembership, (TeamMembership.team_id == TextConsent.team_id)
                  & (TeamMembership.user_id == TextConsent.user_id))
            .where(TextConsent.team_id.in_(team_ids), TextConsent.withdrawn_at.is_(None),
                   TextConsent.number_key == TextNumber.number_key, TextNumber.confirmed_at.is_not(None),
                   TeamMembership.stage.in_(TEAMMATE_STAGES), User.is_active.is_(True),
                   Team.texting_enabled.is_(True), Team.archived_at.is_(None)))


async def _other_teams(db, user_id, team_id):
    """Names of the other teams whose texts would stop if the number changed."""
    ids = _live(user_id).where(TextConsent.team_id != team_id).with_only_columns(TextConsent.team_id)
    return list(await db.scalars(select(Team.name).where(Team.id.in_(ids)).order_by(Team.name)))


async def status(db, team, access, user):
    """What the member's own page shows."""
    site = await X.load_settings(db)
    consent = await own_consent(db, user.id, team.id)
    number = await own_number(db, user.id)
    offered = X.signup_open(site) and A.may_sign_up_for_texts(access, team.texting_enabled)
    suggested = None
    if offered and number is None:
        suggested = X.normalize_number(await db.scalar(
            select(TeamMemberProfile.phone_cell).where(TeamMemberProfile.membership_id == access.membership_id)) or "")
    version, text = notice(site, team.name) if offered else (None, None)
    waiting = number is not None and number.code_hash is not None and number.code_expires_at > X.now()
    blocked = waiting and await db.scalar(select(TextMessage.error_code).where(
        TextMessage.purpose == "code", TextMessage.user_id == user.id, TextMessage.number_key == number.number_key)
        .order_by(TextMessage.id.desc()).limit(1)) == X.OPTED_OUT
    return {
        "offered": offered, "can_confirm": offered and X.sending_ready(site),
        "notice_version": version, "notice_text": text,
        "agreed_at": consent.agreed_at if consent else None,
        "number": number.number if number else None, "suggested_number": suggested,
        "confirmed": number is not None and number.confirmed_at is not None,
        "code_sent": waiting, "text_start_to": site.from_number if blocked and site else None,
        "texts_from": site.from_number if offered else None,
        "other_teams": await _other_teams(db, user.id, team.id),
    }


async def own_download(db, user_id, team_id):
    """For Download my record: what they agreed to, at which number now, and when, the texts sent and what they sent back."""
    rows = (await db.scalars(select(TextConsent).where(
        TextConsent.user_id == user_id, TextConsent.team_id == team_id).order_by(TextConsent.id))).all()
    if not rows:
        return None
    number = await own_number(db, user_id)
    sent_back = await db.execute(select(TextReply.received_at, TextReply.meaning, TextReply.note)
                                 .join(TeamCallout, TeamCallout.id == TextReply.callout_id)
                                 .where(TextReply.user_id == user_id, TeamCallout.team_id == team_id)
                                 .order_by(TextReply.id))
    sent = await db.execute(select(TextMessage.created_at, TextMessage.purpose, TextMessage.status).where(
        TextMessage.user_id == user_id, TextMessage.team_id == team_id).order_by(TextMessage.id))
    return {"number": number.number if number else None,
            "number_confirmed_at": number.confirmed_at if number else None,
            "sent": [{"at": at, "kind": purpose, "status": status} for at, purpose, status in sent],
            "replies": [{"at": at, "meaning": meaning, "text": note} for at, meaning, note in sent_back],
            "agreements": [{"agreed_to": row.notice_text, "agreed_at": row.agreed_at,
                            "withdrawn_at": row.withdrawn_at, "withdrawn_how": row.withdrawn_how} for row in rows]}


# ========== AGREEING AND STOPPING ==========

async def _open_site(db, team, access):
    """The settings row, locked, while this member may still sign up. Asked
    under the locks: an administrator may just have turned texting off."""
    site = await X.load_settings(db, lock=True)
    if not X.signup_open(site) or not A.may_sign_up_for_texts(access, team.texting_enabled):
        raise HTTPException(409, CLOSED)
    return site


async def withdraw(db, how, *where):
    """Withdraw every standing agreement that matches. Returns their team ids."""
    rows = (await db.scalars(select(TextConsent).where(TextConsent.withdrawn_at.is_(None), *where))).all()
    for row in rows:
        row.withdrawn_at, row.withdrawn_how = X.now(), how
    return sorted({row.team_id for row in rows})


async def _no_way_back(db, *where):
    """START from the phone no longer brings these back."""
    await db.execute(update(TextConsent).where(TextConsent.withdrawn_how == "stop", *where).values(withdrawn_how="stop_final"))


async def left_team(db, membership):
    """Leaving a team ends its texts for good: coming back takes a new agreement."""
    if membership.user_id is not None:
        theirs = TextConsent.user_id == membership.user_id, TextConsent.team_id == membership.team_id
        await withdraw(db, "left_team", *theirs)
        await _no_way_back(db, *theirs)


async def before_merge(db, source_id, target_id):
    """Two accounts are becoming one (services/account_merge.py), and the
    source's agreements move with it. They stand only where the person can't
    have said otherwise on the account that is kept: it never signed up for
    texts, and the person is still on that team. Otherwise they sign up again.
    Asked after unlink_duplicate_memberships, so one record a team is left."""
    still_on = select(TeamMembership.team_id).where(
        TeamMembership.user_id.in_((source_id, target_id)), TeamMembership.stage.in_(TEAMMATE_STAGES))
    kept_signed_up = await own_number(db, target_id) is not None
    for team_id in await withdraw(db, "account_merged", TextConsent.user_id == source_id,
                                  *(() if kept_signed_up else (TextConsent.team_id.not_in(still_on),))):
        own = await db.scalar(select(TeamMembership).where(
            TeamMembership.team_id == team_id, TeamMembership.user_id.in_((source_id, target_id))).limit(1))
        record_team_history(db, team_id, "member.texts_off", None, own, {"how": "account_merged"},
                            actor_label="ECTLogger")
    await db.flush()
    await _no_way_back(db, TextConsent.user_id == source_id)


async def phone_said_stop(db, key):
    """STOP came from this phone, or Twilio says it did (error 21610). It ends
    every team's texts to the number, since they share one sender, whoever's
    account it is on. The number has to be confirmed again too: Twilio goes on
    refusing it until the phone texts START, and the code is where that shows."""
    owners = {row.user_id: row for row in await db.scalars(select(TextNumber).where(TextNumber.number_key == key))}
    standing = (await db.execute(select(TextConsent.user_id, TextConsent.team_id).distinct().where(
        TextConsent.number_key == key, TextConsent.withdrawn_at.is_(None)))).all()
    # START brings back only what the phone's holder had agreed to. Someone who
    # typed this number and never confirmed it gets nothing from the holder's START.
    held = [user_id for user_id, row in owners.items() if row.confirmed_at is not None]
    await withdraw(db, "stop", TextConsent.number_key == key, TextConsent.user_id.in_(held))
    await withdraw(db, "stop_final", TextConsent.number_key == key, TextConsent.user_id.not_in(held))
    for user_id, team_id in standing:
        own = await db.scalar(select(TeamMembership).where(
            TeamMembership.team_id == team_id, TeamMembership.user_id == user_id))
        record_team_history(db, team_id, "member.texts_off", await db.get(User, user_id), own, {"how": "stop"})
    for number in owners.values():
        number.confirmed_at = number.code_hash = number.code_expires_at = None


async def phone_said_start(db, key):
    """START came from this phone, and Twilio has told the person they are
    signed up again. So they are: each agreement STOP ended stands again, on
    the same words, for an account that had confirmed this number and is still
    on that team, while the team uses texts. Never one ended any other way: only
    the last thing that happened to a team's agreement counts. The text itself
    shows the phone is theirs, so no new code. Returns (an account's number,
    names of every team that may text the phone now), or None when nothing came back."""
    await db.flush()
    back = {}
    for number in (await db.scalars(select(TextNumber).where(TextNumber.number_key == key)
                                    .order_by(TextNumber.id).execution_options(populate_existing=True))).all():
        user = await db.get(User, number.user_id)
        if number.number is None or user is None or not user.is_active:
            continue
        last = {row.team_id: row for row in await db.scalars(
            select(TextConsent).where(TextConsent.user_id == user.id).order_by(TextConsent.id))}
        for team_id, row in last.items():
            if row.withdrawn_how != "stop" or row.number_key != key:
                continue
            own = await db.scalar(select(TeamMembership).join(Team, Team.id == TeamMembership.team_id).where(
                TeamMembership.team_id == team_id, TeamMembership.user_id == user.id,
                TeamMembership.stage.in_(TEAMMATE_STAGES), Team.texting_enabled.is_(True), Team.archived_at.is_(None)))
            if own is None:
                continue
            db.add(TextConsent(user_id=user.id, team_id=team_id, number_key=key, notice_version=row.notice_version,
                               notice_text=row.notice_text, agreed_at=X.now()))
            record_team_history(db, team_id, "member.texts_on", user, own, {"how": "start"})
            number.confirmed_at = number.confirmed_at or X.now()
            number.code_hash = number.code_expires_at = None
            back[user.id] = number
    if not back:
        return None
    await db.flush()
    ids = {team_id for team_id, user_id, _ in (await db.execute(agreed(select(Team.id)))).all() if user_id in back}
    names = list(await db.scalars(select(Team.name).where(Team.id.in_(ids)).order_by(func.lower(Team.name))))
    return next(iter(back.values())), names


async def hand_over(db, prepared, *, useful_for=None):
    """Send one counted text, after the transaction that counted it, and write
    down what became of it. prepared: (message id, account, number, words).
    A phone that Twilio says replied STOP loses its agreements here, whatever
    the text was, unless it was the code: that person has just agreed, and the
    code's own page says to text START."""
    message_id, account, number, words = prepared
    result = await X.send(account, number, words, message_id, useful_for=useful_for)
    await X.finish(db, message_id, result)
    if result.error_code == X.OPTED_OUT:
        await X.load_settings(db, lock=True)
        if await db.scalar(select(TextMessage.purpose).where(TextMessage.id == message_id)) != "code":
            await phone_said_stop(db, X.number_key(number))
        await db.commit()
    return result


async def forget_account(db, user_id):
    """Before an account is deleted. SQLite enforces no cascade and reuses ids,
    so the next account given this one would inherit the number and the agreements."""
    from sqlalchemy import delete
    await db.execute(delete(TextConsent).where(TextConsent.user_id == user_id))
    await db.execute(delete(TextNumber).where(TextNumber.user_id == user_id))
    for model in (TextMessage, TextReply):
        await db.execute(update(model).where(model.user_id == user_id).values(user_id=None))


async def agree(db, team, access, user, membership, typed, version):
    """Record the agreement. Returns whether to send the welcome text now: the
    number was already confirmed for another team."""
    site = await _open_site(db, team, access)
    current, text = notice(site, team.name)
    if version != current:
        raise HTTPException(409, "The wording changed since you opened this page. Reload it and read it again.")
    wanted = X.normalize_number(typed)
    if wanted is None:
        raise HTTPException(422, "Enter a US or Canadian cell phone number, such as 207-555-0123.")
    key = X.number_key(wanted)
    number = await own_number(db, user.id)
    if number is None:
        number = TextNumber(user_id=user.id, number=wanted, number_key=key, created_at=X.now())
        db.add(number)
    elif number.number_key != key or number.number is None:
        for team_id in await withdraw(db, "number_changed", TextConsent.user_id == user.id):
            if team_id != team.id:
                own = await db.scalar(select(TeamMembership).where(
                    TeamMembership.team_id == team_id, TeamMembership.user_id == user.id))
                record_team_history(db, team_id, "member.texts_off", user, own, {"how": "number_changed"})
        number.number, number.number_key, number.confirmed_at = wanted, key, None
        number.code_hash = number.code_expires_at = None
    await db.flush()
    if await own_consent(db, user.id, team.id) is not None:
        return False
    db.add(TextConsent(user_id=user.id, team_id=team.id, number_key=key, notice_version=current, notice_text=text,
                       agreed_at=X.now()))
    record_team_history(db, team.id, "member.texts_on", user, membership)
    return number.confirmed_at is not None and X.sending_ready(site)


async def stop(db, team, user, membership):
    if await withdraw(db, "member", TextConsent.user_id == user.id, TextConsent.team_id == team.id):
        record_team_history(db, team.id, "member.texts_off", user, membership, {"how": "member"})


# ========== CONFIRMING THE NUMBER ==========

async def reserve(db, site, purpose, team_id, number):
    """Count a small text (a code, a welcome, a reply) against the month before
    it is sent, so two at once can't both take the last one. The caller commits,
    then sends. The month's last fifth is kept for deployments."""
    if await X.texts_this_month(db) >= X.small_share(site.monthly_limit):
        return None
    message = TextMessage(purpose=purpose, team_id=team_id, user_id=number.user_id, number_key=number.number_key,
                          status="sending", created_at=X.now())
    db.add(message)
    await db.flush()
    return message.id


async def start_code(db, team, access, user):
    """Make a code and count its text. Returns what to send after the commit:
    (message id, account, number, words)."""
    site = await _open_site(db, team, access)
    number = await own_number(db, user.id)
    if number is None or number.number is None or await own_consent(db, user.id, team.id) is None:
        raise HTTPException(409, "Agree to get texts first.")
    if number.confirmed_at is not None:
        raise HTTPException(409, "Your number is already confirmed.")
    if not X.sending_ready(site):
        raise HTTPException(409, NOT_READY)
    # Counted by account and by number, so neither a second account nor a
    # changed number gets someone else's phone more codes.
    count, last = (await db.execute(select(func.count(TextMessage.id), func.max(TextMessage.created_at)).where(
        TextMessage.purpose == "code", TextMessage.created_at > X.now() - timedelta(days=1),
        or_(TextMessage.user_id == user.id, TextMessage.number_key == number.number_key)))).one()
    if count >= CODES_A_DAY:
        raise HTTPException(429, "That's all the codes you can get today. Try again tomorrow.")
    if last is not None and X.now() - last < CODE_GAP:
        raise HTTPException(429, "A code was just sent. Wait a minute before you ask for another.")
    message_id = await reserve(db, site, "code", team.id, number)
    if message_id is None:
        raise HTTPException(409, MONTH_FULL)
    code = X.new_code()
    number.code_hash, number.code_tries = X.code_hash(code, number.number_key), 0
    number.code_expires_at = X.now() + X.CODE_LASTS
    return message_id, X.account_of(site), number.number, code_text(team.name, code)


async def confirm_code(db, team, access, user, typed):
    """Check a code: "confirmed", "already", or "wrong", when the caller
    commits the try before refusing."""
    await _open_site(db, team, access)
    number = await own_number(db, user.id)
    if number is None or await own_consent(db, user.id, team.id) is None:
        raise HTTPException(409, "Agree to get texts first.")
    if number.confirmed_at is not None:
        return "already"
    if number.code_hash is None or number.code_expires_at <= X.now() or number.code_tries >= CODE_TRIES:
        raise HTTPException(409, "That code no longer works. Ask for a new one.")
    number.code_tries += 1
    if not hmac.compare_digest(number.code_hash, X.code_hash(typed, number.number_key)):
        return "wrong"
    number.confirmed_at, number.code_hash, number.code_expires_at = X.now(), None, None
    return "confirmed"


async def start_welcome(db, team, user):
    """What to send to say the sign-up worked, or None when it can't go (the
    month is full) or went today already: turning texts off and on again must
    not run up the bill. Twilio asks for one when someone joins a recurring program."""
    site = await X.load_settings(db, lock=True)
    number = await own_number(db, user.id)
    if not X.sending_ready(site) or number is None or number.number is None:
        return None
    # Asked again: they may have stopped, or changed the number, since it was confirmed.
    if number.confirmed_at is None or await own_consent(db, user.id, team.id) is None:
        return None
    if await db.scalar(select(TextMessage.id).where(
            TextMessage.purpose == "welcome", TextMessage.user_id == user.id, TextMessage.team_id == team.id,
            TextMessage.created_at > X.now() - timedelta(days=1)).limit(1)) is not None:
        return None
    message_id = await reserve(db, site, "welcome", team.id, number)
    return message_id and (message_id, X.account_of(site), number.number, welcome_text(team.name))
