"""
Shared test fixtures for the ECTLogger backend.

Sets required env vars before any app imports so pydantic-settings picks them up
without needing a real .env file.  The test engine uses an in-memory SQLite
database; get_db is overridden so endpoint tests never touch the real database.
"""
import os

# Must happen before any app imports — pydantic-settings reads these at class creation.
os.environ.setdefault("SECRET_KEY", "test-secret-key-do-not-use-in-production")
os.environ.setdefault("SMTP_USER", "test@example.com")
os.environ.setdefault("SMTP_PASSWORD", "test-password")
os.environ.setdefault("SMTP_FROM_EMAIL", "test@example.com")
# Without this, any code path that actually sends email (net close, password
# change, magic link) attempts a real SMTP connection with the fake
# credentials above and raises -- tests should never depend on network access.
os.environ.setdefault("EMAIL_ENABLED", "false")
# Point the module-level engine at in-memory SQLite so startup init_db() creates
# tables there and never touches the real dev database.  The test engine below
# (also in-memory, StaticPool) is what endpoints use via get_db override.
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

import aiosqlite
import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
from sqlalchemy import create_engine
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.database import get_db, Base
from app.models import User, UserRole
from app.auth import create_access_token

# In-memory SQLite shared across all connections via StaticPool so that rows
# written by fixture sessions are visible to sessions created by HTTP handlers.
_TEST_DB_URL = "sqlite+aiosqlite:///:memory:"


@pytest.fixture(scope="session")
def _schema_file(tmp_path_factory):
    """The models' schema, created once per run. Creating it takes about 0.75 s, which
    was most of the suite's time when every test did it; copying it takes about 0.02 s."""
    path = tmp_path_factory.mktemp("schema") / "schema.db"
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    eng.dispose()
    return path


@pytest_asyncio.fixture()
async def engine(_schema_file):
    """A new, empty in-memory database for each test, with the full schema."""
    eng = create_async_engine(
        _TEST_DB_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with eng.connect() as conn:
        target = (await conn.get_raw_connection()).driver_connection
        async with aiosqlite.connect(_schema_file) as source:
            await source.backup(target)
    yield eng
    await eng.dispose()


@pytest.fixture(autouse=True)
def close_log_wait(monkeypatch):
    """A closing log goes out at once, as most tests want to see it. The wait
    before it (app/services/net_log_due.py) has tests/test_net_log_due.py,
    which sets it back."""
    from datetime import timedelta
    from app.services import net_log_due
    production = net_log_due.CLOSE_LOG_WAIT
    monkeypatch.setattr(net_log_due, "CLOSE_LOG_WAIT", timedelta(0))
    return production


@pytest_asyncio.fixture()
async def db(engine):
    """A session for test setup (creating users, nets, etc.)."""
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


@pytest_asyncio.fixture()
async def prod_db(engine):
    """A session with production's settings (app/database.py: autoflush off).
    The db fixture above autoflushes, which can hide a missing flush: a
    pending ORM change that a later bulk UPDATE or DELETE must see."""
    from app.database import AsyncSessionLocal
    settings = {k: v for k, v in AsyncSessionLocal.kw.items() if k != "bind"}
    assert settings.get("autoflush") is False
    factory = sessionmaker(engine, class_=AsyncSessionLocal.class_, **settings)
    async with factory() as session:
        yield session


@pytest.fixture(autouse=True)
def _reset_rate_limiters():
    """Per-route slowapi limiters (routers/auth.py, routers/feedback.py, routers/templates_core.py) keep
    in-memory counters for the life of the process, not per-test -- without
    this, a test file that calls a rate-limited endpoint more than its
    per-minute budget starts getting real 429s from earlier tests' traffic."""
    from app.routers.auth import _limiter as auth_limiter
    from app.routers.feedback import _limiter as feedback_limiter
    from app.routers.templates_core import _limiter as templates_limiter
    from app.routers.email_blocks import _limiter as email_blocks_limiter
    from app.routers.sign_in_providers import _limiter as sign_in_limiter
    from app.routers.teams_claims import _limiter as team_invites_limiter
    from app.routers.tablet import _limiter as tablet_limiter
    from app.routers.teams_texting import _limiter as texting_limiter
    auth_limiter.reset()
    tablet_limiter.reset()
    texting_limiter.reset()
    team_invites_limiter.reset()
    sign_in_limiter.reset()
    feedback_limiter.reset()
    templates_limiter.reset()
    email_blocks_limiter.reset()
    yield


@pytest.fixture(autouse=True)
def _admin_mode_open_for_admins(request, monkeypatch):
    """Treat every admin as already in admin mode (app/admin_mode.py), so
    the many tests about what an admin may do don't each have to open it
    first. tests/test_admin_mode.py tests the real rule and opts out with
    @pytest.mark.real_admin_mode.

    Only users loaded by get_current_user are affected, as in production:
    a User loaded any other way still reads as not in admin mode."""
    if request.node.get_closest_marker("real_admin_mode"):
        yield
        return
    import app.dependencies as deps
    real = deps.load_admin_mode

    async def _open_for_admins(db, user, sid, *, keep_open):
        await real(db, user, sid, keep_open=keep_open)
        if user.role == UserRole.ADMIN:  # admin-mode-ok: test fixture
            user._admin_mode_open = True

    monkeypatch.setattr(deps, "load_admin_mode", _open_for_admins)
    yield


@pytest.fixture(autouse=True)
def _team_library_dir(tmp_path, monkeypatch):
    """Team library uploads, training certificates and ownership documents go to a temporary
    folder in every test, never backend/data (app/teams/library.py)."""
    import app.teams.library as library
    monkeypatch.setattr(library, "LIBRARY_DIR", tmp_path / "team_library")
    monkeypatch.setattr(library, "CERTIFICATE_DIR", tmp_path / "team_certificates")
    monkeypatch.setattr(library, "MAINTENANCE_DOCUMENT_DIR", tmp_path / "maintenance")
    monkeypatch.setattr(library, "OWNERSHIP_DOCUMENT_DIR", tmp_path / "team_ownership_documents")
    monkeypatch.setattr(library, "AFTER_ACTION_DIR", tmp_path / "team_after_actions")
    monkeypatch.setattr(library, "ACTIVITY_FILE_DIR", tmp_path / "team_activity_files")


@pytest_asyncio.fixture()
async def client(engine):
    """An AsyncClient whose requests hit the real ASGI app with an overridden DB."""
    factory = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override_get_db():
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db] = _override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac
    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# User helpers
# ---------------------------------------------------------------------------

@pytest_asyncio.fixture()
async def owner(db):
    user = User(email="owner@test.com", callsign="KC1OWN", role=UserRole.USER, is_active=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture()
async def other(db):
    user = User(email="other@test.com", callsign="KC1OTH", role=UserRole.USER, is_active=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture()
async def admin(db):
    # mfa_enabled=True: get_admin_user requires MFA enrollment on top of the
    # ADMIN role (see app.dependencies.get_admin_user), so an admin fixture
    # used against admin-only endpoints has to already be "enrolled" or every
    # such test would 403 on the MFA gate instead of testing what it means to.
    # test_password_mfa.py covers the un-enrolled-admin case directly.
    user = User(email="admin@test.com", callsign="KC1ADM", role=UserRole.ADMIN, is_active=True, mfa_enabled=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest_asyncio.fixture()
async def owner_may_create(db, owner):
    """The owner fixture's account is brand new, which the creation limits
    refuse (services/creation_limits.py). A test that creates a team through
    the API gives it early access with this; the rule itself stays on."""
    owner.schedule_age_bypass = True
    await db.commit()


@pytest_asyncio.fixture()
async def email_blocks_db(engine, monkeypatch):
    """Point app/email/blocks.py at the test database, for a test that sends
    with mail switched on (every send checks for a block there first)."""
    import app.email.blocks as blocks
    monkeypatch.setattr(blocks, "AsyncSessionLocal",
                        sessionmaker(engine, class_=AsyncSession, expire_on_commit=False))


def in_admin_mode(user: User) -> User:
    """Put an admin loaded outside a request into admin mode, for a test
    that calls a permission function directly (app/admin_mode.py)."""
    user._admin_mode_open = True
    return user


def auth_headers(user: User) -> dict:
    """Return Authorization headers for the given user."""
    token = create_access_token(data={"sub": str(user.id)})
    return {"Authorization": f"Bearer {token}"}
