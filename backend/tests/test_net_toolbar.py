"""Toolbar choices belong to the account. The admin read counts recent accounts."""
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.dependencies import BACKGROUND_REQUEST_HEADER
from app.models import User
from tests.conftest import auth_headers


def background_headers(user):
    return {**auth_headers(user), BACKGROUND_REQUEST_HEADER: "1"}


async def test_toolbar_choice_is_private_and_does_not_stamp_activity(client, db, owner, admin):
    headers = background_headers(owner)
    owner_id = owner.id
    assert (await client.get("/api/auth/me", headers=headers)).json()["net_toolbar"] is None

    for choice in ("earlier", "grouped", "earlier"):
        saved = await client.put("/api/users/me", json={"net_toolbar": choice}, headers=headers)
        assert saved.status_code == 200
        assert saved.json()["net_toolbar"] == choice
    for choice in (None, "other"):
        rejected = await client.put("/api/users/me", json={"net_toolbar": choice}, headers=headers)
        assert rejected.status_code == 422

    assert (await client.put("/api/users/me", json={"prefer_utc": True}, headers=headers)).json()["net_toolbar"] == "earlier"
    assert (await client.get("/api/users/me", headers=headers)).json()["net_toolbar"] == "earlier"
    users = await client.get("/api/users", headers=background_headers(admin))
    assert users.status_code == 200
    assert all("net_toolbar" not in item for item in users.json())
    response = await client.get(f"/api/users/{owner_id}", headers=background_headers(admin))
    assert response.status_code == 200
    assert "net_toolbar" not in response.json()
    assert (await db.execute(select(User.last_active).where(User.id == owner_id))).scalar_one() is None

    assert (await client.delete(f"/api/users/{owner_id}", headers=auth_headers(admin))).status_code == 204


async def test_only_admins_get_toolbar_counts_for_recent_active_accounts(client, db, owner, admin):
    now = datetime.now(timezone.utc)
    owner.last_active = now - timedelta(days=89)
    owner.net_toolbar = "earlier"
    db.add_all([
        User(email="returned@example.test", net_toolbar="grouped", last_active=now),
        User(email="default@example.test", last_active=now),
        User(email="past@example.test", net_toolbar="earlier", last_active=now - timedelta(days=91)),
        User(email="inactive@example.test", net_toolbar="grouped", last_active=now, is_active=False),
        User(email="new@example.test", net_toolbar="earlier"),
    ])
    await db.commit()
    url = "/api/users/net-toolbar-counts"
    assert (await client.get(url)).status_code in (401, 403)
    assert (await client.get(url, headers=background_headers(owner))).status_code == 403
    response = await client.get(url, headers=background_headers(admin))
    assert response.status_code == 200
    assert response.json() == {"earlier": 1, "grouped": 1, "never_switched": 1}
    assert (await db.execute(select(User.last_active).where(User.id == admin.id))).scalar_one() is None
