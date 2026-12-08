"""
Per-net email subjects carry the net's date, and every email has a unique
Message-ID in the From domain, a Date header, and a text/plain part.

GitHub #19: weekly emails for the same net had identical subjects, so mail
apps threaded them together and a subscriber read last week's "Net Active"
email (and its NCS). GitHub #22: a closing log was accepted by our relay and
lost at Outlook.com; the messages had no Date header, and a Message-ID that
was a hash of address and subject in the relay's domain, so every send of
one subject to one person shared it.
"""
import json
from datetime import datetime
from email.utils import parsedate_to_datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.config import settings
from app.email import base, net_lifecycle, net_log_hold, reminders
from app.email.net_logs import build_ics309_log_email, build_net_log_email
from app.models import Net, NetStatus, NetTemplate
from app.utils import format_net_date, net_date_label, net_time_zone

NY = ZoneInfo("America/New_York")


# ========== DATE HELPER ==========

def test_format_net_date_short_and_long():
    day = datetime(2026, 12, 3, 19, 0)
    assert format_net_date(day) == "Thu, Dec 3"
    # The long form is the one the reminder bodies have always shown.
    assert format_net_date(day, long=True) == day.strftime("%A, %B %d, %Y") == "Thursday, December 03, 2026"


def test_net_date_label_converts_to_the_nets_zone():
    # 7:30 PM Thursday in New York is 00:30 Friday in UTC.
    net = SimpleNamespace(scheduled_start_time=datetime(2026, 12, 4, 0, 30), started_at=None, created_at=None)
    assert net_date_label(net, NY) == "Thu, Dec 3"
    assert net_date_label(net, None) == "Fri, Dec 4"
    assert net_date_label(net, NY, long=True) == "Thursday, December 03, 2026"


def test_net_date_label_falls_back_for_ad_hoc_nets():
    started = SimpleNamespace(scheduled_start_time=None, started_at=datetime(2026, 12, 4, 0, 30),
                              created_at=datetime(2026, 11, 1))
    assert net_date_label(started, NY) == "Thu, Dec 3"
    created = SimpleNamespace(scheduled_start_time=None, started_at=None, created_at=datetime(2026, 11, 1, 12))
    assert net_date_label(created, NY) == "Sun, Nov 1"
    assert net_date_label(SimpleNamespace(), NY) == ""


@pytest.mark.asyncio
async def test_net_time_zone_is_the_schedules_then_the_managers(db, owner):
    template = NetTemplate(name="Club Net", owner_id=owner.id, schedule_type="weekly",
                           schedule_config=json.dumps({"timezone": "America/Chicago", "time": "19:00"}))
    db.add(template)
    await db.flush()
    from_schedule = Net(name="Club Net", owner_id=owner.id, template_id=template.id, status=NetStatus.SCHEDULED)
    ad_hoc = Net(name="Ad hoc", owner_id=owner.id, status=NetStatus.DRAFT)
    db.add_all([from_schedule, ad_hoc])
    await db.commit()

    assert await net_time_zone(db, from_schedule) == ZoneInfo("America/Chicago")
    assert await net_time_zone(db, ad_hoc) is None  # manager has no zone: UTC
    owner.timezone = "America/Denver"
    await db.commit()
    assert await net_time_zone(db, ad_hoc) == ZoneInfo("America/Denver")


# ========== SUBJECTS ==========

@pytest.fixture
def subjects(monkeypatch):
    sent = []

    async def fake_send_email(**kwargs):
        sent.append(kwargs["subject"])

    for module in (net_lifecycle, reminders, net_log_hold):
        monkeypatch.setattr(module, "send_email", fake_send_email)
    return sent


@pytest.mark.asyncio
async def test_net_active_subject_has_the_date(subjects):
    await net_lifecycle.send_net_notification(["a@example.com"], "Club Net", 1, "Thu, Dec 3")
    assert subjects == ["📻 Net Active: Club Net - Thu, Dec 3"]


@pytest.mark.asyncio
async def test_one_hour_reminder_subjects_have_the_date(subjects):
    common = dict(to_email="a@example.com", recipient_name="Pat", recipient_callsign="N1PAT",
                  net_name="Club Net", net_date="Thursday, December 03, 2026", net_short_date="Thu, Dec 3",
                  net_time="07:00 PM", frequencies=[], net_url="https://example.test/nets/1")
    await reminders.send_subscriber_reminder(**common)
    await reminders.send_staff_reminder(**common, lobby_url="https://example.test/nets/1?open_lobby=1")
    assert subjects == [
        "📻 Reminder: Club Net starting soon - Thu, Dec 3 at 07:00 PM",
        "📻 NCS Reminder: Club Net starts in 1 hour - Thu, Dec 3 at 07:00 PM",
    ]
    assert not any("—" in s for s in subjects)


@pytest.mark.asyncio
async def test_held_log_subjects_have_the_date(subjects):
    common = dict(to_email="a@example.com", recipient_name="Pat", net_name="Club Net",
                  net_date="Thu, Dec 3", closed_on="December 3, 2026", net_url="https://example.test/nets/1")
    await net_log_hold.send_log_hold_reminder(**common)
    await net_log_hold.send_log_hold_reminder(**common, ncs_needed=True)
    assert subjects == ["Net log waiting to be sent: Club Net - Thu, Dec 3", "Who ran Club Net - Thu, Dec 3?"]


def test_closing_log_subjects_have_the_date():
    common = dict(net_name="Club Net", net_date="Thu, Dec 3", net_description="", ncs_name="N1PAT",
                  check_ins=[], started_at="2026-12-03 19:00:00", closed_at="2026-12-03 19:45:00")
    assert build_net_log_email(**common).subject == "📻 Net Log: Club Net - Thu, Dec 3"
    assert build_ics309_log_email(**common, ncs_callsign="N1PAT").subject == \
        "📋 ICS-309 Communications Log: Club Net - Thu, Dec 3"


# ========== HEADERS AND STRUCTURE ==========

def test_message_id_is_unique_and_in_the_from_domain(monkeypatch):
    monkeypatch.setattr(settings, "smtp_from_email", "noreply@ectlogger.us")
    first = base._build_message("a@example.com", "Same subject", "<p>Hi</p>")
    second = base._build_message("a@example.com", "Same subject", "<p>Hi</p>")
    assert first["Message-ID"] != second["Message-ID"]
    for message in (first, second):
        assert message["Message-ID"].startswith("<") and message["Message-ID"].endswith("@ectlogger.us>")
        assert parsedate_to_datetime(message["Date"]).tzinfo is not None


def test_plain_email_is_text_then_html():
    message = base._build_message("a@example.com", "Hi", '<p>Sign in <a href="https://example.test/x">here</a></p>')
    assert message.get_content_type() == "multipart/alternative"
    text, html = message.get_payload()
    assert (text.get_content_type(), html.get_content_type()) == ("text/plain", "text/html")
    assert text.get_payload(decode=True).decode() == "Sign in here (https://example.test/x)\n"


@pytest.mark.asyncio
async def test_attachment_email_has_a_text_part(monkeypatch, email_blocks_db):
    """The whole send path, with SMTP replaced: the log's HTML sits in a
    multipart/alternative with a text copy, ahead of the attachments."""
    monkeypatch.setattr(settings, "email_enabled", True)
    monkeypatch.setattr(settings, "email_recipient_allowlist", "")
    monkeypatch.setattr(settings, "smtp_from_email", "noreply@ectlogger.us")
    delivered = []

    async def fake_smtp_send(message, **kwargs):
        delivered.append(message)

    monkeypatch.setattr(base.aiosmtplib, "send", fake_smtp_send)
    html = ("<html><head><style>td { color: red; }</style></head><body><h2>Net Log</h2>"
            "<table><tr><th>Time</th><th>Callsign</th></tr><tr><td>19:00</td><td>N1PAT</td></tr></table>"
            "</body></html>")
    # Not example.com: reserved domains are skipped before a message is built.
    await base.send_email_with_attachments("a@ectlogger.us", "📻 Net Log: Club Net - Thu, Dec 3", html,
                                           [("a,b\n", "log.csv", "text/csv"), ("chat", "chat.txt", "text/plain")],
                                           unsubscribe_token="tok")
    await base.send_email_with_attachment("a@ectlogger.us", "Log", html, "a,b\n", "log.csv")

    assert len(delivered) == 2
    for message in delivered:
        assert message.get_content_type() == "multipart/mixed"
        body, *files = message.get_payload()
        assert body.get_content_type() == "multipart/alternative"
        text, html_part = body.get_payload()
        assert text.get_content_type() == "text/plain" and html_part.get_content_type() == "text/html"
        assert all(f.get_filename() for f in files)
        assert message["Date"] and message["Message-ID"].endswith("@ectlogger.us>")
    text = delivered[0].get_payload()[0].get_payload()[0].get_payload(decode=True).decode()
    assert "Time | Callsign\n19:00 | N1PAT" in text
    assert "color: red" not in text
    assert "unsubscribe?token=tok" in text
    assert [f.get_filename() for f in delivered[0].get_payload()[1:]] == ["log.csv", "chat.txt"]
