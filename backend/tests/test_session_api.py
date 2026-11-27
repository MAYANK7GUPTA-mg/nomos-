"""Integration and API tests for POST /api/v1/auth/refresh and POST /api/v1/auth/logout."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import ASGITransport

from app.core.rate_limit import auth_rate_limiter
from app.core.security import create_access_token, generate_refresh_token, hash_password, hash_token
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, RefreshToken, User

TEST_SECRET = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_limiter() -> None:
    auth_rate_limiter.reset()


async def test_api_refresh_token_success() -> None:
    """Verify POST /api/v1/auth/refresh rotates token and returns 200 OK."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token_family = uuid.uuid4()

    raw_token = generate_refresh_token()
    token_hash = hash_token(raw_token)

    existing_token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=token_hash,
        token_family=token_family,
        is_revoked=False,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    user = User(
        id=user_id,
        email="user@primary.org",
        hashed_password=hash_password("Password123!"),
        full_name="User",
        is_active=True,
    )
    org = Organization(id=org_id, name="Org", slug="org", default_currency="USD", is_active=True)
    membership = OrganizationMembership(id=uuid.uuid4(), organization_id=org_id, user_id=user_id, role="VIEWER")

    with patch("app.modules.auth.service.AuthRepository.get_refresh_token_by_hash", new=AsyncMock(return_value=existing_token)), \
         patch("app.modules.auth.service.AuthRepository.get_user_by_id", new=AsyncMock(return_value=user)), \
         patch("app.modules.auth.service.AuthRepository.get_active_membership_with_org", new=AsyncMock(return_value=(membership, org))), \
         patch("app.modules.auth.service.AuthRepository.create_refresh_token", new=AsyncMock(return_value=existing_token)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.get_settings") as mock_settings:

        mock_settings.return_value.secret_key = TEST_SECRET
        mock_settings.return_value.access_token_expire_minutes = 30
        mock_settings.return_value.refresh_token_expire_days = 7

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": raw_token},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 1800
        assert existing_token.is_revoked is True


async def test_api_refresh_token_reuse_returns_401() -> None:
    """Verify reuse of revoked token triggers family revocation and returns 401."""
    user_id = uuid.uuid4()
    token_family = uuid.uuid4()

    raw_token = generate_refresh_token()
    token_hash = hash_token(raw_token)

    revoked_token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=token_hash,
        token_family=token_family,
        is_revoked=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )

    with patch("app.modules.auth.service.AuthRepository.get_refresh_token_by_hash", new=AsyncMock(return_value=revoked_token)), \
         patch("app.modules.auth.service.AuthRepository.revoke_token_family", new=AsyncMock(return_value=2)), \
         patch("app.modules.auth.service.AuthRepository.get_active_membership_with_org", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": raw_token},
            )

        assert resp.status_code == 401
        data = resp.json()
        assert data["error"]["code"] == "UNAUTHORIZED"
        assert data["error"]["message"] == "Invalid or revoked refresh token."


async def test_api_refresh_token_expired_returns_401() -> None:
    """Verify expired token returns 401."""
    raw_token = generate_refresh_token()
    expired_token = RefreshToken(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        token_hash=hash_token(raw_token),
        token_family=uuid.uuid4(),
        is_revoked=False,
        expires_at=datetime.now(timezone.utc) - timedelta(minutes=5),
    )

    with patch("app.modules.auth.service.AuthRepository.get_refresh_token_by_hash", new=AsyncMock(return_value=expired_token)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/auth/refresh",
                json={"refresh_token": raw_token},
            )

        assert resp.status_code == 401
        assert resp.json()["error"]["message"] == "Refresh token has expired."


async def test_api_refresh_token_validation_error_returns_422() -> None:
    """Verify too short refresh token returns 422 VALIDATION_ERROR."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": "short"},  # < 16 chars
        )

    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_api_logout_success() -> None:
    """Verify POST /api/v1/auth/logout revokes session and returns 200 OK."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    raw_token = generate_refresh_token()
    token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=hash_token(raw_token),
        token_family=uuid.uuid4(),
        is_revoked=False,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )
    valid_access_token = create_access_token(
        user_id=user_id,
        org_id=org_id,
        role="SYSTEM_ADMIN",
        secret_key=TEST_SECRET,
    )

    with patch("app.modules.auth.service.AuthRepository.get_refresh_token_by_hash", new=AsyncMock(return_value=token)), \
         patch("app.modules.auth.service.AuthRepository.revoke_token_family", new=AsyncMock(return_value=1)), \
         patch("app.modules.auth.service.AuthRepository.get_active_membership_with_org", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.get_settings") as mock_settings:

        mock_settings.return_value.secret_key = TEST_SECRET

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {valid_access_token}"},
                json={"refresh_token": raw_token},
            )

        assert resp.status_code == 200
        assert resp.json()["message"] == "Logged out successfully."
        assert token.is_revoked is True


async def test_api_logout_invalid_access_token_returns_401() -> None:
    """Verify POST /api/v1/auth/logout with bad access token returns 401."""
    with patch("app.modules.auth.service.get_settings") as mock_settings:
        mock_settings.return_value.secret_key = TEST_SECRET

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            resp = await client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": "Bearer bad.token.here"},
                json={"refresh_token": generate_refresh_token()},
            )

        assert resp.status_code == 401
        assert resp.json()["error"]["message"] == "Invalid access token."
