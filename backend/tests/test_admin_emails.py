"""The one lookup behind every "email the admins" notification."""
from app.models import User, UserRole
from app.services.admins import active_admin_emails


async def test_returns_active_admins_only(db):
    db.add_all([
        User(email="a@test.com", callsign="KC1AAA", role=UserRole.ADMIN, is_active=True),
        User(email="b@test.com", callsign="KC1BBB", role=UserRole.ADMIN, is_active=True),
        User(email="gone@test.com", callsign="KC1OLD", role=UserRole.ADMIN, is_active=False),
        User(email="member@test.com", callsign="KC1MEM", role=UserRole.USER, is_active=True),
    ])
    await db.commit()
    assert sorted(await active_admin_emails(db)) == ["a@test.com", "b@test.com"]


async def test_skips_empty_addresses_and_handles_no_admins(db):
    db.add(User(email="", callsign="KC1BLK", role=UserRole.ADMIN, is_active=True))
    await db.commit()
    assert await active_admin_emails(db) == []
