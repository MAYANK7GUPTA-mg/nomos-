"""Unit tests for AuthService credential verification, tenant membership, and audit events."""

import uuid
from unittest.mock import AsyncMock, patch

import pytest

from app.core.exceptions import AppException, UnauthorizedError
from app.core.rate_limit import auth_rate_limiter
from app.core.security import hash_password
from app.modules.auth.models import Organization, OrganizationMembership, User
from app.modules.auth.schemas import LoginRequest
from app.modules.auth.service import AuthService

TEST_SECRET = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


@pytest.fixture(autouse=True)
def reset_limiter() -> None:
    """Reset rate limiter state before each test."""
    auth_rate_limiter.reset()


async def test_auth_service_login_success() -> None:
    """Verify successful login resolves user, active organization, role, and issues token."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    plain_password = "ValidSecret123!"

    user = User(
        id=user_id,
        email="admin@primary.org",
        hashed_password=hash_password(plain_password),
        full_name="Primary Admin",
        is_active=True,
    )
    org = Organization(
        id=org_id,
        name="Primary Organization",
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

    with patch.object(service.repository, "get_user_by_email", return_value=user), \
         patch.object(service.repository, "get_active_membership_with_org", return_value=(membership, org)), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit, \
         patch.object(service.repository, "create_refresh_token", return_value=None), \
         patch.object(service.settings, "secret_key", TEST_SECRET):

        req = LoginRequest(email="admin@primary.org", password=plain_password)
        res = await service.login(req, client_ip="127.0.0.1", user_agent="PyTestClient")

        assert res.access_token is not None
        assert res.token_type == "bearer"
        assert res.user.email == "admin@primary.org"
        assert res.organization.slug == "primary-org"
        assert res.role == "SYSTEM_ADMIN"

        # Verify audit log recorded LOGIN_SUCCESS without exposing password
        mock_audit.assert_awaited_once()
        audit_kwargs = mock_audit.await_args.kwargs
        assert audit_kwargs["action"] == "USER_LOGIN_SUCCESS"
        assert audit_kwargs["user_id"] == user_id
        assert audit_kwargs["organization_id"] == org_id
        assert "password" not in str(audit_kwargs["details"])


async def test_auth_service_login_invalid_password() -> None:
    """Verify wrong password raises generic 401 and records audit event."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user = User(
        id=uuid.uuid4(),
        email="user@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="User",
        is_active=True,
    )

    with patch.object(service.repository, "get_user_by_email", return_value=user), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = LoginRequest(email="user@primary.org", password="WrongPassword999!")
        with pytest.raises(UnauthorizedError, match="Invalid email or password"):
            await service.login(req, client_ip="127.0.0.1")

        mock_audit.assert_awaited_once()
        audit_kwargs = mock_audit.await_args.kwargs
        assert audit_kwargs["action"] == "USER_LOGIN_FAILED"
        assert "WrongPassword" not in str(audit_kwargs["details"])


async def test_auth_service_login_user_not_found() -> None:
    """Verify non-existent email raises generic 401 anti-enumeration error."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    with patch.object(service.repository, "get_user_by_email", return_value=None), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = LoginRequest(email="nonexistent@primary.org", password="SomePassword123!")
        with pytest.raises(UnauthorizedError, match="Invalid email or password"):
            await service.login(req, client_ip="127.0.0.1")

        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["action"] == "USER_LOGIN_FAILED"


async def test_auth_service_login_inactive_user() -> None:
    """Verify inactive account returns generic 401 and logs account_inactive audit reason."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user = User(
        id=uuid.uuid4(),
        email="inactive@primary.org",
        hashed_password=hash_password("Password123!"),
        full_name="Inactive User",
        is_active=False,
    )

    with patch.object(service.repository, "get_user_by_email", return_value=user), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = LoginRequest(email="inactive@primary.org", password="Password123!")
        with pytest.raises(UnauthorizedError, match="^Invalid email or password\\.$"):
            await service.login(req)

        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["details"]["reason"] == "account_inactive"


async def test_auth_service_login_no_membership() -> None:
    """Verify user without tenant membership returns generic 401 and logs no_active_membership."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    user = User(
        id=uuid.uuid4(),
        email="nomembership@primary.org",
        hashed_password=hash_password("Password123!"),
        full_name="Orphan User",
        is_active=True,
    )

    with patch.object(service.repository, "get_user_by_email", return_value=user), \
         patch.object(service.repository, "get_active_membership_with_org", return_value=None), \
         patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

        req = LoginRequest(email="nomembership@primary.org", password="Password123!")
        with pytest.raises(UnauthorizedError, match="^Invalid email or password\\.$"):
            await service.login(req)

        mock_audit.assert_awaited_once()
        assert mock_audit.await_args.kwargs["details"]["reason"] == "no_active_membership"


async def test_auth_service_all_failure_cases_return_identical_generic_message() -> None:
    """Verify all 4 failure modes return identical generic 401 messages while preserving audit trail."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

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
    user_no_org = User(
        id=uuid.uuid4(),
        email="no_org@primary.org",
        hashed_password=hash_password("RealPassword123!"),
        full_name="No Org User",
        is_active=True,
    )

    scenarios = [
        # (user_lookup, membership_lookup, password, expected_audit_reason)
        (None, None, "AnyPassword123!", "invalid_credentials"),
        (user_active, None, "WrongPassword123!", "invalid_credentials"),
        (user_inactive, None, "RealPassword123!", "account_inactive"),
        (user_no_org, None, "RealPassword123!", "no_active_membership"),
    ]

    for user_obj, memb_obj, password, expected_reason in scenarios:
        auth_rate_limiter.reset()
        with patch.object(service.repository, "get_user_by_email", return_value=user_obj), \
             patch.object(service.repository, "get_active_membership_with_org", return_value=memb_obj), \
             patch.object(service.repository, "record_audit_log", return_value=None) as mock_audit:

            req = LoginRequest(email="test@primary.org", password=password)
            with pytest.raises(UnauthorizedError) as exc_info:
                await service.login(req)

            # Public response message MUST be exactly identical
            assert exc_info.value.message == "Invalid email or password."
            assert exc_info.value.status_code == 401

            # Internal audit log MUST record granular operational reason
            mock_audit.assert_awaited_once()
            assert mock_audit.await_args.kwargs["details"]["reason"] == expected_reason


async def test_auth_service_rate_limiting_triggers_429() -> None:
    """Verify 6 consecutive login attempts from same IP/email trigger 429 RATE_LIMITED."""
    mock_session = AsyncMock()
    service = AuthService(mock_session)

    with patch.object(service.repository, "get_user_by_email", return_value=None), \
         patch.object(service.repository, "record_audit_log", return_value=None):

        req = LoginRequest(email="target@primary.org", password="WrongPassword123!")

        # 5 failed attempts allowed
        for _ in range(5):
            with pytest.raises(UnauthorizedError):
                await service.login(req, client_ip="192.168.1.100")

        # 6th attempt must be rejected with 429
        with pytest.raises(AppException) as exc_info:
            await service.login(req, client_ip="192.168.1.100")

        assert exc_info.value.status_code == 429
        assert exc_info.value.code == "RATE_LIMITED"
