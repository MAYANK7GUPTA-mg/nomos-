"""Unit and API tests for Google/Microsoft OAuth endpoints and hybrid password setup."""

import time
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from httpx import ASGITransport

from app.core.config import Settings
from app.core.exceptions import UnauthorizedError, ValidationError
from app.core.security import decode_access_token, hash_password, verify_password
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, User
from app.modules.auth.oauth import (
    OAUTH_STATE_COOKIE,
    OAUTH_STATE_TTL_SECONDS,
    _handle_oauth_callback,
    _sign_oauth_state,
)
from app.modules.auth.schemas import SetPasswordRequest
from app.modules.auth.service import AuthService

TEST_SECRET = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"


@pytest.mark.asyncio
async def test_google_authorize_unconfigured_returns_401() -> None:
    """GET /api/v1/auth/google/authorize returns 401 when credentials are not configured."""
    empty_settings = Settings(
        secret_key=TEST_SECRET,
        google_client_id=None,
        google_client_secret=None,
    )
    app.dependency_overrides.clear()
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: empty_settings
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            resp = await client.get("/api/v1/auth/google/authorize", follow_redirects=False)
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_google_authorize_configured_redirects_to_google() -> None:
    """GET /api/v1/auth/google/authorize redirects to Google consent screen when configured."""
    configured = Settings(
        secret_key=TEST_SECRET,
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: configured
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            resp = await client.get("/api/v1/auth/google/authorize", follow_redirects=False)
        assert resp.status_code == 302
        location = resp.headers["location"]
        assert location.startswith("https://accounts.google.com/o/oauth2/v2/auth")
        assert "prompt=select_account" in location
        assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fapi%2Fv1%2Fauth%2Fgoogle%2Fcallback" in location
        set_cookie = resp.headers.get("set-cookie", "")
        assert "nomos_oauth_state=google:" in set_cookie
        assert "HttpOnly" in set_cookie
        assert "SameSite=lax" in set_cookie.lower() or "samesite=lax" in set_cookie.lower()
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_microsoft_authorize_unconfigured_returns_401() -> None:
    """GET /api/v1/auth/microsoft/authorize returns 401 when credentials are not configured."""
    empty_settings = Settings(
        secret_key=TEST_SECRET,
        microsoft_client_id=None,
        microsoft_client_secret=None,
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: empty_settings
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            resp = await client.get("/api/v1/auth/microsoft/authorize", follow_redirects=False)
        assert resp.status_code == 401
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_microsoft_authorize_configured_redirects_to_microsoft() -> None:
    """GET /api/v1/auth/microsoft/authorize redirects to Microsoft Entra when configured."""
    configured = Settings(
        secret_key=TEST_SECRET,
        microsoft_client_id="test-ms-client-id",
        microsoft_client_secret="test-ms-client-secret",
        microsoft_tenant_id="common",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: configured
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://localhost:8000"
        ) as client:
            resp = await client.get("/api/v1/auth/microsoft/authorize", follow_redirects=False)
        assert resp.status_code == 302
        location = resp.headers["location"]
        assert location.startswith("https://login.microsoftonline.com/common/oauth2/v2.0/authorize")
        assert "redirect_uri=http%3A%2F%2Flocalhost%3A8000%2Fapi%2Fv1%2Fauth%2Fmicrosoft%2Fcallback" in location
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_oauth_callback_new_user_auto_registers_with_onboarding() -> None:
    """New Google OAuth user is auto-registered (never SYSTEM_ADMIN) and sent to onboarding."""
    settings = Settings(secret_key=TEST_SECRET)
    mock_db = AsyncMock()
    created_user = User(
        id=uuid.uuid4(),
        email="newuser@example.com",
        hashed_password=None,
        oauth_provider="google",
        full_name="New User",
        is_active=True,
    )

    with patch("app.modules.auth.oauth.AuthRepository") as MockRepo:
        repo_instance = MockRepo.return_value
        repo_instance.get_user_by_email = AsyncMock(return_value=None)
        repo_instance.create_user = AsyncMock(return_value=created_user)
        repo_instance.get_active_membership_with_org = AsyncMock(return_value=None)
        repo_instance.create_refresh_token = AsyncMock()
        repo_instance.record_audit_log = AsyncMock()

        resp = await _handle_oauth_callback(
            provider="google",
            email="newuser@example.com",
            full_name="New User",
            settings=settings,
            db=mock_db,
            client_ip="127.0.0.1",
            user_agent="pytest",
        )

    assert resp.status_code == 302
    query = parse_qs(urlparse(resp.headers["location"]).query)
    assert query["needs_onboarding"] == ["true"]
    assert "access_token" in query
    assert "refresh_token" in query

    # Verify JWT keeps org_id="onboarding" & role="ONBOARDING" while audit log receives organization_id=None
    claims = decode_access_token(query["access_token"][0], TEST_SECRET)
    assert claims["org_id"] == "onboarding"
    assert claims["role"] == "ONBOARDING"

    login_audit_calls = [
        call for call in repo_instance.record_audit_log.call_args_list
        if call.kwargs.get("action") == "USER_LOGIN_SUCCESS"
    ]
    assert len(login_audit_calls) == 1
    assert login_audit_calls[0].kwargs["organization_id"] is None


@pytest.mark.asyncio
async def test_oauth_callback_provisioned_user_issues_tokens() -> None:
    """Provisioned user with active org membership receives JWT access + refresh tokens."""
    settings = Settings(secret_key=TEST_SECRET)
    mock_db = AsyncMock()
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    user = User(
        id=user_id,
        email="sso@primary.org",
        hashed_password=None,
        oauth_provider=None,
        full_name="SSO User",
        is_active=True,
    )
    org = Organization(
        id=org_id,
        name="Primary Org",
        slug="primary-org",
        default_currency="USD",
        is_active=True,
    )
    membership = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=org_id,
        user_id=user_id,
        role="FINOPS_MANAGER",
    )

    with patch("app.modules.auth.oauth.AuthRepository") as MockRepo:
        repo_instance = MockRepo.return_value
        repo_instance.get_user_by_email = AsyncMock(return_value=user)
        repo_instance.get_active_membership_with_org = AsyncMock(return_value=(membership, org))
        repo_instance.create_refresh_token = AsyncMock()
        repo_instance.record_audit_log = AsyncMock()

        resp = await _handle_oauth_callback(
            provider="google",
            email="sso@primary.org",
            full_name="SSO User",
            settings=settings,
            db=mock_db,
            client_ip="127.0.0.1",
            user_agent="pytest",
        )

    assert resp.status_code == 302
    query = parse_qs(urlparse(resp.headers["location"]).query)
    assert "access_token" in query
    assert "refresh_token" in query
    assert user.oauth_provider == "google"


@pytest.mark.asyncio
async def test_set_password_for_oauth_only_user() -> None:
    """OAuth-only user (hashed_password=None) can set a local password without current_password."""
    mock_db = AsyncMock()
    service = AuthService(mock_db)
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    user = User(
        id=user_id,
        email="sso@primary.org",
        hashed_password=None,
        oauth_provider="google",
        full_name="SSO User",
        is_active=True,
    )
    service.repository = MagicMock()
    service.repository.get_user_by_id = AsyncMock(return_value=user)
    service.repository.record_audit_log = AsyncMock()

    res = await service.set_password(
        user_id=user_id,
        organization_id=org_id,
        request=SetPasswordRequest(new_password="StrongPassword123!"),
    )

    assert res.has_password is True
    assert user.hashed_password is not None
    assert verify_password("StrongPassword123!", user.hashed_password)


@pytest.mark.asyncio
async def test_change_password_requires_correct_current_password() -> None:
    """User with existing password must provide correct current_password."""
    mock_db = AsyncMock()
    service = AuthService(mock_db)
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()

    user = User(
        id=user_id,
        email="user@primary.org",
        hashed_password=hash_password("OldPassword123!"),
        full_name="Password User",
        is_active=True,
    )
    service.repository = MagicMock()
    service.repository.get_user_by_id = AsyncMock(return_value=user)
    service.repository.record_audit_log = AsyncMock()

    with pytest.raises(UnauthorizedError):
        await service.set_password(
            user_id=user_id,
            organization_id=org_id,
            request=SetPasswordRequest(
                current_password="WrongPassword123!",
                new_password="NewStrongPassword123!",
            ),
        )


@pytest.mark.asyncio
async def test_google_callback_rejects_missing_or_mismatched_state() -> None:
    """GET /api/v1/auth/google/callback rejects missing, tampered, or mismatched state."""
    configured = Settings(
        secret_key=TEST_SECRET,
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: configured
    now = int(time.time())
    valid_sig = _sign_oauth_state("google", now, "expected-state", configured)
    ms_sig = _sign_oauth_state("microsoft", now, "expected-state", configured)

    try:
        # 1. Missing cookie -> missing_state
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000"
        ) as client:
            resp1 = await client.get(
                "/api/v1/auth/google/callback?code=abc&state=xyz",
                follow_redirects=False,
            )
            assert resp1.status_code == 302
            assert "error=missing_state" in resp1.headers["location"]

        # 2. Mismatched state -> invalid_state
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
            cookies={OAUTH_STATE_COOKIE: f"google:{now}:expected-state:{valid_sig}"},
        ) as client:
            resp2 = await client.get(
                "/api/v1/auth/google/callback?code=abc&state=wrong-state",
                follow_redirects=False,
            )
            assert resp2.status_code == 302
            assert "error=invalid_state" in resp2.headers["location"]

        # 3. Tampered signature -> invalid_state
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
            cookies={OAUTH_STATE_COOKIE: f"google:{now}:expected-state:tampered-sig"},
        ) as client:
            resp3 = await client.get(
                "/api/v1/auth/google/callback?code=abc&state=expected-state",
                follow_redirects=False,
            )
            assert resp3.status_code == 302
            assert "error=invalid_state" in resp3.headers["location"]

        # 4. Cross-provider state replay -> invalid_state
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
            cookies={OAUTH_STATE_COOKIE: f"microsoft:{now}:expected-state:{ms_sig}"},
        ) as client:
            resp4 = await client.get(
                "/api/v1/auth/google/callback?code=abc&state=expected-state",
                follow_redirects=False,
            )
            assert resp4.status_code == 302
            assert "error=invalid_state" in resp4.headers["location"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_google_callback_rejects_expired_state() -> None:
    """GET /api/v1/auth/google/callback rejects state older than OAUTH_STATE_TTL_SECONDS."""
    configured = Settings(
        secret_key=TEST_SECRET,
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: configured
    expired_at = int(time.time()) - OAUTH_STATE_TTL_SECONDS - 10
    sig = _sign_oauth_state("google", expired_at, "old-state", configured)

    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1:8000",
            cookies={OAUTH_STATE_COOKIE: f"google:{expired_at}:old-state:{sig}"},
        ) as client:
            resp = await client.get(
                "/api/v1/auth/google/callback?code=abc&state=old-state",
                follow_redirects=False,
            )
        assert resp.status_code == 302
        assert "error=expired_state" in resp.headers["location"]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_google_authorize_and_callback_valid_state_roundtrip() -> None:
    """Valid state generated in /google/authorize passes /google/callback and clears cookie."""
    configured = Settings(
        secret_key=TEST_SECRET,
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
        oauth_frontend_redirect_url="http://127.0.0.1:5173/auth/callback",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: configured

    mock_userinfo_resp = MagicMock()
    mock_userinfo_resp.raise_for_status = MagicMock()
    mock_userinfo_resp.json = MagicMock(
        return_value={"email": "sso@primary.org", "email_verified": True, "name": "SSO User"}
    )

    mock_oauth_client = MagicMock()
    mock_oauth_client.create_authorization_url = MagicMock(
        side_effect=lambda url, **kw: (f"{url}?state={kw['state']}", kw["state"])
    )
    mock_oauth_client.fetch_token = AsyncMock(return_value={"access_token": "google-tok"})
    mock_oauth_client.get = AsyncMock(return_value=mock_userinfo_resp)
    mock_oauth_client.aclose = AsyncMock()

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    user = User(
        id=user_id,
        email="sso@primary.org",
        hashed_password=None,
        oauth_provider="google",
        full_name="SSO User",
        is_active=True,
    )
    org = Organization(
        id=org_id,
        name="Primary Org",
        slug="primary-org",
        default_currency="USD",
        is_active=True,
    )
    membership = OrganizationMembership(
        id=uuid.uuid4(),
        organization_id=org_id,
        user_id=user_id,
        role="FINOPS_MANAGER",
    )

    try:
        with (
            patch("app.modules.auth.oauth._build_google_client", return_value=mock_oauth_client),
            patch("app.modules.auth.oauth.AuthRepository") as MockRepo,
        ):
            repo_instance = MockRepo.return_value
            repo_instance.get_user_by_email = AsyncMock(return_value=user)
            repo_instance.get_active_membership_with_org = AsyncMock(return_value=(membership, org))
            repo_instance.create_refresh_token = AsyncMock()
            repo_instance.record_audit_log = AsyncMock()

            async with httpx.AsyncClient(
                transport=ASGITransport(app=app), base_url="http://127.0.0.1:8000"
            ) as client:
                auth_resp = await client.get(
                    "/api/v1/auth/google/authorize", follow_redirects=False
                )
                assert auth_resp.status_code == 302
                set_cookie = auth_resp.headers.get("set-cookie", "")
                assert f"{OAUTH_STATE_COOKIE}=google:" in set_cookie
                assert "HttpOnly" in set_cookie
                assert "Path=/api/v1/auth" in set_cookie
                assert OAUTH_STATE_COOKIE in client.cookies
                state = parse_qs(urlparse(auth_resp.headers["location"]).query)["state"][0]

                cb_resp = await client.get(
                    f"/api/v1/auth/google/callback?code=auth-code&state={state}",
                    follow_redirects=False,
                )

            assert cb_resp.status_code == 302
            cb_loc = cb_resp.headers["location"]
            assert cb_loc.startswith("http://127.0.0.1:5173/auth/callback?")
            cb_query = parse_qs(urlparse(cb_loc).query)
            assert "access_token" in cb_query
            assert "refresh_token" in cb_query
            login_audit_calls = [
                call for call in repo_instance.record_audit_log.call_args_list
                if call.kwargs.get("action") == "USER_LOGIN_SUCCESS"
            ]
            assert len(login_audit_calls) == 1
            assert login_audit_calls[0].kwargs["organization_id"] == org_id
            # Single-use cookie cleared
            assert f'{OAUTH_STATE_COOKIE}=""' in cb_resp.headers.get("set-cookie", "") or "Max-Age=0" in cb_resp.headers.get("set-cookie", "")
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_google_authorize_sets_secure_cookie_in_production() -> None:
    """Production environment sets Secure flag on the OAuth state cookie."""
    prod_settings = Settings(
        environment="production",
        secret_key=TEST_SECRET,
        google_client_id="test-google-client-id",
        google_client_secret="test-google-client-secret",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: prod_settings
    try:
        async with httpx.AsyncClient(
            transport=ASGITransport(app=app), base_url="https://nomos.example.com"
        ) as client:
            resp = await client.get("/api/v1/auth/google/authorize", follow_redirects=False)
        assert resp.status_code == 302
        set_cookie = resp.headers.get("set-cookie", "")
        assert "Secure" in set_cookie
        assert "HttpOnly" in set_cookie
    finally:
        app.dependency_overrides.clear()
