"""Tests for RBAC dependencies, JWT validation, and role authorization guards."""

import uuid
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import Role, require_roles
from app.core.security import create_access_token
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, User

OTHER_SECRET = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"

# Live seeded database identifiers from 001_demo_data.sql
ORG_PRIMARY_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER_PRIMARY_ADMIN_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000001")
USER_PRIMARY_MANAGER_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000002")
USER_PRIMARY_VIEWER_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000003")


@pytest.fixture(autouse=True)
def cleanup_overrides():
    """Ensure FastAPI dependency overrides are cleared after each test."""
    yield
    app.dependency_overrides.clear()


def _make_token(
    user_id: uuid.UUID | str,
    org_id: uuid.UUID | str,
    role: str,
    secret_key: str | None = None,
    expires_delta: timedelta | None = None,
) -> str:
    """Helper to mint test access tokens using effective application secret key."""
    secret = secret_key or get_settings().secret_key
    return create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=secret,
        expires_delta=expires_delta or timedelta(minutes=30),
    )


def _setup_mock_db_membership(
    user_id: uuid.UUID,
    org_id: uuid.UUID,
    role: str = Role.SYSTEM_ADMIN,
    user_active: bool = True,
    org_active: bool = True,
):
    """Create mock DB entities matching a user in an organization."""
    user = User(
        id=user_id,
        email="mockuser@example.com",
        hashed_password="dummy_hash",
        full_name="Mock User",
        is_active=user_active,
    )
    org = Organization(
        id=org_id,
        name="Mock Organization",
        slug="mock-org",
        default_currency="USD",
        is_active=org_active,
    )
    membership = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=org_id,
        user_id=user_id,
        role=role,
    )
    return user, membership, org


def _override_db_with_row(row_value):
    """Override FastAPI get_db dependency to return a specific DB query row."""
    mock_session = AsyncMock()
    mock_result = MagicMock()
    mock_result.first.return_value = row_value
    mock_session.execute.return_value = mock_result
    mock_session.commit = AsyncMock()
    mock_session.flush = AsyncMock()

    async def override():
        yield mock_session

    app.dependency_overrides[get_db] = override
    return mock_session


# ---------------------------------------------------------------------------
# 1. Authentication / Token Rejection Tests
# ---------------------------------------------------------------------------


async def test_missing_auth_header_returns_401() -> None:
    """Verify endpoint rejects requests missing Authorization header with 401."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/auth/me")

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"
    assert "credentials were not provided" in data["error"]["message"].lower()


async def test_invalid_scheme_returns_401() -> None:
    """Verify non-Bearer Authorization header returns 401."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Basic dXNlcjpwYXNz"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"


async def test_empty_bearer_token_returns_401() -> None:
    """Verify empty Bearer token returns 401."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer "},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"


async def test_expired_token_returns_401() -> None:
    """Verify expired JWT token returns 401 with descriptive message."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.VIEWER, expires_delta=timedelta(seconds=-10))

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"
    assert "expired" in data["error"]["message"].lower()


async def test_tampered_secret_signature_returns_401() -> None:
    """Verify JWT signed with untrusted secret key returns 401."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.SYSTEM_ADMIN, secret_key=OTHER_SECRET)

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"
    assert "invalid" in data["error"]["message"].lower()


async def test_malformed_token_string_returns_401() -> None:
    """Verify corrupted non-JWT string returns 401."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer this-is-not-a-valid-jwt-token"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"


# ---------------------------------------------------------------------------
# 2. Database State Validation & Inactive User / Org Rejection Tests
# ---------------------------------------------------------------------------


async def test_inactive_user_account_rejected_with_401() -> None:
    """Verify that an inactive user cannot authenticate even with valid unexpired token."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.SYSTEM_ADMIN)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, user_active=False)

    _override_db_with_row((user, membership, org))

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"
    assert "inactive" in data["error"]["message"].lower()


async def test_inactive_organization_rejected_with_401() -> None:
    """Verify that user in an inactive tenant organization is rejected with 401."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.SYSTEM_ADMIN)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, org_active=False)

    _override_db_with_row((user, membership, org))

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"
    assert "organization is inactive" in data["error"]["message"].lower()


async def test_mismatched_role_claim_rejected_with_401() -> None:
    """Verify that a token with role claim mismatched against DB membership is rejected."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.SYSTEM_ADMIN)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, role=Role.VIEWER)

    _override_db_with_row((user, membership, org))

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"
    assert "out of sync" in data["error"]["message"].lower()


async def test_nonexistent_membership_rejected_with_401() -> None:
    """Verify that a user without active membership in the token's org is rejected."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.SYSTEM_ADMIN)

    _override_db_with_row(None)

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"


# ---------------------------------------------------------------------------
# 3. RBAC Role Enforcement Tests (§4.2 Permission Matrix)
# ---------------------------------------------------------------------------


async def test_system_admin_permitted_on_admin_endpoint() -> None:
    """Verify SYSTEM_ADMIN is granted access to PATCH /api/v1/organization."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.SYSTEM_ADMIN)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, role=Role.SYSTEM_ADMIN)

    _override_db_with_row((user, membership, org))

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.patch(
            "/api/v1/organization",
            headers={"Authorization": f"Bearer {token}"},
            json={"name": "Updated Org Name"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["name"] == "Updated Org Name"


async def test_finops_manager_forbidden_on_admin_endpoint() -> None:
    """Verify FINOPS_MANAGER receives 403 Forbidden on PATCH /api/v1/organization."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.FINOPS_MANAGER)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, role=Role.FINOPS_MANAGER)

    mock_session = _override_db_with_row((user, membership, org))

    with patch("app.modules.auth.repository.AuthRepository.record_audit_log", new=AsyncMock()) as mock_audit:
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.patch(
                "/api/v1/organization",
                headers={"Authorization": f"Bearer {token}"},
                json={"name": "Malicious Update"},
            )

    assert response.status_code == 403
    data = response.json()
    assert data["error"]["code"] == "FORBIDDEN"
    assert "insufficient permissions" in data["error"]["message"].lower()

    # Verify audit log was recorded
    mock_audit.assert_awaited_once()
    call_kwargs = mock_audit.call_args.kwargs
    assert call_kwargs["action"] == "AUTHORIZATION_FAILED"
    assert call_kwargs["resource_type"] == "API_ENDPOINT"
    assert call_kwargs["user_id"] == user_id
    assert call_kwargs["organization_id"] == org_id


async def test_viewer_forbidden_on_admin_endpoint() -> None:
    """Verify VIEWER receives 403 Forbidden on PATCH /api/v1/organization."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.VIEWER)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, role=Role.VIEWER)

    _override_db_with_row((user, membership, org))

    with patch("app.modules.auth.repository.AuthRepository.record_audit_log", new=AsyncMock()) as mock_audit:
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.patch(
                "/api/v1/organization",
                headers={"Authorization": f"Bearer {token}"},
                json={"name": "Viewer Attempted Update"},
            )

    assert response.status_code == 403
    data = response.json()
    assert data["error"]["code"] == "FORBIDDEN"
    mock_audit.assert_awaited_once()


async def test_all_roles_permitted_on_read_endpoint() -> None:
    """Verify SYSTEM_ADMIN, FINOPS_MANAGER, and VIEWER can all access GET /api/v1/organization."""
    for test_role in [Role.SYSTEM_ADMIN, Role.FINOPS_MANAGER, Role.VIEWER]:
        user_id = uuid.uuid4()
        org_id = uuid.uuid4()
        token = _make_token(user_id, org_id, test_role)
        user, membership, org = _setup_mock_db_membership(user_id, org_id, role=test_role)

        _override_db_with_row((user, membership, org))

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get(
                "/api/v1/organization",
                headers={"Authorization": f"Bearer {token}"},
            )

        assert response.status_code == 200, f"Failed for role {test_role}"
        data = response.json()
        assert data["id"] == str(org_id)
        assert data["name"] == "Mock Organization"


# ---------------------------------------------------------------------------
# 4. GET /api/v1/auth/me Endpoint Verification (§16 #4)
# ---------------------------------------------------------------------------


async def test_get_me_success() -> None:
    """Verify GET /api/v1/auth/me returns caller user, organization, and role."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token = _make_token(user_id, org_id, Role.FINOPS_MANAGER)
    user, membership, org = _setup_mock_db_membership(user_id, org_id, role=Role.FINOPS_MANAGER)

    _override_db_with_row((user, membership, org))

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["user"]["id"] == str(user_id)
    assert data["user"]["email"] == "mockuser@example.com"
    assert data["organization"]["id"] == str(org_id)
    assert data["organization"]["slug"] == "mock-org"
    assert data["role"] == "FINOPS_MANAGER"
