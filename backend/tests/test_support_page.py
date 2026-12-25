"""The Support page (app/routers/support.py): closed until a Ko-fi name is
saved, readable by anyone once it is, changed only by an administrator."""
import json
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import AuditEvent
from app.services.support import takes_donations
from tests.conftest import auth_headers

ADMIN, PUBLIC = "/api/admin/support", "/api/support"
FORM = {"kofi_name": "example_ect", "message": "Thank you.\nIt all helps.", "currency": "CAD", "costs": [
    {"name": "Server", "note": "Hosting", "amount_cents": 1200, "per": "month"},
    {"name": "Domain name", "note": None, "amount_cents": 1999, "per": "year"}]}


async def save(client, admin, status=200, **changes):
    answer = await client.put(ADMIN, headers=auth_headers(admin), json={**FORM, **changes})
    assert answer.status_code == status, answer.text
    return answer.json()


async def enter(client, admin, month, cents, status=200):
    answer = await client.put(f"{ADMIN}/donations/{month}", headers=auth_headers(admin), json={"amount_cents": cents})
    assert answer.status_code == status, answer.text
    return answer.json()


async def logged(db):
    rows = await db.scalars(select(AuditEvent.details).where(AuditEvent.action == "admin.support_changed")
                            .order_by(AuditEvent.id))
    return [json.loads(row)["changes"] if isinstance(row, str) else row["changes"] for row in rows]


# ========== WHAT ANYONE SEES ==========

async def test_nothing_is_said_until_a_kofi_name_is_saved(client, db, admin):
    assert (await client.get(PUBLIC)).json() == {"open": False}
    await enter(client, admin, "2026-01", 500)
    await save(client, admin, kofi_name="")
    assert (await client.get(PUBLIC)).json() == {"open": False}
    assert not await takes_donations(db)


async def test_a_guest_sees_the_page_and_nothing_else(client, db, admin):
    await save(client, admin)
    await enter(client, admin, "2026-01", 500)
    assert (await client.get(PUBLIC)).json() == {
        "open": True, "kofi_name": "example_ect", "message": FORM["message"], "currency": "CAD",
        "costs": [FORM["costs"][0], {"name": "Domain name", "amount_cents": 1999, "per": "year"}],
        "donations": [{"month": "2026-01", "amount_cents": 500}]}
    assert await takes_donations(db)


async def test_the_page_lists_the_last_twelve_months_entered_newest_first(client, admin):
    await save(client, admin)
    months = [f"2024-{m:02d}" for m in range(1, 12)] + ["2025-03", "2025-01"]
    for month in months:
        await enter(client, admin, month, 100)
    shown = [d["month"] for d in (await client.get(PUBLIC)).json()["donations"]]
    assert shown == sorted(months, reverse=True)[:12]
    assert len((await client.get(ADMIN, headers=auth_headers(admin))).json()["donations"]) == 13


# ========== WHO MAY CHANGE IT ==========

ROUTES = [("GET", "", None), ("PUT", "", FORM), ("PUT", "/donations/2026-01", {"amount_cents": 1}),
          ("DELETE", "/donations/2026-01", None)]


@pytest.mark.parametrize("method,path,body", ROUTES)
async def test_only_an_administrator(client, db, owner, admin, method, path, body):
    kwargs = {"json": body} if body else {}
    assert (await client.request(method, ADMIN + path, **kwargs)).status_code in (401, 403)
    assert (await client.request(method, ADMIN + path, headers=auth_headers(owner), **kwargs)).status_code == 403
    assert (await client.request(method, ADMIN + path, headers=auth_headers(admin), **kwargs)).status_code == 200


@pytest.mark.real_admin_mode
@pytest.mark.parametrize("method,path,body", ROUTES)
async def test_an_administrator_outside_admin_mode_is_refused(client, admin, method, path, body):
    kwargs = {"json": body} if body else {}
    assert (await client.request(method, ADMIN + path, headers=auth_headers(admin), **kwargs)).status_code == 403


# ========== WHAT IT ACCEPTS ==========

@pytest.mark.parametrize("typed", ["example_ect", " example_ect ", "ko-fi.com/example_ect", "https://ko-fi.com/example_ect",
                                   "https://www.ko-fi.com/example_ect/", "HTTPS://KO-FI.COM/example_ect"])
async def test_a_name_or_its_address_keeps_the_name(client, admin, typed):
    assert (await save(client, admin, kofi_name=typed))["kofi_name"] == "example_ect"


@pytest.mark.parametrize("typed", ["javascript:alert(1)", "https://example.com/example_ect", "https://ko-fi.com.example.com/a",
                                   "https://ko-fi.com/a/shop", "ko-fi.com/", "two words", "a/b", "../a", "a?b=c", "a" * 51,
                                   "ex\u00e4mple", "//evil", "a\nb"])
async def test_anything_else_is_refused(client, admin, typed):
    await save(client, admin, status=422, kofi_name=typed)
    assert (await client.get(PUBLIC)).json() == {"open": False}


@pytest.mark.parametrize("change", [
    {"currency": "XYZ"}, {"message": "x" * 1001}, {"costs": [{**FORM["costs"][0], "amount_cents": -1}]},
    {"costs": [{**FORM["costs"][0], "amount_cents": 10_000_000_001}]}, {"costs": [{**FORM["costs"][0], "per": "week"}]},
    {"costs": [{**FORM["costs"][0], "name": "  "}]}, {"costs": [{**FORM["costs"][0], "amount_cents": 1.5}]},
    {"costs": [FORM["costs"][0]] * 51}, {"donor": "Pat"}])
async def test_the_form_is_checked(client, admin, change):
    await save(client, admin, status=422, **change)


async def test_costs_are_replaced_in_the_order_given(client, db, admin):
    assert (await save(client, admin))["costs"] == FORM["costs"]
    swapped = [FORM["costs"][1], {**FORM["costs"][0], "note": ""}]
    saved = await save(client, admin, costs=swapped)
    assert saved["costs"] == [FORM["costs"][1], {**FORM["costs"][0], "note": None}]
    assert (await save(client, admin, costs=[]))["costs"] == []


async def test_a_month_is_replaced_or_removed(client, admin):
    assert (await enter(client, admin, "2026-01", 500))["donations"] == [{"month": "2026-01", "amount_cents": 500}]
    assert (await enter(client, admin, "2026-01", 0))["donations"] == [{"month": "2026-01", "amount_cents": 0}]
    gone = await client.delete(f"{ADMIN}/donations/2026-01", headers=auth_headers(admin))
    assert gone.status_code == 200 and gone.json()["donations"] == []
    again = await client.delete(f"{ADMIN}/donations/2026-01", headers=auth_headers(admin))
    assert again.status_code == 200


async def test_a_month_must_be_a_month_that_has_started(client, admin):
    for month in ("2026-13", "2026-1", "202612", "january", "2026-00", "2026-01-05", "0026-01"):
        await enter(client, admin, month, 100, status=422)
    now = datetime.now(timezone.utc)
    await enter(client, admin, now.strftime("%Y-%m"), 100)
    await enter(client, admin, (now + timedelta(days=40)).strftime("%Y-%m"), 100, status=422)
    for cents in (-1, 10_000_000_001, 1.5, None):
        await enter(client, admin, "2026-01", cents, status=422)


# ========== THE ACTIVITY LOG ==========

async def test_each_change_is_logged_once(client, db, admin):
    await save(client, admin)
    await save(client, admin)
    await save(client, admin, costs=FORM["costs"][:1])
    await enter(client, admin, "2026-01", 500)
    await enter(client, admin, "2026-01", 500)
    await enter(client, admin, "2026-01", 1250)
    first, costs, entered, changed = await logged(db)
    assert first["kofi_name"] == [None, "example_ect"] and first["currency"] == ["USD", "CAD"]
    assert costs == {"costs": [["Server 12.00 a month (Hosting)", "Domain name 19.99 a year"],
                               ["Server 12.00 a month (Hosting)"]]}
    assert entered == {"donations 2026-01": [None, "5.00"]} and changed == {"donations 2026-01": ["5.00", "12.50"]}
