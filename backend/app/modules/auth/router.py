"""FastAPI router endpoints for authentication and login."""

from fastapi import APIRouter, Depends, Header, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import AuthenticatedIdentity, AuthenticatedUser, get_authenticated_identity, get_current_user
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
    CurrentUserResponse,
    LoginRequest,
    LoginResponse,
    LogoutRequest,
    LogoutResponse,
    OrganizationResponse,
    SetPasswordRequest,
    SetPasswordResponse,
    TokenRefreshRequest,
    TokenRefreshResponse,
    UserResponse,
    WorkspaceSummaryResponse,
)
from app.modules.auth.service import AuthService

router = APIRouter()


@router.post(
    "/login",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Authenticate user and issue JWT access token",
    responses={
        200: {"description": "Authentication successful", "model": LoginResponse},
        401: {"description": "Invalid credentials or inactive account"},
        429: {"description": "Too many failed login attempts"},
    },
)
async def login(
    payload: LoginRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Validate user credentials, resolve active tenant membership, and issue HS256 access token."""
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = AuthService(db)
    return await service.login(payload, client_ip=client_ip, user_agent=user_agent)


@router.post(
    "/refresh",
    response_model=TokenRefreshResponse,
    status_code=status.HTTP_200_OK,
    summary="Rotate refresh token and issue new access token (§16 #2)",
    responses={
        200: {"description": "Token rotation successful", "model": TokenRefreshResponse},
        401: {"description": "Invalid, expired, or reused refresh token"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def refresh(
    payload: TokenRefreshRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> TokenRefreshResponse:
    """Rotate access and refresh token pair with automatic family reuse detection."""
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = AuthService(db)
    return await service.refresh_token(payload, client_ip=client_ip, user_agent=user_agent)


@router.post(
    "/logout",
    response_model=LogoutResponse,
    status_code=status.HTTP_200_OK,
    summary="Revoke active refresh session and token family (§16 #3)",
    responses={
        200: {"description": "Session revoked successfully", "model": LogoutResponse},
        401: {"description": "Invalid access token or refresh token"},
    },
)
async def logout(
    payload: LogoutRequest,
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> LogoutResponse:
    """Revoke active refresh token family and log session termination event."""
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = AuthService(db)
    return await service.logout(
        payload, auth_header=authorization, client_ip=client_ip, user_agent=user_agent
    )


@router.get(
    "/me",
    response_model=CurrentUserResponse,
    status_code=status.HTTP_200_OK,
    summary="Fetch caller profile, active workspace, workspaces list, and verified role (§16 #4)",
    responses={
        200: {"description": "Authenticated caller context", "model": CurrentUserResponse},
        401: {"description": "Invalid, expired, or missing credentials"},
    },
)
async def get_me(
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
) -> CurrentUserResponse:
    """Return user profile, active workspace (if any), available workspaces, and verified RBAC role."""
    repo = AuthRepository(db)
    memberships = await repo.get_all_active_memberships_with_orgs(identity.user_id)
    workspaces = [
        WorkspaceSummaryResponse(
            organization=OrganizationResponse.model_validate(org),
            role=m.role,
            is_active=m.is_active,
        )
        for m, org in memberships
    ]

    active_org: OrganizationResponse | None = (
        OrganizationResponse.model_validate(identity.organization)
        if identity.organization is not None
        else None
    )
    active_role = identity.role

    needs_onboarding = active_org is None
    if active_org is not None and not workspaces:
        workspaces = [
            WorkspaceSummaryResponse(
                organization=active_org,
                role=active_role,
                is_active=True,
            )
        ]

    return CurrentUserResponse(
        user=UserResponse.model_validate(identity.user),
        organization=active_org,
        role=active_role,
        needs_onboarding=needs_onboarding,
        workspaces=workspaces,
    )


@router.post(
    "/password",
    response_model=SetPasswordResponse,
    status_code=status.HTTP_200_OK,
    summary="Set or update local password for authenticated user",
    responses={
        200: {"description": "Password updated successfully", "model": SetPasswordResponse},
        401: {"description": "Invalid current password or unauthenticated"},
        422: {"description": "Password does not meet strength requirements"},
    },
)
async def set_password(
    payload: SetPasswordRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> SetPasswordResponse:
    """Allow OAuth-only users to set a local password or existing users to update theirs."""
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = AuthService(db)
    return await service.set_password(
        user_id=current_user.user_id,
        organization_id=current_user.organization_id,
        request=payload,
        client_ip=client_ip,
        user_agent=user_agent,
    )

