"""
Integration test fixtures using FastAPI TestClient.

Provides mock database sessions, mock users (regular, admin, super_admin),
and pre-configured TestClient instances with dependency overrides.
"""

from collections.abc import Generator
from unittest.mock import MagicMock, PropertyMock

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user, get_db, require_admin, require_super_admin
from src.api.main import app
from src.database.models import Jurisdiction, RiskTolerance, User

# ---------------------------------------------------------------------------
# Database fixture
# ---------------------------------------------------------------------------


@pytest.fixture
def mock_db():
    """Yield a MagicMock that stands in for a SQLAlchemy Session."""
    session = MagicMock()
    # Make .options() transparent so joinedload doesn't break mock chains
    session.query.return_value.options.return_value = session.query.return_value
    yield session


# ---------------------------------------------------------------------------
# User fixtures
# ---------------------------------------------------------------------------


def _make_mock_user(
    *,
    id: int = 1,
    username: str = "testuser",
    email: str = "test@example.com",
    role: str = "user",
    is_active: bool = True,
    is_verified: bool = True,
    email_verified: bool = True,
    risk_tolerance: str = "moderate",
    first_name: str = "Test",
    last_name: str = "User",
    is_admin: bool = False,
    is_super_admin: bool = False,
) -> MagicMock:
    """Build a MagicMock(spec=User) with the given attributes."""
    mock = MagicMock(spec=User)
    mock.id = id
    mock.username = username
    mock.email = email
    mock.role = role
    mock.is_active = is_active
    mock.is_verified = is_verified
    mock.email_verified = email_verified
    mock.first_name = first_name
    mock.last_name = last_name
    mock.password_hash = "hashed_password"
    mock.trading_mode = "paper"
    mock.country_code = "US"
    mock.tax_residency = None
    mock.kyc_status = None
    mock.accepted_terms_version = None
    mock.phone = None
    mock.totp_enabled = False
    mock.failed_login_attempts = 0
    mock.last_login = None
    mock.created_at = None
    mock.preferences = {}

    # Enum-like attributes — routes access .value on these
    mock.risk_tolerance = RiskTolerance(risk_tolerance)
    mock.jurisdiction = Jurisdiction("us")

    # is_admin / is_super_admin are @property on the real model
    type(mock).is_admin = PropertyMock(return_value=is_admin)
    type(mock).is_super_admin = PropertyMock(return_value=is_super_admin)

    return mock


@pytest.fixture
def mock_user() -> MagicMock:
    """Regular authenticated user (role='user')."""
    return _make_mock_user(
        id=1,
        username="testuser",
        email="test@example.com",
        role="user",
        is_admin=False,
        is_super_admin=False,
    )


@pytest.fixture
def mock_admin() -> MagicMock:
    """Admin user (role='admin')."""
    return _make_mock_user(
        id=2,
        username="adminuser",
        email="admin@example.com",
        role="admin",
        first_name="Admin",
        last_name="User",
        is_admin=True,
        is_super_admin=False,
    )


@pytest.fixture
def mock_super_admin() -> MagicMock:
    """Super-admin user (role='super_admin')."""
    return _make_mock_user(
        id=3,
        username="superadmin",
        email="superadmin@example.com",
        role="super_admin",
        first_name="Super",
        last_name="Admin",
        is_admin=True,
        is_super_admin=True,
    )


# ---------------------------------------------------------------------------
# TestClient fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def client(mock_db, mock_user) -> Generator[TestClient]:
    """
    Authenticated TestClient for a regular user.

    Overrides:
      - get_db        → mock_db
      - get_current_user → mock_user
    """

    def _override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = lambda: mock_user

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def admin_client(mock_db, mock_admin) -> Generator[TestClient]:
    """
    Authenticated TestClient for an admin user.

    Overrides:
      - get_db          → mock_db
      - get_current_user → mock_admin
      - require_admin    → mock_admin
    """

    def _override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = lambda: mock_admin
    app.dependency_overrides[require_admin] = lambda: mock_admin

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(require_admin, None)


@pytest.fixture
def super_admin_client(mock_db, mock_super_admin) -> Generator[TestClient]:
    """
    Authenticated TestClient for a super-admin user.

    Overrides:
      - get_db              → mock_db
      - get_current_user     → mock_super_admin
      - require_admin        → mock_super_admin
      - require_super_admin  → mock_super_admin
    """

    def _override_get_db():
        yield mock_db

    app.dependency_overrides[get_db] = _override_get_db
    app.dependency_overrides[get_current_user] = lambda: mock_super_admin
    app.dependency_overrides[require_admin] = lambda: mock_super_admin
    app.dependency_overrides[require_super_admin] = lambda: mock_super_admin

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.pop(get_db, None)
    app.dependency_overrides.pop(get_current_user, None)
    app.dependency_overrides.pop(require_admin, None)
    app.dependency_overrides.pop(require_super_admin, None)


@pytest.fixture
def unauth_client() -> Generator[TestClient]:
    """
    Unauthenticated TestClient — NO dependency overrides.

    Requests should fail with 401/403 on protected endpoints.
    """
    saved_overrides = dict(app.dependency_overrides)
    app.dependency_overrides.clear()

    with TestClient(app, raise_server_exceptions=False) as c:
        yield c

    app.dependency_overrides.clear()
    app.dependency_overrides.update(saved_overrides)
