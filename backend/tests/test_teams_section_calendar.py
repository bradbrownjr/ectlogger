"""Section-calendar privacy, content, and public feed lifecycle."""
import hashlib
import re
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import pytest
from sqlalchemy import func, select

from app.auth import decrypt_mfa_secret
from app.models import (
    AuditEvent, Net, NetStatus, NetTemplate, TeamActivitySeries, TeamCalendarFeed,
    TeamLocation, TeamPlannedActivity, TeamPlannedAnswer, TeamSectionLink,
)
from app.security import limiter
from app.teams.deletion import purge_due_teams
from tests.conftest import auth_headers
from tests.test_teams_gate import _membership, build
from tests.test_teams_planned import fields_of, plan
from tests.test_teams_tag_boards import request

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def reset_feed_rate():
    limiter.reset()
    yield
    limiter.reset()


async def _world(db):
    w = await build(db)
    instant = datetime.now(timezone.utc)
    link = TeamSectionLink(team_id=w.B, section_team_id=w.S, status="active", requested_at=instant)
    member = await _membership(db, w.s, w.users["stranger"])
    await db.flush()
    db.add(link)
    await db.commit()
    return w, link, member


def _params(now):
    return {"start": (now - timedelta(days=3)).isoformat(), "end": (now + timedelta(days=28)).isoformat()}


async def _issue(client, path, admin):
    response = await client.post(path + "/feed", headers=auth_headers(admin))
    assert response.status_code == 200, response.text
    return urlsplit(response.json()["url"]).path


async def test_content_and_live_privacy(client, db):
    w, link, member = await _world(db)
    now = datetime.now(timezone.utc)
    start = (now + timedelta(days=2)).replace(hour=14, minute=0, second=0, microsecond=0)
    admin = w.users["s_admin"]
    headers = auth_headers(w.users["stranger"])
    params = _params(now)
    path = f"/api/teams/{w.S}/calendar"
    feed = await _issue(client, path, admin)
    template = NetTemplate(name="Public schedule", team_id=w.B, schedule_type="daily",
                           schedule_config='{"time":"14:00","timezone":"UTC"}')
    private_template = NetTemplate(name="Private schedule", team_id=w.B, schedule_type="daily",
                                   schedule_config='{"time":"14:00","timezone":"UTC"}', team_only=True)
    db.add_all([template, private_template])
    await db.flush()
    for name, team, kwargs in (
        ("Section net", w.S, {}),
        ("County one-off", w.B, {}),
        ("Ask ab@example.com", w.B, {}),
        ("Unlinked net", w.A, {}),
        ("Hidden net", w.B, {"team_only": True, "template_id": template.id}),
        ("Private schedule real net", w.B, {"template_id": private_template.id}),
        ("Demo net", w.B, {"is_demo": True}),
    ):
        db.add(Net(name=name, team_id=team, owner_id=admin.id, scheduled_start_time=start.replace(tzinfo=None),
                   status=NetStatus.SCHEDULED, **kwargs))
    place = TeamLocation(team_id=w.B, name="Secret EOC", location_type="other", address="Secret street", created_at=now)
    db.add(place)
    await db.flush()
    for name, show, cancelled, begins in (
        ("Visible drill", True, False, start),
        ("Cancelled meeting", True, True, start),
        ("Opted out", False, False, start),
        ("Before feed", True, False, now - timedelta(days=8)),
        ("After feed", True, False, now + timedelta(days=91)),
    ):
        row = TeamPlannedActivity(
            team_id=w.B, kind="meeting" if cancelled else "drill", name=name, regular_on=begins.date(),
            starts_at=begins, ends_at=begins + timedelta(hours=1), on_section_calendar=show,
            created_at=now, created_by_id=w.uid["b_admin"], cancelled_at=now if cancelled else None,
            cancelled_by_id=w.uid["b_admin"] if cancelled else None, details="Secret briefing",
            purposes=["training"], location_id=place.id, place_text="Secret place", ask_answers=True,
        )
        db.add(row)
        await db.flush()
        if name == "Visible drill":
            visible = row
    planner = await db.scalar(select(type(member)).where(type(member).team_id == w.B,
                                                         type(member).user_id == w.uid["b_admin"]))
    db.add(TeamPlannedAnswer(planned_id=visible.id, membership_id=planner.id,
                             answer="going", starts_at=start, answered_at=now))
    await db.commit()

    async def outputs():
        page = await client.get(path, params=params, headers=headers)
        download = await client.get(path + "/download.ics", params=params, headers=headers)
        public = await client.get(feed)
        for response in (page, download, public):
            assert response.status_code == 200, response.text
            assert response.headers["cache-control"] == "private, no-store"
        return page.json(), download.text, public.text

    page, download, public = await outputs()
    assert page["feed"]["url"].endswith(feed) and page["actions"] == {"manage_feed": False}
    entries = page["entries"]
    activity = next(entry for entry in entries if entry["name"] == "Visible drill")
    assert activity == dict(team=w.b.name, kind="drill", name="Visible drill", start=start.isoformat(),
                            end=(start + timedelta(hours=1)).isoformat(), cancelled=False)
    assert next(entry for entry in entries if entry["name"] == "Cancelled meeting")["cancelled"]
    assert not any(entry["name"] == template.name and datetime.fromisoformat(entry["start"]) == start for entry in entries)
    both_member = await _membership(db, w.b, w.users["stranger"])
    await db.commit()
    own = (await client.get(path, params=params, headers=headers)).json()
    assert next(item for item in own["entries"] if item["name"] == "Visible drill")["path"] == (
        f"/teams/{w.B}/activities/planned/{visible.id}")
    await db.delete(both_member)
    await db.commit()

    def drill_fields(calendar):
        events = calendar.replace("\r\n ", "").split("BEGIN:VEVENT\r\n")
        event = next(event for event in events if "SUMMARY:Visible drill\r\n" in event)
        return dict(line.split(":", 1) for line in event.split("END:VEVENT")[0].splitlines())

    download_drill, public_drill = map(drill_fields, (download, public))
    for fields in (download_drill, public_drill):
        assert set(fields) == {"UID", "DTSTAMP", "DTSTART", "DTEND", "SUMMARY", "DESCRIPTION", "CATEGORIES"}
        assert fields["DESCRIPTION"] == w.b.name and fields["CATEGORIES"] == "drill"
        assert re.fullmatch(r"[a-f0-9]{64}@[^\r\n]+", fields["UID"])
    assert download_drill["UID"] == public_drill["UID"]
    blocked = ("Secret EOC", "Secret street", "Secret briefing", "Secret place", "training", "going",
               "planned_by", "created_by_id", "cancel_reason", "cancelled_by_id", "location_id",
               f"/activities/planned/{visible.id}", "Unlinked net", "Opted out", "Hidden net", "Private schedule", "Demo net",
               "Before feed", "After feed", "ab@example.com")
    for value in (str(page), download, public):
        for text in blocked:
            assert text not in value
        for text in ("Visible drill", "Section net", "County one-off", "Public schedule"):
            assert text in value
    assert page["section"] == w.s.name
    for calendar in (download, public):
        assert f"X-WR-CALNAME:{w.s.name}\r\n" in calendar
        assert "Cancelled meeting" not in calendar
        assert f"schedule-{template.id}-{start:%Y%m%dT%H%M%SZ}" not in calendar

    async def check_county(net, activity):
        for value in map(str, await outputs()):
            assert ("County one-off" in value) is net
            assert ("Visible drill" in value) is activity

    visible.on_section_calendar = False
    await db.commit()
    await check_county(True, False)
    visible.on_section_calendar = True
    link.status = "ended"
    await db.commit()
    await check_county(False, False)
    link.status = "active"
    w.b.archived_at = now
    await db.commit()
    await check_county(False, False)
    w.b.archived_at = None
    await db.commit()
    await check_county(True, True)


async def test_unlisted_team_is_named_only_to_its_members_and_section_leaders(client, db):
    w, _, _ = await _world(db)
    now = datetime.now(timezone.utc)
    admin, reader = w.users["s_admin"], w.users["stranger"]
    path, params = f"/api/teams/{w.S}/calendar", _params(now)
    feed = await _issue(client, path, admin)
    db.add(Net(name="County net", team_id=w.B, owner_id=admin.id, status=NetStatus.SCHEDULED,
               scheduled_start_time=(now + timedelta(days=2)).replace(tzinfo=None)))
    w.b.discoverable = False
    await db.commit()

    async def named(user):
        page = await client.get(path, params=params, headers=auth_headers(user))
        download = await client.get(path + "/download.ics", params=params, headers=auth_headers(user))
        entry = next(entry for entry in page.json()["entries"] if entry["name"] == "County net")
        assert "SUMMARY:County net" in download.text
        assert (w.b.name in download.text) is (entry["team"] is not None)
        return entry["team"]

    assert await named(admin) == w.b.name
    assert await named(reader) is None
    public = (await client.get(feed)).text
    assert "SUMMARY:County net" in public and w.b.name not in public
    await _membership(db, w.b, reader)
    await db.commit()
    assert await named(reader) == w.b.name
    w.b.discoverable = True
    await db.commit()
    assert f"DESCRIPTION:{w.b.name}\r\n" in (await client.get(feed)).text


async def test_permissions_feed_lifecycle_and_team_deletion(client, db):
    w, _, _ = await _world(db)
    admin = w.users["s_admin"]
    member = auth_headers(w.users["stranger"])
    path = f"/api/teams/{w.S}/calendar"
    now = datetime.now(timezone.utc)
    for headers, team, status in (({}, w.S, 403), (auth_headers(w.users["b_admin"]), w.S, 403),
                                  (auth_headers(w.users["b_admin"]), w.B, 403), (member, w.S, 200)):
        found = await client.get(f"/api/teams/{team}/calendar", params=_params(now), headers=headers)
        assert found.status_code == status
    assert (await client.get(path + "/download.ics", params=_params(now), headers=member)).status_code == 200
    for team, headers, allowed in ((w.S, member, True), (w.B, auth_headers(w.users["b_admin"]), False),
                                    (w.S, auth_headers(w.users["b_admin"]), False)):
        detail = await client.get(f"/api/teams/{team}", headers=headers)
        assert detail.json()["actions"]["see_section_calendar"] is allowed
    for method in ("POST", "DELETE"):
        assert (await client.request(method, path + "/feed", headers=member)).status_code == 403
    first = await _issue(client, path, admin)
    token = first.rsplit("/", 1)[-1].removesuffix(".ics")
    row = await db.get(TeamCalendarFeed, w.S)
    assert row.token_hash == hashlib.sha256(token.encode()).hexdigest()
    assert token not in row.token_encrypted and decrypt_mfa_secret(row.token_encrypted) == token
    assert (await client.get(first)).status_code == 200
    await db.refresh(row)
    assert row.last_fetched_at is not None
    second = await _issue(client, path, admin)
    assert second != first
    assert (await client.get(first)).status_code == 404
    assert (await client.get("/api/section-calendar-feed/unknown.ics")).status_code == 404
    assert (await client.get(second)).status_code == 200
    assert (await client.delete(path + "/feed", headers=auth_headers(admin))).status_code == 204
    assert (await client.get(second)).status_code == 404
    events = list(await db.scalars(select(AuditEvent.action).where(AuditEvent.action.like("section_calendar_feed.%"))
                                   .order_by(AuditEvent.id)))
    assert events == ["section_calendar_feed.created", "section_calendar_feed.regenerated", "section_calendar_feed.revoked"]

    third = await _issue(client, path, admin)
    row = await db.get(TeamCalendarFeed, w.S, populate_existing=True)
    row.created_at = w.s.created_at - timedelta(seconds=1)
    await db.commit()
    assert (await client.get(third)).status_code == 404
    fourth = await _issue(client, path, admin)
    w.s.archived_at = now
    w.s.delete_after = now
    await db.commit()
    assert (await client.get(fourth)).status_code == 404
    assert w.S in await purge_due_teams(db, now + timedelta(days=1))
    assert await db.scalar(select(func.count()).select_from(TeamCalendarFeed)) == 0


async def test_plan_scope_history_and_calendar_reads_do_not_roll(client, db):
    w, _, _ = await _world(db)
    county_owner = w.users["b_admin"]
    default = await plan(client, w.b, county_owner)
    assert not default["on_section_calendar"] and default["actions"]["share_on_section_calendar"]
    outside = await plan(client, w.a, w.users["a_admin"])
    assert not outside["actions"]["share_on_section_calendar"]
    await plan(client, w.a, w.users["a_admin"], 403, on_section_calendar=True)
    item = await plan(client, w.b, county_owner, on_section_calendar=True, repeat="weekly")
    path = f"/{w.B}/planned-activities/{item['id']}"
    changed = await request(client, "PUT", path, county_owner, fields_of(item, on_section_calendar=False))
    assert changed["on_section_calendar"] is False
    assert (await db.scalars(select(TeamActivitySeries.on_section_calendar))).one() is True
    changed = await request(client, "PUT", path, county_owner, fields_of(changed, scope="all", name="Renamed"))
    assert changed["on_section_calendar"] is False
    await request(client, "POST", path + "/cancel", county_owner, {"version": changed["version"]})
    listed = await request(client, "GET", f"/{w.B}/planned-activities", county_owner)
    later = next(row for row in listed["planned"] if row["id"] != item["id"] and row["id"] != default["id"])
    assert later["on_section_calendar"]
    later_path = f"/{w.B}/planned-activities/{later['id']}"
    edited = await request(client, "PUT", later_path, county_owner,
                           fields_of(later, scope="all", on_section_calendar=False))
    assert not edited["on_section_calendar"]
    assert (await db.scalars(select(TeamActivitySeries.on_section_calendar)
                             .where(TeamActivitySeries.ended_at.is_(None)))).one() is False
    history = await request(client, "GET", f"/{w.B}/history", county_owner)
    assert "on_section_calendar" in str(history)

    # A series with a due next date is left untouched on calendar reads.
    row = await db.get(TeamPlannedActivity, later["id"], populate_existing=True)
    now = datetime.now(timezone.utc)
    row.ends_at = now - timedelta(days=1)
    row.starts_at = now - timedelta(days=1, hours=1)
    await db.commit()
    before = await db.scalar(select(func.count()).select_from(TeamPlannedActivity))
    root = f"/api/teams/{w.S}/calendar"
    admin = w.users["s_admin"]
    url = await _issue(client, root, admin)
    assert (await client.get(root, params=_params(now), headers=auth_headers(admin))).status_code == 200
    assert (await client.get(root + "/download.ics", params=_params(now), headers=auth_headers(admin))).status_code == 200
    assert (await client.get(url)).status_code == 200
    assert await db.scalar(select(func.count()).select_from(TeamPlannedActivity)) == before


async def test_feed_rate_limit_applies_to_invalid_tokens(client):
    for index in range(120):
        response = await client.get(f"/api/section-calendar-feed/invalid-{index}.ics")
        assert response.status_code == 404
    assert (await client.get("/api/section-calendar-feed/one-more.ics")).status_code == 429
