"""Unit tests for AuthService refresh token rotation, session management, and reuse detection."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from app.core.exceptions import UnauthorizedError
from app.core.rate_limit import auth_rate_limiter
from app.core.security import generate_refresh_token, hash_password, hash_token
from app.modules.auth.models import Organization, OrganizationMembership, RefreshToken, User
from app.modules.auth.schemas import LogoutRequest, TokenRefreshRequest
from app.modules.auth.service import AuthService

TEST_SECRET = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_limiter() -> None:
    auth_rate_limiter.reset()


async def test_refresh_token_success_rotates_and_preserves_family() -> None:
    """Verify presenting valid unexpired token rotates token and preserves token_family."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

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
        email="dev@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="Dev User",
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

    with patch.object(service.repository, "get_refresh_token_by_hash", return_value=existing_token), \
         patch.object(service.repository, "get_user_by_id", return_value=user), \
         patch.object(service.repository, "get_active_membership_with_org", return_value=(membership, org)), \
         patch.object(service.repository, "create_refresh_token") as mock_create, \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit, \
         patch.object(service.settings, "secret_key", TEST_SECRET):

        mock_create.return_value = RefreshToken(
            id=uuid.uuid4(),
            user_id=user_id,
            token_hash="newhash",
            token_family=token_family,
            is_revoked=False,
            expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        )

        req = TokenRefreshRequest(refresh_token=raw_token)
        res = await service.refresh_token(req, client_ip="127.0.0.1")

        # 1. Existing token must be marked is_revoked = True
        assert existing_token.is_revoked is True

        # 2. New token must share exact same token_family
        mock_create.assert_awaited_once()
        assert mock_create.await_args.kwargs["token_family"] == token_family

        # 3. Response contains new access token and rotated refresh token
        assert res.access_token is not None
        assert res.refresh_token is not None
        assert res.refresh_token != raw_token
        assert res.token_type == "bearer"
        assert res.expires_in == 1800

        # 4. Audit log recorded without sensitive raw tokens
        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["action"] == "TOKEN_REFRESH_SUCCESS"
        assert "token_family" in mock_audit.await_args.kwargs["details"]
        assert "refresh_token" not in mock_audit.await_args.kwargs["details"]


async def test_refresh_token_reuse_detection_revokes_entire_family() -> None:
    """Verify presenting an already-revoked token revokes all tokens in family (§17.2)."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token_family = uuid.uuid4()

    raw_token = generate_refresh_token()
    token_hash = hash_token(raw_token)

    # Already revoked token (compromised / replayed)
    stolen_token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=token_hash,
        token_family=token_family,
        is_revoked=True,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )

    org = Organization(id=org_id, name="Org", slug="org", default_currency="USD", is_active=True)
    membership = OrganizationMembership(id=uuid.uuid4(), organization_id=org_id, user_id=user_id, role="VIEWER")

    with patch.object(service.repository, "get_refresh_token_by_hash", return_value=stolen_token), \
         patch.object(service.repository, "revoke_token_family", return_value=3) as mock_revoke_family, \
         patch.object(service.repository, "get_active_membership_with_org", return_value=(membership, org)), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = TokenRefreshRequest(refresh_token=raw_token)
        with pytest.raises(UnauthorizedError, match="Invalid or revoked refresh token"):
            await service.refresh_token(req, client_ip="198.51.100.1")

        # Entire token family revoked
        mock_revoke_family.assert_awaited_once_with(token_family)

        # Audit event recorded with threat telemetry
        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["action"] == "TOKEN_REUSE_DETECTED"
        assert mock_audit.await_args.kwargs["details"]["token_family"] == str(token_family)
        assert mock_audit.await_args.kwargs["details"]["revoked_tokens"] == 3


async def test_refresh_token_expired_is_rejected_and_revoked() -> None:
    """Verify presenting expired token rejects with 401 and marks token revoked."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    raw_token = generate_refresh_token()
    token_hash = hash_token(raw_token)

    expired_token = RefreshToken(
        id=uuid.uuid4(),
        user_id=uuid.uuid4(),
        token_hash=token_hash,
        token_family=uuid.uuid4(),
        is_revoked=False,
        expires_at=datetime.now(timezone.utc) - timedelta(hours=1),  # Expired
    )

    with patch.object(service.repository, "get_refresh_token_by_hash", return_value=expired_token), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = TokenRefreshRequest(refresh_token=raw_token)
        with pytest.raises(UnauthorizedError, match="Refresh token has expired"):
            await service.refresh_token(req)

        assert expired_token.is_revoked is True
        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["action"] == "TOKEN_REFRESH_FAILED"
        assert mock_audit.await_args.kwargs["details"]["reason"] == "token_expired"


async def test_refresh_token_unknown_token_rejected() -> None:
    """Verify presenting non-existent token raises 401 without user leakage."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    with patch.object(service.repository, "get_refresh_token_by_hash", return_value=None), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = TokenRefreshRequest(refresh_token=generate_refresh_token())
        with pytest.raises(UnauthorizedError, match="Invalid or expired refresh token"):
            await service.refresh_token(req)

        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["action"] == "TOKEN_REFRESH_FAILED"
        assert mock_audit.await_args.kwargs["details"]["reason"] == "token_not_found"


async def test_refresh_token_inactive_user_revokes_family() -> None:
    """Verify refresh attempt by deactivated user revokes entire token family."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user_id = uuid.uuid4()
    token_family = uuid.uuid4()

    token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=hash_token("some_token"),
        token_family=token_family,
        is_revoked=False,
        expires_at=datetime.now(timezone.utc) + timedelta(days=5),
    )
    inactive_user = User(
        id=user_id,
        email="inactive@primary.org",
        hashed_password="hash",
        full_name="Inactive",
        is_active=False,
    )

    with patch.object(service.repository, "get_refresh_token_by_hash", return_value=token), \
         patch.object(service.repository, "get_user_by_id", return_value=inactive_user), \
         patch.object(service.repository, "revoke_token_family", return_value=1) as mock_revoke_family, \
         patch.object(service.repository, "record_audit_log", return_value=None):

        req = TokenRefreshRequest(refresh_token="some_token_string_here_123")
        with pytest.raises(UnauthorizedError, match="Invalid or expired refresh token"):
            await service.refresh_token(req)

        mock_revoke_family.assert_awaited_once_with(token_family)


async def test_logout_revokes_token_family_and_logs_audit() -> None:
    """Verify logout revokes active refresh token and associated family (§17.2)."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token_family = uuid.uuid4()

    raw_token = generate_refresh_token()
    token_hash = hash_token(raw_token)

    active_token = RefreshToken(
        id=uuid.uuid4(),
        user_id=user_id,
        token_hash=token_hash,
        token_family=token_family,
        is_revoked=False,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )

    org = Organization(id=org_id, name="Org", slug="org", default_currency="USD", is_active=True)
    membership = OrganizationMembership(id=uuid.uuid4(), organization_id=org_id, user_id=user_id, role="SYSTEM_ADMIN")

    with patch.object(service.repository, "get_refresh_token_by_hash", return_value=active_token), \
         patch.object(service.repository, "revoke_token_family", return_value=1) as mock_revoke, \
         patch.object(service.repository, "get_active_membership_with_org", return_value=(membership, org)), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = LogoutRequest(refresh_token=raw_token)
        res = await service.logout(req, client_ip="127.0.0.1")

        assert res.message == "Logged out successfully."
        assert active_token.is_revoked is True
        mock_revoke.assert_awaited_once_with(token_family)

        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["action"] == "USER_LOGOUT"
        assert mock_audit.await_args.kwargs["details"]["token_family"] == str(token_family)


async def test_logout_with_invalid_access_token_raises_401() -> None:
    """Verify logout with invalid Bearer access token returns 401."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    with patch.object(service.settings, "secret_key", TEST_SECRET):
        req = LogoutRequest(refresh_token=generate_refresh_token())
        with pytest.raises(UnauthorizedError, match="Invalid access token"):
            await service.logout(req, auth_header="Bearer invalid.jwt.token")
