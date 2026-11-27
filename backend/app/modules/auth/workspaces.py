"""Workspace, membership, and invitation routes for Individual + Organization multi-tenancy."""

import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import (
    AuthenticatedIdentity,
    AuthenticatedUser,
    Role,
    get_authenticated_identity,
    require_viewer_or_above,
    require_workspace_admin,
)
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.core.security import create_access_token, generate_refresh_token, hash_token
from app.modules.auth.models import (
    Invitation,
    Organization,
    OrganizationMembership,
    Team,
    User,
)
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
    LoginResponse,
    OrganizationResponse,
    UserResponse,
    WorkspaceSummaryResponse,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
INVITABLE_ROLES = {Role.ADMIN, Role.FINOPS_MANAGER, Role.VIEWER}
ASSIGNABLE_MEMBER_ROLES = {Role.OWNER, Role.ADMIN, Role.FINOPS_MANAGER, Role.VIEWER}


class CreatePersonalWorkspaceRequest(BaseModel):
    """Optional customization when creating an INDIVIDUAL personal workspace."""

    name: str | None = Field(default=None, min_length=2, max_length=100)
    default_currency: str = Field(default="USD", min_length=3, max_length=3)


class CreateOrganizationWorkspaceRequest(BaseModel):
    """Payload for creating an ORGANIZATION workspace."""

    name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    default_currency: str = Field(default="USD", min_length=3, max_length=3)


class SwitchWorkspaceRequest(BaseModel):
    """Payload for switching active workspace."""

    organization_id: uuid.UUID


class WorkspaceMemberResponse(BaseModel):
    """Workspace member summary."""

    id: uuid.UUID
    user_id: uuid.UUID
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class UpdateMemberRoleRequest(BaseModel):
    """Payload for updating a workspace member's role."""

    role: str


class CreateInvitationRequest(BaseModel):
    """Payload for inviting a user to an ORGANIZATION workspace."""

    email: str = Field(min_length=3, max_length=255)
    role: str = Field(default=Role.VIEWER)
    expires_in_days: int = Field(default=7, ge=1, le=30)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class InvitationResponse(BaseModel):
    """Organization invitation details."""

    id: uuid.UUID
    organization_id: uuid.UUID
    email: str
    role: str
    status: str
    expires_at: datetime
    created_at: datetime
    invite_token: str | None = None

    model_config = ConfigDict(from_attributes=True)


class PendingInvitationResponse(BaseModel):
    """Pending invitation visible to the invited user."""

    id: uuid.UUID
    organization_id: uuid.UUID
    organization_name: str
    organization_slug: str
    email: str
    role: str
    expires_at: datetime
    created_at: datetime


class AcceptInvitationRequest(BaseModel):
    """Accept an invitation by raw token or pending invitation ID."""

    token: str | None = Field(default=None, min_length=16, max_length=255)
    invitation_id: uuid.UUID | None = None


def _slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    base = base[:75] or "workspace"
    return f"{base}-{secrets.token_hex(4)}"


async def _build_workspace_login_response(
    user: User,
    org: Organization,
    role: str,
    repository: AuthRepository,
    settings: Settings,
) -> LoginResponse:
    """Issue a new workspace-scoped JWT + refresh token and return LoginResponse."""
    secret = settings.secret_key
    if not secret:
        raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")

    expires_minutes = settings.access_token_expire_minutes
    access_token = create_access_token(
        user_id=user.id,
        org_id=org.id,
        role=role,
        secret_key=secret,
        expires_delta=timedelta(minutes=expires_minutes),
    )

    raw_refresh = generate_refresh_token()
    refresh_hash = hash_token(raw_refresh)
    token_family = uuid.uuid4()
    now_utc = datetime.now(timezone.utc)
    refresh_days = getattr(settings, "refresh_token_expire_days", 7)
    if not isinstance(refresh_days, (int, float)):
        refresh_days = 7
    await repository.create_refresh_token(
        user_id=user.id,
        token_hash=refresh_hash,
        token_family=token_family,
        expires_at=now_utc + timedelta(days=refresh_days),
    )

    memberships = await repository.get_all_active_memberships_with_orgs(user.id)
    workspaces = [
        WorkspaceSummaryResponse(
            organization=OrganizationResponse.model_validate(m_org),
            role=m.role,
            is_active=m.is_active,
        )
        for m, m_org in memberships
    ]

    return LoginResponse(
        access_token=access_token,
        refresh_token=raw_refresh,
        token_type="bearer",
        expires_in=expires_minutes * 60,
        user=UserResponse.model_validate(user),
        organization=OrganizationResponse.model_validate(org),
        role=role,
        needs_onboarding=False,
        workspaces=workspaces,
    )


@router.get(
    "",
    response_model=list[WorkspaceSummaryResponse],
    status_code=status.HTTP_200_OK,
    summary="List all active workspaces the caller belongs to",
)
async def list_workspaces(
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceSummaryResponse]:
    """Return every active INDIVIDUAL or ORGANIZATION workspace for the authenticated user."""
    repo = AuthRepository(db)
    memberships = await repo.get_all_active_memberships_with_orgs(identity.user_id)
    return [
        WorkspaceSummaryResponse(
            organization=OrganizationResponse.model_validate(org),
            role=m.role,
            is_active=m.is_active,
        )
        for m, org in memberships
    ]


@router.post(
    "/personal",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a personal INDIVIDUAL workspace and switch into it",
)
async def create_personal_workspace(
    payload: CreatePersonalWorkspaceRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Atomically create a private INDIVIDUAL workspace owned by the caller."""
    repo = AuthRepository(db)
    existing_stmt = select(Organization).where(
        Organization.owner_user_id == identity.user_id,
        Organization.workspace_type == "INDIVIDUAL",
    )
    existing_res = await db.execute(existing_stmt)
    if existing_res.scalars().first() is not None:
        raise ConflictError("You already have a Personal Workspace.")

    ws_name = (payload.name or f"{identity.full_name}'s Workspace").strip()[:100]
    try:
        async with db.begin_nested():
            org = await repo.create_organization(
                name=ws_name,
                slug=_slugify(ws_name),
                workspace_type="INDIVIDUAL",
                owner_user_id=identity.user_id,
                default_currency=payload.default_currency,
                description="Private individual FinOps workspace",
            )
            db.add(Team(organization_id=org.id, name="Personal", cost_center_code="PERSONAL"))
            await repo.create_membership(
                organization_id=org.id,
                user_id=identity.user_id,
                role=Role.OWNER,
            )
            await repo.record_audit_log(
                action="WORKSPACE_CREATED",
                resource_type="WORKSPACE",
                resource_id=str(org.id),
                user_id=identity.user_id,
                organization_id=org.id,
                ip_address=request.client.host if request.client else None,
                user_agent=request.headers.get("user-agent"),
                details={"workspace_type": "INDIVIDUAL", "name": org.name},
            )
    except IntegrityError:
        raise ConflictError("You already have a Personal Workspace.")

    return await _build_workspace_login_response(
        identity.user, org, Role.OWNER, repo, settings
    )


@router.post(
    "/organization",
    response_model=LoginResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an ORGANIZATION workspace and switch into it",
)
async def create_organization_workspace(
    payload: CreateOrganizationWorkspaceRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Atomically create an ORGANIZATION workspace with the caller as OWNER."""
    repo = AuthRepository(db)
    async with db.begin_nested():
        org = await repo.create_organization(
            name=payload.name,
            slug=_slugify(payload.name),
            workspace_type="ORGANIZATION",
            owner_user_id=identity.user_id,
            default_currency=payload.default_currency,
            description=payload.description,
        )
        db.add(Team(organization_id=org.id, name="General", cost_center_code="GENERAL"))
        await repo.create_membership(
            organization_id=org.id,
            user_id=identity.user_id,
            role=Role.OWNER,
        )
        await repo.record_audit_log(
            action="WORKSPACE_CREATED",
            resource_type="WORKSPACE",
            resource_id=str(org.id),
            user_id=identity.user_id,
            organization_id=org.id,
            ip_address=request.client.host if request.client else None,
            user_agent=request.headers.get("user-agent"),
            details={"workspace_type": "ORGANIZATION", "name": org.name},
        )

    return await _build_workspace_login_response(
        identity.user, org, Role.OWNER, repo, settings
    )


@router.post(
    "/switch",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Switch active workspace and issue a newly scoped JWT",
)
async def switch_workspace(
    payload: SwitchWorkspaceRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Switch active workspace after verifying active membership on the backend."""
    repo = AuthRepository(db)
    membership_info = await repo.get_membership_for_user_and_org(
        identity.user_id, payload.organization_id
    )
    if membership_info is None:
        raise ForbiddenError("You do not have active access to this workspace.")

    membership, org = membership_info
    await repo.record_audit_log(
        action="WORKSPACE_SWITCHED",
        resource_type="WORKSPACE",
        resource_id=str(org.id),
        user_id=identity.user_id,
        organization_id=org.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"role": membership.role, "workspace_type": org.workspace_type},
    )

    return await _build_workspace_login_response(
        identity.user, org, membership.role, repo, settings
    )


@router.get(
    "/members",
    response_model=list[WorkspaceMemberResponse],
    status_code=status.HTTP_200_OK,
    summary="List members of the active workspace",
)
async def list_workspace_members(
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[WorkspaceMemberResponse]:
    """Return active members for the caller's active workspace."""
    stmt = (
        select(OrganizationMembership, User)
        .join(User, OrganizationMembership.user_id == User.id)
        .where(
            OrganizationMembership.organization_id == current_user.organization_id,
            OrganizationMembership.is_active.is_(True),
        )
        .order_by(OrganizationMembership.created_at.asc())
    )
    res = await db.execute(stmt)
    return [
        WorkspaceMemberResponse(
            id=m.id,
            user_id=u.id,
            email=u.email,
            full_name=u.full_name,
            role=m.role,
            is_active=m.is_active,
            created_at=m.created_at,
        )
        for m, u in res.all()
    ]


@router.patch(
    "/members/{member_id}/role",
    response_model=WorkspaceMemberResponse,
    status_code=status.HTTP_200_OK,
    summary="Update a member's RBAC role in the active organization workspace",
)
async def update_member_role(
    member_id: uuid.UUID,
    payload: UpdateMemberRoleRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> WorkspaceMemberResponse:
    """Update a workspace member's role (OWNER/ADMIN/SYSTEM_ADMIN only)."""
    if current_user.organization.workspace_type == "INDIVIDUAL":
        raise ValidationError("Individual workspaces only have a single OWNER.")

    target_role = payload.role.strip().upper()
    if target_role not in ASSIGNABLE_MEMBER_ROLES:
        raise ValidationError(
            f"Invalid role '{payload.role}'. Allowed: {', '.join(sorted(ASSIGNABLE_MEMBER_ROLES))}."
        )

    stmt = (
        select(OrganizationMembership, User)
        .join(User, OrganizationMembership.user_id == User.id)
        .where(
            OrganizationMembership.id == member_id,
            OrganizationMembership.organization_id == current_user.organization_id,
            OrganizationMembership.is_active.is_(True),
        )
        .with_for_update()
    )
    res = await db.execute(stmt)
    row = res.first()
    if row is None:
        raise NotFoundError("Workspace member not found.")

    membership, target_user = row[0], row[1]

    if membership.role == Role.OWNER and current_user.role not in (Role.OWNER, Role.SYSTEM_ADMIN):
        raise ForbiddenError("Only a workspace OWNER can modify another OWNER.")
    if target_role == Role.OWNER and current_user.role not in (Role.OWNER, Role.SYSTEM_ADMIN):
        raise ForbiddenError("Only a workspace OWNER can assign the OWNER role.")

    if membership.role == Role.OWNER and target_role != Role.OWNER:
        owner_count_res = await db.execute(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == current_user.organization_id,
                OrganizationMembership.role == Role.OWNER,
                OrganizationMembership.is_active.is_(True),
            )
        )
        if (owner_count_res.scalar() or 0) <= 1:
            raise ValidationError("Cannot demote the last OWNER of a workspace.")

    old_role = membership.role
    membership.role = target_role
    await db.flush()

    repo = AuthRepository(db)
    await repo.record_audit_log(
        action="MEMBER_ROLE_UPDATED",
        resource_type="MEMBERSHIP",
        resource_id=str(membership.id),
        user_id=current_user.user_id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"target_user_id": str(target_user.id), "old_role": old_role, "new_role": target_role},
    )

    return WorkspaceMemberResponse(
        id=membership.id,
        user_id=target_user.id,
        email=target_user.email,
        full_name=target_user.full_name,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
    )


@router.delete(
    "/members/{member_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a member from the active organization workspace",
)
async def remove_workspace_member(
    member_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Deactivate a member from the active workspace (cannot remove last OWNER)."""
    if current_user.organization.workspace_type == "INDIVIDUAL":
        raise ValidationError("Cannot remove the owner of an individual workspace.")

    stmt = (
        select(OrganizationMembership)
        .where(
            OrganizationMembership.id == member_id,
            OrganizationMembership.organization_id == current_user.organization_id,
            OrganizationMembership.is_active.is_(True),
        )
        .with_for_update()
    )
    res = await db.execute(stmt)
    membership = res.scalars().first()
    if membership is None:
        raise NotFoundError("Workspace member not found.")

    if membership.role == Role.OWNER:
        if current_user.role not in (Role.OWNER, Role.SYSTEM_ADMIN):
            raise ForbiddenError("Only a workspace OWNER can remove another OWNER.")
        owner_count_res = await db.execute(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id == current_user.organization_id,
                OrganizationMembership.role == Role.OWNER,
                OrganizationMembership.is_active.is_(True),
            )
        )
        if (owner_count_res.scalar() or 0) <= 1:
            raise ValidationError("Cannot remove the last OWNER of a workspace.")

    membership.is_active = False
    await db.flush()

    repo = AuthRepository(db)
    await repo.record_audit_log(
        action="MEMBER_REMOVED",
        resource_type="MEMBERSHIP",
        resource_id=str(membership.id),
        user_id=current_user.user_id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"target_user_id": str(membership.user_id)},
    )


@router.get(
    "/invitations",
    response_model=list[InvitationResponse],
    status_code=status.HTTP_200_OK,
    summary="List invitations for the active organization workspace",
)
async def list_invitations(
    current_user: AuthenticatedUser = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> list[InvitationResponse]:
    """List invitations created for the active workspace."""
    stmt = (
        select(Invitation)
        .where(Invitation.organization_id == current_user.organization_id)
        .order_by(Invitation.created_at.desc())
    )
    res = await db.execute(stmt)
    return [InvitationResponse.model_validate(inv) for inv in res.scalars().all()]


@router.post(
    "/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a single-use organization invitation",
)
async def create_invitation(
    payload: CreateInvitationRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> InvitationResponse:
    """Create a secure, expiring, single-use invitation for an ORGANIZATION workspace."""
    if current_user.organization.workspace_type != "ORGANIZATION":
        raise ValidationError("Invitations can only be sent from an ORGANIZATION workspace.")

    role = payload.role.strip().upper()
    if role not in INVITABLE_ROLES:
        raise ValidationError(
            f"Invalid invitation role '{payload.role}'. Allowed: {', '.join(sorted(INVITABLE_ROLES))}."
        )

    # Check if user is already an active member of this workspace
    existing_member_stmt = (
        select(OrganizationMembership)
        .join(User, OrganizationMembership.user_id == User.id)
        .where(
            OrganizationMembership.organization_id == current_user.organization_id,
            OrganizationMembership.is_active.is_(True),
            func.lower(User.email) == payload.email,
        )
    )
    if (await db.execute(existing_member_stmt)).scalars().first() is not None:
        raise ConflictError("This user is already an active member of this organization.")

    raw_token = secrets.token_urlsafe(32)
    token_hash = hash_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(days=payload.expires_in_days)

    invitation = Invitation(
        organization_id=current_user.organization_id,
        invited_by_user_id=current_user.user_id,
        email=payload.email,
        role=role,
        token_hash=token_hash,
        status="PENDING",
        expires_at=expires_at,
    )
    db.add(invitation)
    await db.flush()

    repo = AuthRepository(db)
    await repo.record_audit_log(
        action="INVITATION_CREATED",
        resource_type="INVITATION",
        resource_id=str(invitation.id),
        user_id=current_user.user_id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"invited_email": payload.email, "role": role},
    )

    resp = InvitationResponse.model_validate(invitation)
    resp.invite_token = raw_token
    return resp


@router.delete(
    "/invitations/{invitation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Revoke a pending organization invitation",
)
async def revoke_invitation(
    invitation_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_workspace_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Revoke a pending invitation scoped to the active organization."""
    stmt = (
        select(Invitation)
        .where(
            Invitation.id == invitation_id,
            Invitation.organization_id == current_user.organization_id,
        )
        .with_for_update()
    )
    invitation = (await db.execute(stmt)).scalars().first()
    if invitation is None:
        raise NotFoundError("Invitation not found.")
    if invitation.status == "PENDING":
        invitation.status = "REVOKED"
        await db.flush()


@router.get(
    "/invitations/pending",
    response_model=list[PendingInvitationResponse],
    status_code=status.HTTP_200_OK,
    summary="List pending invitations matching the authenticated user's email",
)
async def list_pending_invitations(
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
) -> list[PendingInvitationResponse]:
    """Return active, unexpired invitations addressed to the caller's verified email."""
    now_utc = datetime.now(timezone.utc)
    stmt = (
        select(Invitation, Organization)
        .join(Organization, Invitation.organization_id == Organization.id)
        .where(
            func.lower(Invitation.email) == identity.email.strip().lower(),
            Invitation.status == "PENDING",
            Invitation.expires_at > now_utc,
            Organization.is_active.is_(True),
        )
        .order_by(Invitation.created_at.desc())
    )
    res = await db.execute(stmt)
    return [
        PendingInvitationResponse(
            id=inv.id,
            organization_id=org.id,
            organization_name=org.name,
            organization_slug=org.slug,
            email=inv.email,
            role=inv.role,
            expires_at=inv.expires_at,
            created_at=inv.created_at,
        )
        for inv, org in res.all()
    ]


@router.post(
    "/invitations/accept",
    response_model=LoginResponse,
    status_code=status.HTTP_200_OK,
    summary="Accept an organization invitation (single-use, email-matched, expiry-checked)",
)
async def accept_invitation(
    payload: AcceptInvitationRequest,
    request: Request,
    identity: AuthenticatedIdentity = Depends(get_authenticated_identity),
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LoginResponse:
    """Accept a pending organization invitation and switch into that workspace."""
    if not payload.token and not payload.invitation_id:
        raise ValidationError("Provide either an invitation token or invitation_id.")

    stmt = select(Invitation)
    if payload.token:
        stmt = stmt.where(Invitation.token_hash == hash_token(payload.token.strip()))
    else:
        stmt = stmt.where(Invitation.id == payload.invitation_id)
    stmt = stmt.with_for_update()

    invitation = (await db.execute(stmt)).scalars().first()
    if invitation is None:
        raise NotFoundError("Invitation not found.")

    if invitation.email.strip().lower() != identity.email.strip().lower():
        raise ForbiddenError("This invitation was issued for a different email address.")

    if invitation.status != "PENDING":
        raise ConflictError(f"Invitation is no longer valid (status: {invitation.status}).")

    now_utc = datetime.now(timezone.utc)
    if invitation.expires_at <= now_utc:
        invitation.status = "EXPIRED"
        await db.flush()
        raise ValidationError("This invitation has expired.")

    org = (
        await db.execute(
            select(Organization).where(
                Organization.id == invitation.organization_id,
                Organization.is_active.is_(True),
            )
        )
    ).scalars().first()
    if org is None or org.workspace_type != "ORGANIZATION":
        raise NotFoundError("Target organization workspace is inactive or unavailable.")

    repo = AuthRepository(db)
    existing_membership = (
        await db.execute(
            select(OrganizationMembership).where(
                OrganizationMembership.organization_id == org.id,
                OrganizationMembership.user_id == identity.user_id,
            )
        )
    ).scalars().first()

    if existing_membership is not None:
        existing_membership.is_active = True
        existing_membership.role = invitation.role
    else:
        await repo.create_membership(
            organization_id=org.id,
            user_id=identity.user_id,
            role=invitation.role,
        )

    invitation.status = "ACCEPTED"
    invitation.accepted_at = now_utc
    invitation.accepted_by_user_id = identity.user_id
    await db.flush()

    await repo.record_audit_log(
        action="INVITATION_ACCEPTED",
        resource_type="INVITATION",
        resource_id=str(invitation.id),
        user_id=identity.user_id,
        organization_id=org.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={"role": invitation.role},
    )

    return await _build_workspace_login_response(
        identity.user, org, invitation.role, repo, settings
    )
