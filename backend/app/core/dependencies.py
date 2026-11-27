"""Authentication and Role-Based Access Control (RBAC) dependencies.

Provides reusable authenticated-user dependencies, role verification guards,
and active tenant context injection matching System Design §4.1, §4.2, and §16.
"""

import inspect
import logging
import uuid
from collections.abc import Sequence
from dataclasses import dataclass

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError
from app.core.security import decode_access_token
from app.modules.auth.models import Organization, OrganizationMembership, User
from app.modules.auth.repository import AuthRepository

logger = logging.getLogger("app.core.dependencies")

# Bearer scheme configured with auto_error=False to guarantee standardized 401 error envelopes
oauth2_scheme = HTTPBearer(auto_error=False)


class Role:
    """Approved RBAC roles for Individual, Organization, and Platform scopes."""

    OWNER = "OWNER"
    ADMIN = "ADMIN"
    SYSTEM_ADMIN = "SYSTEM_ADMIN"
    FINOPS_MANAGER = "FINOPS_MANAGER"
    VIEWER = "VIEWER"
    ONBOARDING = "ONBOARDING"


ALL_ROLES: tuple[str, ...] = (
    Role.OWNER,
    Role.ADMIN,
    Role.SYSTEM_ADMIN,
    Role.FINOPS_MANAGER,
    Role.VIEWER,
)


@dataclass(frozen=True)
class AuthenticatedIdentity:
    """Authenticated user identity prior to or independent of an active workspace."""

    user_id: uuid.UUID
    email: str
    full_name: str
    user: User
    organization_id: uuid.UUID | None = None
    organization: Organization | None = None
    role: str = Role.ONBOARDING


@dataclass(frozen=True)
class AuthenticatedUser:
    """Immutable context object representing an authenticated caller within an active tenant."""

    user_id: uuid.UUID
    organization_id: uuid.UUID
    role: str
    email: str
    full_name: str
    user: User
    organization: Organization
    membership: OrganizationMembership


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedUser:
    """Authenticate incoming HTTP request using HS256 JWT access token.

    Validates signature, expiration, active user status, active tenant organization,
    and ensures client token claims strictly match trusted database membership.
    """
    if credentials is None:
        auth_header = request.headers.get("Authorization") or request.headers.get("authorization")
        if auth_header:
            raise UnauthorizedError("Invalid authentication credentials.")
        raise UnauthorizedError("Authentication credentials were not provided.")

    raw_token = credentials.credentials
    if not raw_token:
        raise UnauthorizedError("Authentication credentials were not provided.")

    settings = get_settings()
    secret_key = settings.secret_key
    if not secret_key:
        logger.error("Cryptographic SECRET_KEY is not configured on server.")
        raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")

    try:
        payload = decode_access_token(raw_token, secret_key)
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Access token has expired.")
    except jwt.PyJWTError:
        raise UnauthorizedError("Invalid access token.")
    except Exception as exc:
        logger.warning("Access token decoding failed: %s", exc)
        raise UnauthorizedError("Invalid access token.")

    sub = payload.get("sub")
    org_id = payload.get("org_id")
    role = payload.get("role")

    if not sub or not org_id or not role:
        raise UnauthorizedError("Token claims are incomplete or invalid.")

    try:
        user_uuid = uuid.UUID(str(sub))
        org_uuid = uuid.UUID(str(org_id))
    except (ValueError, TypeError):
        raise UnauthorizedError("Token identifier claims are malformed.")

    # Query user, active membership, and tenant organization in a single parameterized query
    stmt = (
        select(User, OrganizationMembership, Organization)
        .join(OrganizationMembership, OrganizationMembership.user_id == User.id)
        .join(Organization, OrganizationMembership.organization_id == Organization.id)
        .where(
            User.id == user_uuid,
            OrganizationMembership.organization_id == org_uuid,
            OrganizationMembership.is_active.is_(True),
        )
    )
    result = await db.execute(stmt)
    row = result.first()

    if not row:
        raise UnauthorizedError("Active user or organization membership not found.")

    user, membership, organization = row[0], row[1], row[2]

    if not user.is_active:
        raise UnauthorizedError("Account is inactive or disabled.")

    if not organization.is_active:
        raise UnauthorizedError("Organization is inactive or disabled.")

    # Critical security invariant: database membership role must match token claim
    if membership.role != role:
        raise UnauthorizedError("Session role claims are invalid or out of sync.")

    return AuthenticatedUser(
        user_id=user.id,
        organization_id=organization.id,
        role=membership.role,
        email=user.email,
        full_name=user.full_name,
        user=user,
        organization=organization,
        membership=membership,
    )


get_current_active_user = get_current_user


def require_roles(allowed_roles: Sequence[str]):
    """Factory creating an authorization dependency enforcing allowed roles (§4.2).

    Unprivileged callers receive HTTP 403 Forbidden with standardized error envelope,
    and the violation is persisted to audit_logs without exposing credentials.
    """

    async def role_checker(
        request: Request,
        current_user: AuthenticatedUser = Depends(get_current_user),
        db: AsyncSession = Depends(get_db),
    ) -> AuthenticatedUser:
        if current_user.role not in allowed_roles:
            client_ip = request.client.host if request.client else None
            user_agent = request.headers.get("user-agent")

            repo = AuthRepository(db)
            try:
                await repo.record_audit_log(
                    action="AUTHORIZATION_FAILED",
                    resource_type="API_ENDPOINT",
                    resource_id=request.url.path,
                    user_id=current_user.user_id,
                    organization_id=current_user.organization_id,
                    ip_address=client_ip,
                    user_agent=user_agent,
                    details={
                        "required_roles": list(allowed_roles),
                        "actual_role": current_user.role,
                        "path": request.url.path,
                        "method": request.method,
                    },
                )
                commit_res = db.commit()
                if inspect.isawaitable(commit_res):
                    await commit_res
            except Exception as log_err:
                logger.warning("Failed to persist authorization failure audit log: %s", log_err)

            raise ForbiddenError("Insufficient permissions for this resource.")

        return current_user

    return role_checker


async def get_authenticated_identity(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(oauth2_scheme),
    db: AsyncSession = Depends(get_db),
) -> AuthenticatedIdentity:
    """Authenticate any valid JWT (including ONBOARDING tokens without an active workspace)."""
    if credentials is None:
        auth_header = request.headers.get("Authorization") or request.headers.get("authorization")
        if auth_header:
            raise UnauthorizedError("Invalid authentication credentials.")
        raise UnauthorizedError("Authentication credentials were not provided.")

    if not credentials.credentials:
        raise UnauthorizedError("Authentication credentials were not provided.")

    settings = get_settings()
    secret_key = settings.secret_key
    if not secret_key:
        raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")

    try:
        payload = decode_access_token(credentials.credentials, secret_key)
    except jwt.ExpiredSignatureError:
        raise UnauthorizedError("Access token has expired.")
    except jwt.PyJWTError:
        raise UnauthorizedError("Invalid access token.")

    sub = payload.get("sub")
    raw_org_id = payload.get("org_id")
    role = payload.get("role")
    if not sub or not role:
        raise UnauthorizedError("Token claims are incomplete or invalid.")

    if role == Role.ONBOARDING:
        try:
            user_uuid = uuid.UUID(str(sub))
        except (ValueError, TypeError):
            raise UnauthorizedError("Token identifier claims are malformed.")

        repo = AuthRepository(db)
        user = await repo.get_user_by_id(user_uuid)
        if user is None or not user.is_active:
            raise UnauthorizedError("Account is inactive or disabled.")

        return AuthenticatedIdentity(
            user_id=user.id,
            email=user.email,
            full_name=user.full_name,
            user=user,
            organization_id=None,
            organization=None,
            role=Role.ONBOARDING,
        )

    auth_user = await get_current_user(request=request, credentials=credentials, db=db)
    return AuthenticatedIdentity(
        user_id=auth_user.user_id,
        email=auth_user.email,
        full_name=auth_user.full_name,
        user=auth_user.user,
        organization_id=auth_user.organization_id,
        organization=auth_user.organization,
        role=auth_user.role,
    )


# Role-based dependency shortcuts
require_system_admin = require_roles([Role.SYSTEM_ADMIN])
require_workspace_owner = require_roles([Role.OWNER, Role.SYSTEM_ADMIN])
require_workspace_admin = require_roles([Role.OWNER, Role.ADMIN, Role.SYSTEM_ADMIN])
require_finops_or_admin = require_roles([Role.OWNER, Role.ADMIN, Role.SYSTEM_ADMIN, Role.FINOPS_MANAGER])
require_viewer_or_above = require_roles(
    [Role.OWNER, Role.ADMIN, Role.SYSTEM_ADMIN, Role.FINOPS_MANAGER, Role.VIEWER]
)
