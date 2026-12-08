"""EMAIL_RECIPIENT_ALLOWLIST: a test instance with real mail on can only
reach the addresses it names."""
import pytest

from app.config import settings
from app.email import base


@pytest.fixture
def mail_on(monkeypatch):
    monkeypatch.setattr(settings, "email_enabled", True)
    return monkeypatch


def test_empty_allowlist_allows_everyone(mail_on):
    mail_on.setattr(settings, "email_recipient_allowlist", "")
    # Not an example.com address: those are reserved and always skipped (below).
    assert base._send_suppressed("anyone@ectlogger.us", "s") is False


def test_matching_pattern_is_delivered(mail_on):
    mail_on.setattr(settings, "email_recipient_allowlist", "tester+*@gmail.com, tester@gmail.com")
    assert base._send_suppressed("tester+m1@gmail.com", "s") is False
    assert base._send_suppressed("Tester@Gmail.com", "s") is False


def test_non_matching_recipient_is_suppressed(mail_on):
    mail_on.setattr(settings, "email_recipient_allowlist", "tester+*@gmail.com")
    assert base._send_suppressed("operator@example.com", "s") is True
    assert base._send_suppressed("tester@gmail.com", "s") is True


def test_email_disabled_still_wins(monkeypatch):
    monkeypatch.setattr(settings, "email_enabled", False)
    monkeypatch.setattr(settings, "email_recipient_allowlist", "")
    assert base._send_suppressed("anyone@example.com", "s") is True


async def test_send_email_never_connects_for_blocked_recipient(mail_on):
    mail_on.setattr(settings, "email_recipient_allowlist", "tester+*@gmail.com")

    async def explode(*a, **k):
        raise AssertionError("SMTP must not be reached")

    mail_on.setattr(base.aiosmtplib, "send", explode)
    await base.send_email("operator@example.com", "Subject", "<p>hi</p>")


@pytest.mark.parametrize("address", [
    "op@example.com", "OP@Example.ORG", "op@mail.example.net", "op@lab.test", "op@x.example",
    "op@nowhere.invalid", "op@localhost",
])
def test_reserved_example_domains_are_always_skipped(mail_on, address):
    # RFC 2606 sections 2 and 3, RFC 6761 section 6: no real mailbox exists there.
    mail_on.setattr(settings, "email_recipient_allowlist", "")
    assert base._send_suppressed(address, "s") is True


@pytest.mark.parametrize("address", ["op@examples.com", "op@myexample.com", "op@example.co", "op@testing.org"])
def test_names_that_only_look_reserved_are_delivered(mail_on, address):
    mail_on.setattr(settings, "email_recipient_allowlist", "")
    assert base._send_suppressed(address, "s") is False
