"""Addresses whose mail server refused our email outright stop getting it
(app/email/blocks.py), with an admin unblock and the person's own test."""
import json

import aiosmtplib
import pytest
from datetime import datetime, timezone

from sqlalchemy import select

from app.config import settings
from app.email import base, blocks
from app.models import AuditEvent, EmailBlock
from tests.conftest import auth_headers

pytestmark = pytest.mark.asyncio


def refused(address, code=550, reply="5.1.1 No such user"):
    return aiosmtplib.SMTPRecipientsRefused([aiosmtplib.SMTPRecipientRefused(code, reply, address)])


@pytest.fixture
def smtp(monkeypatch, email_blocks_db):
    """Mail on, SMTP replaced. Set smtp.refuse[address] = exception to refuse."""
    monkeypatch.setattr(settings, "email_enabled", True)
    monkeypatch.setattr(settings, "email_recipient_allowlist", "")

    class Fake:
        sent: list = []
        refuse: dict = {}

    fake = Fake()
    fake.sent, fake.refuse = [], {}

    async def send(message, **kwargs):
        error = fake.refuse.get(message["To"])
        if error is not None:
            raise error
        fake.sent.append(message["To"])

    monkeypatch.setattr(base.aiosmtplib, "send", send)
    return fake


async def events(db, action):
    return (await db.execute(select(AuditEvent).where(AuditEvent.action == action))).scalars().all()


async def block_rows(db):
    return (await db.execute(select(EmailBlock).execution_options(populate_existing=True))).scalars().all()


# ========== WHAT COUNTS ==========

def test_only_permanent_recipient_refusals_count():
    assert blocks.permanent_refusals(refused("A@Mail.org", 550, "no")) == [("a@mail.org", 550, "no")]
    assert blocks.permanent_refusals(aiosmtplib.SMTPRecipientRefused(554, "5.7.1 blocked", "a@mail.org")) \
        == [("a@mail.org", 554, "5.7.1 blocked")]
    # 4xx is temporary (RFC 5321 4.2.1): greylisting, a full mailbox.
    assert blocks.permanent_refusals(refused("a@mail.org", 450, "try later")) == []
    # Our own problems: sign-in, sender, connection.
    assert blocks.permanent_refusals(aiosmtplib.SMTPAuthenticationError(535, "bad password")) == []
    assert blocks.permanent_refusals(aiosmtplib.SMTPSenderRefused(550, "no", "us@ours.org")) == []
    assert blocks.permanent_refusals(aiosmtplib.SMTPConnectError("down")) == []


# ========== BLOCKING AND SKIPPING ==========

async def test_a_refused_address_is_blocked_then_skipped(db, owner, smtp):
    smtp.refuse[owner.email] = refused(owner.email)
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await base.send_email(owner.email, "First", "<p>x</p>")

    [row] = await block_rows(db)
    assert (row.email, row.smtp_code, row.smtp_reply) == (owner.email, 550, "5.1.1 No such user")
    [event] = await events(db, "email.blocked")
    assert event.subject_user_id == owner.id and event.target_label == owner.email

    # The next email is skipped without an error, and counted.
    del smtp.refuse[owner.email]
    await base.send_email(owner.email, "Second", "<p>x</p>")
    await base.send_email_with_attachment(owner.email, "Log", "<p>x</p>", "a,b\n", "log.csv")
    assert smtp.sent == []
    [row] = await block_rows(db)
    assert row.skipped_count == 2 and row.last_skipped_at is not None


async def test_temporary_and_server_errors_block_nobody(db, owner, smtp):
    smtp.refuse[owner.email] = refused(owner.email, 452, "4.2.2 Mailbox full")
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await base.send_email(owner.email, "s", "<p>x</p>")
    smtp.refuse[owner.email] = aiosmtplib.SMTPAuthenticationError(535, "bad password")
    with pytest.raises(aiosmtplib.SMTPAuthenticationError):
        await base.send_email(owner.email, "s", "<p>x</p>")
    assert await block_rows(db) == []


async def test_other_addresses_still_get_mail(db, owner, other, smtp):
    smtp.refuse[owner.email] = refused(owner.email)
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await base.send_email(owner.email, "s", "<p>x</p>")
    await base.send_email(other.email, "s", "<p>x</p>")
    assert smtp.sent == [other.email]


async def test_a_sign_in_link_still_goes_and_lifts_the_block(db, owner, smtp):
    smtp.refuse[owner.email] = refused(owner.email)
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await base.send_email(owner.email, "s", "<p>x</p>")
    del smtp.refuse[owner.email]

    from app.email.auth import send_magic_link
    await send_magic_link(owner.email, "token")
    assert smtp.sent == [owner.email]
    assert await block_rows(db) == []
    [event] = await events(db, "email.unblocked")
    assert json.loads(event.details)["how"] == "accepted" and event.subject_user_id == owner.id


async def test_a_refused_sign_in_link_keeps_the_block(db, owner, smtp):
    smtp.refuse[owner.email] = refused(owner.email)
    from app.email.auth import send_magic_link
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await send_magic_link(owner.email, "token")
    assert len(await block_rows(db)) == 1


async def test_blocking_pauses_when_many_addresses_are_refused_at_once(db, smtp):
    # More than BREAKER_LIMIT in an hour is our mail server, not the addresses.
    addresses = [f"op{i}@mail.org" for i in range(blocks.BREAKER_LIMIT + 2)]
    for address in addresses:
        smtp.refuse[address] = refused(address, 550, "5.7.1 Relaying denied")
        with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
            await base.send_email(address, "s", "<p>x</p>")
    assert len(await block_rows(db)) == blocks.BREAKER_LIMIT
    assert len(await events(db, "email.blocking_paused")) == 1


# ========== ADMIN ==========

async def test_admin_lists_and_unblocks(client, db, admin, owner, smtp):
    smtp.refuse[owner.email] = refused(owner.email)
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await base.send_email(owner.email, "s", "<p>x</p>")

    res = await client.get("/api/email-blocks", headers=auth_headers(admin))
    assert res.status_code == 200
    body = res.json()
    assert body["paused_at"] is None
    [item] = body["blocks"]
    assert item["email"] == owner.email and item["account"]["callsign"] == owner.callsign

    users = (await client.get("/api/users", headers=auth_headers(admin))).json()
    assert {u["email"]: u["email_blocked"] for u in users}[owner.email] is True

    assert (await client.delete(f"/api/email-blocks/{item['id']}", headers=auth_headers(owner))).status_code == 403
    assert (await client.delete(f"/api/email-blocks/{item['id']}", headers=auth_headers(admin))).status_code == 204
    assert await block_rows(db) == []
    [event] = await events(db, "email.unblocked")
    assert event.actor_user_id == admin.id and json.loads(event.details)["how"] == "admin"


async def test_only_admins_see_the_list(client, owner):
    assert (await client.get("/api/email-blocks", headers=auth_headers(owner))).status_code == 403


# ========== THE PERSON'S OWN TEST ==========

async def test_own_block_and_test_email(client, db, owner, smtp):
    assert (await client.get("/api/email-blocks/me", headers=auth_headers(owner))).json() is None
    assert (await client.post("/api/email-blocks/me/test", headers=auth_headers(owner))).status_code == 400

    smtp.refuse[owner.email] = refused(owner.email, 550, "5.7.1 Message rejected as spam")
    with pytest.raises(aiosmtplib.SMTPRecipientsRefused):
        await base.send_email(owner.email, "s", "<p>x</p>")
    mine = (await client.get("/api/email-blocks/me", headers=auth_headers(owner))).json()
    assert mine["smtp_reply"] == "5.7.1 Message rejected as spam"

    # Refused again: the block stays and the reply comes back.
    res = (await client.post("/api/email-blocks/me/test", headers=auth_headers(owner))).json()
    assert res["delivered"] is False and "rejected as spam" in res["message"]
    assert len(await block_rows(db)) == 1

    # Accepted: the block is lifted.
    del smtp.refuse[owner.email]
    res = (await client.post("/api/email-blocks/me/test", headers=auth_headers(owner))).json()
    assert res["delivered"] is True
    assert await block_rows(db) == []


async def test_test_email_with_mail_switched_off_says_so(client, db, owner, email_blocks_db, monkeypatch):
    db.add(EmailBlock(email=owner.email, smtp_code=550, smtp_reply="no", blocked_at=datetime.now(timezone.utc)))
    await db.commit()
    monkeypatch.setattr(settings, "email_enabled", False)
    res = (await client.post("/api/email-blocks/me/test", headers=auth_headers(owner))).json()
    assert res["delivered"] is False and "switched off" in res["message"]
