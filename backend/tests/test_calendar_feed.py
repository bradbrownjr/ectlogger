"""Personal calendar feed lifecycle, guest-visible events and wire format."""
import hashlib
import importlib
import logging
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest
from sqlalchemy import delete, select

from app.auth import decrypt_mfa_secret
from app.config import settings
from app.models import (
    AuditEvent, CalendarFeed, CoverageSite, Frequency, NCSRotationMember, NCSScheduleOverride,
    Net, NetRole, NetStatus, NetTemplate, NetTemplateSubscription, ScheduleSkipDate, TemplateStaff,
)
from app.security import limiter
from app.services.account_merge import merge_accounts
from app.services.ical_feed import escape_text, fold_line
from tests.conftest import auth_headers

MANAGE = "/api/calendar-feed"
ORIGIN = "https://club.example:8443"
NOW = datetime(2026, 9, 16, 12, tzinfo=timezone.utc)
OFF = dict(enabled=False, subscribed_schedules=0, url=None, webcal_url=None, created_at=None, last_fetched_at=None)


@pytest.fixture(autouse=True)
def feed_settings(monkeypatch):
    # Keep boundary assertions deterministic and exercise a configured host/port.
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz else NOW.replace(tzinfo=None)

    monkeypatch.setattr("app.routers.ical_feed.datetime", Clock)
    monkeypatch.setattr(settings, "frontend_url", ORIGIN + "/")
    limiter.reset()
    yield
    limiter.reset()


async def _create(client, user, db=None):
    # The clock is frozen at NOW, before the test's accounts were made, and the
    # feed refuses a link created before its account. Date the account first.
    if db is not None:
        user.created_at = NOW - timedelta(days=365)
        await db.commit()
    response = await client.post(MANAGE, headers=auth_headers(user))
    assert response.status_code == 200
    assert "no-store" in response.headers["cache-control"]
    result = response.json()
    assert result["enabled"] and result["created_at"] and result["last_fetched_at"] is None
    assert result["url"].startswith(ORIGIN + MANAGE + "/")
    assert result["webcal_url"] == result["url"].replace("https://", "webcal://", 1)
    return result


@pytest.mark.asyncio
async def test_create_read_regenerate_revoke_and_audit(client, db, owner, other):
    for method in ("GET", "POST", "DELETE"):
        assert (await client.request(method, MANAGE)).status_code == 401
    owner_headers = auth_headers(owner)
    assert (await client.get(MANAGE, headers=owner_headers)).json() == OFF
    first = await _create(client, owner, db)
    assert (await client.get(MANAGE, headers=owner_headers)).json() == first
    assert (await client.get(MANAGE, headers=auth_headers(other))).json() == OFF
    assert (await client.delete(MANAGE, headers=auth_headers(other))).status_code == 204
    token = urlsplit(first["url"]).path.split("/")[-1].removesuffix(".ics")
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", token)
    stored = (await db.scalars(select(CalendarFeed))).one()
    assert stored.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in stored.token_encrypted
    assert decrypt_mfa_secret(stored.token_encrypted) == token

    # No subscriptions yields an empty calendar, even with unrelated credentials.
    assert "BEGIN:VEVENT" not in (await client.get(first["url"])).text
    assert (await client.get(first["url"], headers={"Authorization": "Bearer invalid"})).status_code == 200
    fetched = (await client.get(MANAGE, headers=owner_headers)).json()
    assert datetime.fromisoformat(fetched["last_fetched_at"]) == NOW
    second = await _create(client, owner, db)
    assert second["url"] != first["url"]
    assert (await client.get(MANAGE, headers=owner_headers)).json() == second
    bad = await client.get(MANAGE + "/unknown.ics", headers={**owner_headers, "Cookie": "session=valid"})
    missing = await client.get(MANAGE + "/.ics", headers=owner_headers)
    old = await client.get(first["url"], headers=owner_headers)
    assert old.status_code == missing.status_code == bad.status_code == 404
    assert old.content == missing.content == bad.content
    assert (await client.get(second["url"])).status_code == 200
    for _ in range(2):
        revoked = await client.delete(MANAGE, headers=owner_headers)
        assert revoked.status_code == 204 and revoked.content == b""
    assert (await client.get(MANAGE, headers=owner_headers)).json() == OFF
    disabled = await client.get(second["url"])
    assert disabled.status_code == 404 and disabled.content == bad.content
    assert not (await db.scalars(select(CalendarFeed))).all()

    events = (await db.scalars(select(AuditEvent).order_by(AuditEvent.id))).all()
    assert [e.action for e in events] == [
        "calendar_feed.created", "calendar_feed.regenerated", "calendar_feed.revoked",
    ]
    assert all(e.actor_user_id == owner.id and e.details is None for e in events)
    logged = str([vars(e) for e in events])
    for result in (first, second):
        assert urlsplit(result["url"]).path.split("/")[-1].removesuffix(".ics") not in logged
    assert MANAGE not in logged


@pytest.mark.asyncio
async def test_failed_audit_rolls_back_rotation(client, db, owner, monkeypatch):
    first = await _create(client, owner, db)

    def fail(*args):
        raise RuntimeError("audit write failed")

    monkeypatch.setattr("app.routers.ical_feed.record_event", fail)
    with pytest.raises(RuntimeError, match="audit write failed"):
        await client.post(MANAGE, headers=auth_headers(owner))
    assert (await client.get(MANAGE, headers=auth_headers(owner))).json() == first
    assert (await client.get(first["url"])).status_code == 200


def _weekly(name, owner):
    return NetTemplate(name=name, owner_id=owner.id, schedule_type="weekly",
                       schedule_config='{"time":"14:00","day_of_week":0,"timezone":"UTC"}',
                       created_at=datetime(2026, 1, 1))


def _net(name, template, start, status=NetStatus.SCHEDULED):
    return Net(name=name, owner_id=template.owner_id, template_id=template.id,
               scheduled_start_time=start, status=status)


async def _events(client, url, **kwargs):
    response = await client.get(url, **kwargs)
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/calendar; charset=utf-8"
    assert response.content.endswith(b"END:VCALENDAR\r\n")
    assert b"\n" not in response.content.replace(b"\r\n", b"")
    assert all(len(line) <= 75 for line in response.content.split(b"\r\n"))
    text = response.text.replace("\r\n ", "")
    assert "RRULE:" not in text and "VTIMEZONE" not in text
    for line in ("VERSION:2.0", "PRODID:-//ECTLogger//Calendar//EN", "METHOD:PUBLISH",
                 "CALSCALE:GREGORIAN", "X-WR-CALNAME:ECTLogger",
                 "REFRESH-INTERVAL;VALUE=DURATION:PT6H", "X-PUBLISHED-TTL:PT6H"):
        assert line + "\r\n" in text
    events = re.findall(r"BEGIN:VEVENT\r\n(.*?)END:VEVENT\r\n", text, re.S)
    return [dict(line.split(":", 1) for line in event.splitlines()) for event in events]


@pytest.mark.asyncio
async def test_subscriptions_window_and_guest_fields(client, db, owner, other):
    mine = _weekly("Sunday Net", other)
    theirs = _weekly("Other schedule", owner)
    inactive = _weekly("Inactive schedule", owner)
    inactive.is_active = False
    mine.distribution_list = "schedule-list@example.org"
    db.add_all([mine, theirs, inactive])
    await db.flush()
    included = _net("Held net", mine, NOW - timedelta(days=7), NetStatus.CLOSED)
    included.description = "Weekly check-in"
    included.distribution_list = "net-list@example.org"
    included.frequencies = [
        Frequency(frequency="146.940", mode="FM", offset="-0.600", tx_tone="100.0", rx_tone="D023", bandwidth="N"),
        Frequency(network="Brandmeister", talkgroup="3123", mode="DMR"),
    ]
    other.name = "Private Operator Name"
    db.add_all([
        NetTemplateSubscription(template_id=mine.id, user_id=owner.id),
        NetTemplateSubscription(template_id=theirs.id, user_id=other.id),
        NetTemplateSubscription(template_id=inactive.id, user_id=owner.id),
        TemplateStaff(template_id=mine.id, user_id=other.id),
        NCSRotationMember(template_id=mine.id, user_id=other.id, position=1),
        included,
        _net("Too early", mine, NOW - timedelta(days=7, seconds=1)),
        _net("Too late", mine, NOW + timedelta(days=90)),
        _net("Inside end", mine, NOW + timedelta(days=90, seconds=-1)),
        _net("Their net", theirs, NOW),
        _net("Inactive net", inactive, NOW),
    ])
    await db.flush()
    db.add(CoverageSite(net_id=included.id, name="Private shelter", address="12 Private Rd", notes="Private notes"))
    await db.commit()

    feed = await _create(client, owner, db)
    # The inactive schedule is not counted, matching what the feed covers.
    assert feed["subscribed_schedules"] == 1
    # Even a valid JWT for someone else cannot change the token's feed.
    events = await _events(client, feed["url"], headers=auth_headers(other))
    assert {event["SUMMARY"] for event in events} == {"Held net", "Inside end", "Sunday Net (NCS: KC1OTH)"}
    assert len(events) == 15  # 13 Sundays and two real nets in the half-open window
    held = events[0]
    url = f"{ORIGIN}/nets/{included.id}"
    assert held["URL"] == url and held["DESCRIPTION"] == r"Weekly check-in\n" + url
    # The public frequency relationship has no ordering clause.
    assert set(held["LOCATION"].split(r"\, ")) == {"146.940 −0.600 PL 100.0 RX D023 N", "Brandmeister TG3123"}
    assert held["DTSTART"] == "20260909T120000Z" and held["DTEND"] == "20260909T130000Z"
    assert held["DTSTAMP"] == "20260916T120000Z"
    for private in [other.name, owner.email, other.email, mine.distribution_list, included.distribution_list,
                    "Private shelter", "12 Private Rd", "Private notes", "coverage_site"]:
        assert private not in str(events)

    await db.execute(delete(NetTemplateSubscription).where(NetTemplateSubscription.template_id == mine.id))
    await db.commit()
    assert await _events(client, feed["url"]) == []


@pytest.mark.asyncio
async def test_cancellations_skips_and_projection_becoming_real(client, db, owner, other):
    template = _weekly("Sunday Net", owner)
    db.add(template)
    await db.flush()
    db.add_all([
        NetTemplateSubscription(template_id=template.id, user_id=owner.id),
        NCSRotationMember(template_id=template.id, user_id=other.id, position=1),
        _net("Cancelled real net", template, datetime(2026, 9, 27, 14), NetStatus.CANCELLED),
        NCSScheduleOverride(template_id=template.id, scheduled_date=datetime(2026, 10, 4, 14),
                            original_user_id=other.id, replacement_user_id=None),
        ScheduleSkipDate(template_id=template.id, rule="date", on_date=date(2026, 10, 11), label="Skip Sunday"),
    ])
    await db.commit()
    url = (await _create(client, owner, db))["url"]
    events = await _events(client, url)
    for date_stamp in ("20260927T140000Z", "20261004T140000Z", "20261011T140000Z"):
        assert date_stamp not in [e["DTSTART"] for e in events]
    projected = events[0]
    assert projected["UID"] == f"schedule-{template.id}-20260920T140000Z@club.example:8443"
    assert projected["DESCRIPTION"] == projected["URL"] == f"{ORIGIN}/scheduler/{template.id}"
    assert projected["SUMMARY"] == "Sunday Net (NCS: KC1OTH)"
    net = _net("Renamed net", template, datetime(2026, 9, 20, 14))
    net.description = "Details at staff@example.org"
    db.add(net)
    await db.flush()
    db.add(NetRole(net_id=net.id, user_id=owner.id, role="NCS"))
    await db.commit()
    real = [e for e in await _events(client, url) if e["UID"] == projected["UID"]]
    assert len(real) == 1 and real[0]["SUMMARY"] == "Renamed net (NCS: KC1OWN)"
    assert real[0]["URL"] == f"{ORIGIN}/nets/{net.id}"
    assert real[0]["DESCRIPTION"] == r"Details at [redacted]\n" + real[0]["URL"]
    await db.delete(template)
    await db.commit()
    assert await _events(client, url) == []


@pytest.mark.asyncio
async def test_disabled_and_merged_accounts(client, db, owner, other):
    url = (await _create(client, other, db))["url"]
    other.is_active = False
    await db.commit()
    assert (await client.get(url)).status_code == 404
    other.is_active = True
    await merge_accounts(db, other, owner)
    await db.commit()
    assert (await client.get(url)).status_code == 404
    assert (await client.get(MANAGE, headers=auth_headers(owner))).json() == OFF


@pytest.mark.asyncio
async def test_link_left_by_a_deleted_account_does_not_reach_a_reused_id(client, db, owner):
    """A feed row older than its account (an id reused after a delete that
    skipped the ORM cascade) is refused, not served as the new account's."""
    url = (await _create(client, owner, db))["url"]
    assert (await client.get(url)).status_code == 200
    owner.created_at = NOW + timedelta(minutes=1)
    await db.commit()
    assert (await client.get(url)).status_code == 404


@pytest.mark.asyncio
async def test_rate_limit_counts_all_token_paths(client, caplog):
    for i in range(120):
        assert (await client.get(f"{MANAGE}/test-token-{i}.ics")).status_code == 404
    assert (await client.get(f"{MANAGE}/test-token-next.ics")).status_code == 429
    assert "test-token" not in "\n".join(r.getMessage() for r in caplog.records if r.name == "slowapi")


def test_server_access_and_trace_logs_omit_public_link(caplog):
    for name in ("uvicorn.access", "uvicorn.asgi"):
        logger = logging.getLogger(name)
        logger.warning('%s - "%s %s HTTP/%s" %d', "peer", "GET", MANAGE + "/test-token.ics", "1.1", 404)
        logger.warning("Unrelated access record")
    assert "test-token" not in caplog.text
    assert caplog.text.count("Unrelated access record") == 2


def test_text_escaping():
    assert escape_text("a\\b,c;d:\r\ne\rf\ng") == r"a\\b\,c\;d:\ne\nf\ng"


@pytest.mark.parametrize("line", ["a" * 75, "a" * 76, "a" * 74 + "é", "a" * 73 + "📻" * 40])
def test_fold_utf8_without_splitting_a_character(line):
    folded = fold_line(line)
    parts = folded.split("\r\n")
    assert folded.replace("\r\n ", "") == line
    assert all(len(part.encode("utf-8")) <= 75 for part in parts)
    assert all(part.startswith(" ") for part in parts[1:])
    assert (len(parts) > 1) == (len(line.encode("utf-8")) > 75)


def test_migration_111_is_idempotent(tmp_path):
    path = tmp_path / "calendar.db"
    with sqlite3.connect(path) as conn:
        conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
        conn.executemany("INSERT INTO users VALUES (?)", [(1,), (2,)])
    migrate = importlib.import_module("migrations.111_add_calendar_feeds").migrate
    migrate(str(path))
    insert = "INSERT INTO calendar_feeds(user_id, token_hash, token_encrypted) VALUES (?, ?, 'encrypted')"
    with sqlite3.connect(path) as conn:
        conn.execute(insert, (1, "hash"))
    migrate(str(path))
    with sqlite3.connect(path) as conn:
        assert conn.execute("SELECT user_id, token_hash, last_fetched_at FROM calendar_feeds").fetchall() == [
            (1, "hash", None),
        ]
        assert conn.execute("SELECT created_at FROM calendar_feeds").fetchone()[0]
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(insert, (2, "hash"))
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(insert, (1, "new-hash"))
        assert conn.execute("PRAGMA foreign_key_list(calendar_feeds)").fetchone()[2:5] == ("users", "user_id", "id")


@pytest.mark.asyncio
async def test_personal_calendar_bytes(client, db, owner, monkeypatch):
    from app.schemas import CalendarOccurrence
    from app.services import ical_feed

    async def schedules(*args):
        return [72]

    async def occurrences(*args, **kwargs):
        return [CalendarOccurrence(source="net", start=NOW, template_id=72, net_id=81,
                                   name="Net, weekly", description="First; second", ncs_callsign="W1ABC")]

    monkeypatch.setattr(ical_feed, "subscribed_schedule_ids", schedules)
    monkeypatch.setattr(ical_feed, "get_occurrences", occurrences)
    feed = await _create(client, owner, db)
    response = await client.get(feed["url"])
    expected = (
        "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//ECTLogger//Calendar//EN\r\n"
        "CALSCALE:GREGORIAN\r\nMETHOD:PUBLISH\r\nX-WR-CALNAME:ECTLogger\r\n"
        "REFRESH-INTERVAL;VALUE=DURATION:PT6H\r\nX-PUBLISHED-TTL:PT6H\r\n"
        "BEGIN:VEVENT\r\nUID:schedule-72-20260916T120000Z@club.example:8443\r\n"
        "DTSTAMP:20260916T120000Z\r\nDTSTART:20260916T120000Z\r\nDTEND:20260916T130000Z\r\n"
        "SUMMARY:Net\\, weekly (NCS: W1ABC)\r\n"
        "DESCRIPTION:First\\; second\\nhttps://club.example:8443/nets/81\r\n"
        "LOCATION:\r\nURL:https://club.example:8443/nets/81\r\nEND:VEVENT\r\nEND:VCALENDAR\r\n"
    )
    assert response.content == expected.encode()
