"""Integration and API tests for POST /api/v1/auth/login."""

import uuid
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from httpx import ASGITransport

from app.core.rate_limit import auth_rate_limiter
from app.core.security import hash_password
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, User

TEST_SECRET = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_limiter() -> None:
    """Reset rate limiter state before each test."""
    auth_rate_limiter.reset()


async def test_api_login_success() -> None:
    """Verify POST /api/v1/auth/login returns 200 OK with token and user profile."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    plain_password = "Password123!"

    user = User(
        id=user_id,
        email="testadmin@primary.org",
        hashed_password=hash_password(plain_password),
        full_name="Test FinOps Admin",
        is_active=True,
    )
    org = Organization(
        id=org_id,
        name="Primary Demo Organization",
        slug="primary-org",
        default_currency="USD",
        is_active=True,
    )
    membership = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=org_id,
        user_id=user_id,
        role="SYSTEM_ADMIN",
    )

    with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=user)), \
         patch("app.modules.auth.service.AuthRepository.get_active_membership_with_org", new=AsyncMock(return_value=(membership, org))), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.AuthRepository.create_refresh_token", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.get_settings") as mock_settings:

        mock_settings.return_value.secret_key = TEST_SECRET
        mock_settings.return_value.access_token_expire_minutes = 30
        mock_settings.return_value.refresh_token_expire_days = 7

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "testadmin@primary.org", "password": plain_password},
            )

        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert data["token_type"] == "bearer"
        assert data["expires_in"] == 1800
        assert data["user"]["email"] == "testadmin@primary.org"
        assert data["organization"]["slug"] == "primary-org"
        assert data["role"] == "SYSTEM_ADMIN"
        assert "x-request-id" in response.headers


async def test_api_login_invalid_password_returns_401() -> None:
    """Verify wrong password returns 401 with standard ErrorEnvelope."""
    user = User(
        id=uuid.uuid4(),
        email="user@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="User",
        is_active=True,
    )

    with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=user)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "user@primary.org", "password": "WrongPassword999!"},
            )

        assert response.status_code == 401
        data = response.json()
        assert "error" in data
        assert data["error"]["code"] == "UNAUTHORIZED"
        assert data["error"]["message"] == "Invalid email or password."


async def test_api_login_unknown_email_returns_401() -> None:
    """Verify non-existent user returns uniform 401 anti-enumeration response."""
    with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "nonexistent@primary.org", "password": "Password123!"},
            )

        assert response.status_code == 401
        data = response.json()
        assert data["error"]["code"] == "UNAUTHORIZED"
        assert data["error"]["message"] == "Invalid email or password."


async def test_api_login_inactive_user_returns_401() -> None:
    """Verify inactive account returns generic 401 anti-enumeration response."""
    user = User(
        id=uuid.uuid4(),
        email="inactive@primary.org",
        hashed_password=hash_password("Password123!"),
        full_name="Deactivated User",
        is_active=False,
    )

    with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=user)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "inactive@primary.org", "password": "Password123!"},
            )

        assert response.status_code == 401
        data = response.json()
        assert data["error"]["code"] == "UNAUTHORIZED"
        assert data["error"]["message"] == "Invalid email or password."


async def test_api_login_no_membership_returns_401() -> None:
    """Verify user without active tenant membership returns generic 401 anti-enumeration response."""
    user = User(
        id=uuid.uuid4(),
        email="nomembership@primary.org",
        hashed_password=hash_password("Password123!"),
        full_name="Orphan User",
        is_active=True,
    )

    with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=user)), \
         patch("app.modules.auth.service.AuthRepository.get_active_membership_with_org", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/api/v1/auth/login",
                json={"email": "nomembership@primary.org", "password": "Password123!"},
            )

        assert response.status_code == 401
        data = response.json()
        assert data["error"]["code"] == "UNAUTHORIZED"
        assert data["error"]["message"] == "Invalid email or password."


async def test_api_login_all_failure_modes_return_identical_public_envelope() -> None:
    """Verify all authentication failure conditions yield indistinguishable HTTP 401 responses."""
    user_active = User(
        id=uuid.uuid4(),
        email="active@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="Active User",
        is_active=True,
    )
    user_inactive = User(
        id=uuid.uuid4(),
        email="inactive@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="Inactive User",
        is_active=False,
    )
    user_orphan = User(
        id=uuid.uuid4(),
        email="orphan@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="Orphan User",
        is_active=True,
    )

    cases = [
        # (user_return, membership_return, test_password)
        (None, None, "AnyPassword123!"),                           # Unknown email
        (user_active, None, "IncorrectPassword123!"),              # Invalid password
        (user_inactive, None, "RealPassword123!"),                 # Inactive account
        (user_orphan, None, "RealPassword123!"),                   # No active org membership
    ]

    transport = ASGITransport(app=app)
    for user_mock, memb_mock, pwd in cases:
        auth_rate_limiter.reset()
        with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=user_mock)), \
             patch("app.modules.auth.service.AuthRepository.get_active_membership_with_org", new=AsyncMock(return_value=memb_mock)), \
             patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
                res = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "user@primary.org", "password": pwd},
                )

            assert res.status_code == 401
            body = res.json()
            assert body["error"]["code"] == "UNAUTHORIZED"
            assert body["error"]["message"] == "Invalid email or password."
            assert "details" in body["error"]
            assert "request_id" in body["error"]


async def test_api_login_invalid_email_format_returns_422() -> None:
    """Verify invalid email string triggers 422 VALIDATION_ERROR envelope."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/api/v1/auth/login",
            json={"email": "not-an-email-address", "password": "Password123!"},
        )
    assert response.status_code == 422
    data = response.json()
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert any("email" in d["field"] for d in data["error"]["details"])


async def test_cors_preflight_allows_configured_origin_and_authorization_header() -> None:
    """Verify an explicit development origin can preflight bearer-authenticated API calls."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.options(
            "/api/v1/auth/login",
            headers={
                "Origin": "http://127.0.0.1:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "authorization,content-type",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"
    assert "authorization" in response.headers["access-control-allow-headers"].lower()
    assert response.headers.get("access-control-allow-credentials") is None


async def test_api_login_rate_limiting_returns_429() -> None:
    """Verify 5 failed attempts followed by 6th request returns 429 RATE_LIMITED envelope."""
    with patch("app.modules.auth.service.AuthRepository.get_user_by_email", new=AsyncMock(return_value=None)), \
         patch("app.modules.auth.service.AuthRepository.record_audit_log", new=AsyncMock(return_value=None)):

        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 5 failed attempts
            for _ in range(5):
                resp = await client.post(
                    "/api/v1/auth/login",
                    json={"email": "bruteforce@primary.org", "password": "wrong"},
                )
                assert resp.status_code == 401

            # 6th attempt should be blocked
            blocked_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": "bruteforce@primary.org", "password": "wrong"},
            )
            assert blocked_resp.status_code == 429
            data = blocked_resp.json()
            assert data["error"]["code"] == "RATE_LIMITED"
            assert "Too many login attempts" in data["error"]["message"]
