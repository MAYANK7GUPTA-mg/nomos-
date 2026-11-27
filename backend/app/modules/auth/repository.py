"""Authentication database repository utilizing parameterized SQLAlchemy 2.0 queries."""

import inspect
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import (
    AuditLog,
    Invitation,
    Organization,
    OrganizationMembership,
    RefreshToken,
    User,
)
from app.modules.base import BaseRepository


class AuthRepository(BaseRepository[User]):
    """Repository handling user lookup, tenant membership resolution, and audit logging."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_user_by_email(self, email: str) -> User | None:
        """Find user by email address using parameterized case-insensitive query."""
        stmt = select(User).where(func.lower(User.email) == email.lower().strip())
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_user_by_id(self, user_id: uuid.UUID) -> User | None:
        """Find user by UUID primary key."""
        stmt = select(User).where(User.id == user_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_active_membership_with_org(
        self, user_id: uuid.UUID
    ) -> tuple[OrganizationMembership, Organization] | None:
        """Resolve active organization membership and organization details for user."""
        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, OrganizationMembership.organization_id == Organization.id)
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.is_active.is_(True),
                Organization.is_active.is_(True),
            )
            .order_by(OrganizationMembership.created_at.asc())
        )
        result = await self.session.execute(stmt)
        row = result.first()
        if row:
            return row[0], row[1]
        return None

    async def get_all_active_memberships_with_orgs(
        self, user_id: uuid.UUID
    ) -> list[tuple[OrganizationMembership, Organization]]:
        """List all active workspace memberships for a user."""
        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, OrganizationMembership.organization_id == Organization.id)
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.is_active.is_(True),
                Organization.is_active.is_(True),
            )
            .order_by(OrganizationMembership.created_at.asc())
        )
        result = await self.session.execute(stmt)
        return [(row[0], row[1]) for row in result.all()]

    async def get_membership_for_user_and_org(
        self, user_id: uuid.UUID, organization_id: uuid.UUID
    ) -> tuple[OrganizationMembership, Organization] | None:
        """Resolve a user's active membership in a specific workspace."""
        stmt = (
            select(OrganizationMembership, Organization)
            .join(Organization, OrganizationMembership.organization_id == Organization.id)
            .where(
                OrganizationMembership.user_id == user_id,
                OrganizationMembership.organization_id == organization_id,
                OrganizationMembership.is_active.is_(True),
                Organization.is_active.is_(True),
            )
        )
        result = await self.session.execute(stmt)
        row = result.first()
        if row:
            return row[0], row[1]
        return None

    async def create_user(
        self,
        email: str,
        full_name: str,
        hashed_password: str | None = None,
        oauth_provider: str | None = None,
    ) -> User:
        """Create and flush a new active user record."""
        user = User(
            email=email.strip().lower(),
            full_name=full_name.strip() or email.split("@")[0],
            hashed_password=hashed_password,
            oauth_provider=oauth_provider,
            is_active=True,
        )
        add_res = self.session.add(user)
        if inspect.isawaitable(add_res):
            await add_res
        await self.session.flush()
        return user

    async def create_organization(
        self,
        name: str,
        slug: str,
        workspace_type: str,
        owner_user_id: uuid.UUID,
        default_currency: str = "USD",
        description: str | None = None,
    ) -> Organization:
        """Create and flush a new INDIVIDUAL or ORGANIZATION workspace."""
        org = Organization(
            name=name.strip(),
            slug=slug.strip().lower(),
            workspace_type=workspace_type,
            owner_user_id=owner_user_id,
            default_currency=default_currency.upper(),
            description=description.strip() if description else None,
            is_active=True,
        )
        add_res = self.session.add(org)
        if inspect.isawaitable(add_res):
            await add_res
        await self.session.flush()
        return org

    async def create_membership(
        self,
        organization_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
    ) -> OrganizationMembership:
        """Create and flush a new workspace membership."""
        membership = OrganizationMembership(
            organization_id=organization_id,
            user_id=user_id,
            role=role,
            is_active=True,
        )
        add_res = self.session.add(membership)
        if inspect.isawaitable(add_res):
            await add_res
        await self.session.flush()
        return membership

    async def record_audit_log(
        self,
        action: str,
        resource_type: str,
        user_id: uuid.UUID | None,
        organization_id: uuid.UUID | None,
        resource_id: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        """Insert an immutable audit log record without exposing credentials."""
        log_entry = AuditLog(
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            user_id=user_id,
            organization_id=organization_id,
            ip_address=ip_address,
            user_agent=user_agent,
            details_json=details,
        )
        add_res = self.session.add(log_entry)
        if inspect.isawaitable(add_res):
            await add_res
        await self.session.flush()
        return log_entry

    async def create_refresh_token(
        self,
        user_id: uuid.UUID,
        token_hash: str,
        token_family: uuid.UUID,
        expires_at: datetime,
    ) -> RefreshToken:
        """Create and persist a new refresh token entity."""
        token = RefreshToken(
            user_id=user_id,
            token_hash=token_hash,
            token_family=token_family,
            expires_at=expires_at,
            is_revoked=False,
        )
        add_result = self.session.add(token)
        if inspect.isawaitable(add_result):
            await add_result
        await self.session.flush()
        return token

    async def get_refresh_token_by_hash(
        self, token_hash: str, for_update: bool = False
    ) -> RefreshToken | None:
        """Retrieve refresh token by SHA-256 hash, optionally acquiring an exclusive row lock."""
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        if for_update:
            stmt = stmt.with_for_update()
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def revoke_token(self, token_id: uuid.UUID) -> None:
        """Mark a specific refresh token as revoked."""
        stmt = update(RefreshToken).where(RefreshToken.id == token_id).values(is_revoked=True)
        await self.session.execute(stmt)

    async def revoke_token_family(self, token_family: uuid.UUID) -> int:
        """Revoke all refresh tokens in a family upon reuse detection or session logout."""
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.token_family == token_family, RefreshToken.is_revoked.is_(False))
            .values(is_revoked=True)
        )
        result = await self.session.execute(stmt)
        return result.rowcount

    async def revoke_all_user_tokens(self, user_id: uuid.UUID) -> int:
        """Revoke all active refresh tokens belonging to a user."""
        stmt = (
            update(RefreshToken)
            .where(RefreshToken.user_id == user_id, RefreshToken.is_revoked.is_(False))
            .values(is_revoked=True)
        )
        result = await self.session.execute(stmt)
        return result.rowcount
