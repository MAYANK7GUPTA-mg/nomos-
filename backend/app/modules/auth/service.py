"""Authentication domain service implementing secure login, rate limiting, and token creation."""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError, ValidationError
from app.core.rate_limit import auth_rate_limiter
from app.core.security import (
    create_access_token,
    decode_access_token,
    dummy_verify_password,
    generate_refresh_token,
    hash_password,
    hash_token,
    validate_password_strength,
    verify_password,
)
from app.modules.auth.repository import AuthRepository
from app.modules.auth.schemas import (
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
)
from app.modules.base import BaseService


class AuthService(BaseService):
    """Orchestrates credential verification, tenant membership resolution, and JWT issuance."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)
        self.repository = AuthRepository(session)
        self.settings = get_settings()

    async def login(
        self,
        request: LoginRequest,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> LoginResponse:
        """Authenticate user credentials and issue short-lived HS256 access token."""
        # 1. Enforce login rate limiting (5 attempts per minute per IP/email window, §18.2)
        rate_key = f"{client_ip or 'unknown'}:{request.email.lower().strip()}"
        auth_rate_limiter.check(rate_key)

        # 2. Look up user by email address
        user = await self.repository.get_user_by_email(request.email)

        # 3. If user does not exist, run dummy verification to prevent timing side-channels
        if user is None:
            dummy_verify_password(request.password)
            await self.repository.record_audit_log(
                action="USER_LOGIN_FAILED",
                resource_type="AUTHENTICATION",
                user_id=None,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"email": request.email, "reason": "invalid_credentials"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid email or password.")

        # 4. Verify password hash using constant-time Argon2id comparison
        if user.hashed_password is None:
            # OAuth-only user — cannot log in with password
            dummy_verify_password(request.password)
            await self.repository.record_audit_log(
                action="USER_LOGIN_FAILED",
                resource_type="AUTHENTICATION",
                user_id=None,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"email": user.email, "reason": "oauth_only_account"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid email or password.")

        is_password_valid = verify_password(request.password, user.hashed_password)
        if not is_password_valid:
            await self.repository.record_audit_log(
                action="USER_LOGIN_FAILED",
                resource_type="AUTHENTICATION",
                user_id=None,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"email": user.email, "reason": "invalid_credentials"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid email or password.")

        # 5. Check if user account is active
        if not user.is_active:
            await self.repository.record_audit_log(
                action="USER_LOGIN_FAILED",
                resource_type="AUTHENTICATION",
                user_id=None,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"email": user.email, "reason": "account_inactive"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid email or password.")

        # 6. Resolve active organization membership and role
        membership_info = await self.repository.get_active_membership_with_org(user.id)
        if membership_info is None:
            await self.repository.record_audit_log(
                action="USER_LOGIN_FAILED",
                resource_type="AUTHENTICATION",
                user_id=None,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"email": user.email, "reason": "no_active_membership"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid email or password.")

        membership, org = membership_info

        # 7. Check that cryptographic secret is configured for JWT signing
        secret = self.settings.secret_key
        if not secret:
            raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")

        # 8. Reset rate limiter upon successful authentication
        auth_rate_limiter.reset(rate_key)

        # 9. Generate HS256 JWT access token matching System Design §17.2
        expires_minutes = self.settings.access_token_expire_minutes
        access_token = create_access_token(
            user_id=user.id,
            org_id=org.id,
            role=membership.role,
            secret_key=secret,
            expires_delta=timedelta(minutes=expires_minutes),
        )

        # 10. Generate high-entropy refresh token & store its SHA-256 hash (§17.2)
        raw_refresh_token = generate_refresh_token()
        refresh_hash = hash_token(raw_refresh_token)
        token_family = uuid.uuid4()
        now_utc = datetime.now(timezone.utc)
        refresh_days = getattr(self.settings, "refresh_token_expire_days", 7)
        if not isinstance(refresh_days, (int, float)):
            refresh_days = 7
        refresh_expires = now_utc + timedelta(days=refresh_days)
        await self.repository.create_refresh_token(
            user_id=user.id,
            token_hash=refresh_hash,
            token_family=token_family,
            expires_at=refresh_expires,
        )

        # 11. Record login success audit log
        await self.repository.record_audit_log(
            action="USER_LOGIN_SUCCESS",
            resource_type="AUTHENTICATION",
            user_id=user.id,
            organization_id=org.id,
            ip_address=client_ip,
            user_agent=user_agent,
            details={"email": user.email, "role": membership.role},
        )

        return LoginResponse(
            access_token=access_token,
            refresh_token=raw_refresh_token,
            token_type="bearer",
            expires_in=expires_minutes * 60,
            user=UserResponse.model_validate(user),
            organization=OrganizationResponse.model_validate(org),
            role=membership.role,
        )

    async def refresh_token(
        self,
        request: TokenRefreshRequest,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> TokenRefreshResponse:
        """Rotate access and refresh token pair with reuse detection and family revocation (§17.2)."""
        # 1. Enforce rate limiting on refresh attempts
        rate_key = f"{client_ip or 'unknown'}:refresh"
        auth_rate_limiter.check(rate_key)

        # 2. Hash incoming plaintext refresh token
        raw_token = request.refresh_token.strip()
        token_hash = hash_token(raw_token)

        # 3. Query token row under exclusive row-level lock (SELECT ... FOR UPDATE)
        token = await self.repository.get_refresh_token_by_hash(token_hash, for_update=True)

        # 4. Unknown token
        if token is None:
            await self.repository.record_audit_log(
                action="TOKEN_REFRESH_FAILED",
                resource_type="SESSION",
                user_id=None,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"reason": "token_not_found"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid or expired refresh token.")

        # 5. Token reuse detection (replay attack): already revoked token presented
        if token.is_revoked:
            revoked_count = await self.repository.revoke_token_family(token.token_family)
            membership_info = await self.repository.get_active_membership_with_org(token.user_id)
            org_id = membership_info[1].id if membership_info else None

            await self.repository.record_audit_log(
                action="TOKEN_REUSE_DETECTED",
                resource_type="SESSION",
                resource_id=str(token.id),
                user_id=token.user_id,
                organization_id=org_id,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"token_family": str(token.token_family), "revoked_tokens": revoked_count},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid or revoked refresh token.")

        # 6. Expiry check
        now_utc = datetime.now(timezone.utc)
        if token.expires_at <= now_utc:
            token.is_revoked = True
            await self.repository.record_audit_log(
                action="TOKEN_REFRESH_FAILED",
                resource_type="SESSION",
                resource_id=str(token.id),
                user_id=token.user_id,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"token_family": str(token.token_family), "reason": "token_expired"},
            )
            await self.session.commit()
            raise UnauthorizedError("Refresh token has expired.")

        # 7. Check user status
        user = await self.repository.get_user_by_id(token.user_id)
        if user is None or not user.is_active:
            await self.repository.revoke_token_family(token.token_family)
            await self.repository.record_audit_log(
                action="TOKEN_REFRESH_FAILED",
                resource_type="SESSION",
                resource_id=str(token.id),
                user_id=token.user_id,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"token_family": str(token.token_family), "reason": "user_inactive"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid or expired refresh token.")

        # 8. Check active organization membership
        membership_info = await self.repository.get_active_membership_with_org(user.id)
        if membership_info is None:
            await self.repository.revoke_token_family(token.token_family)
            await self.repository.record_audit_log(
                action="TOKEN_REFRESH_FAILED",
                resource_type="SESSION",
                resource_id=str(token.id),
                user_id=user.id,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"token_family": str(token.token_family), "reason": "no_active_membership"},
            )
            await self.session.commit()
            raise UnauthorizedError("Invalid or expired refresh token.")

        membership, org = membership_info

        secret = self.settings.secret_key
        if not secret:
            raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")

        # 9. Perform Rotation:
        # A) Invalidate the presented token
        token.is_revoked = True

        # B) Generate child token in the same token_family
        new_raw_token = generate_refresh_token()
        new_token_hash = hash_token(new_raw_token)
        refresh_days = getattr(self.settings, "refresh_token_expire_days", 7)
        if not isinstance(refresh_days, (int, float)):
            refresh_days = 7
        new_expires = now_utc + timedelta(days=refresh_days)
        new_token_obj = await self.repository.create_refresh_token(
            user_id=user.id,
            token_hash=new_token_hash,
            token_family=token.token_family,
            expires_at=new_expires,
        )

        # C) Issue new short-lived HS256 JWT access token
        access_token = create_access_token(
            user_id=user.id,
            org_id=org.id,
            role=membership.role,
            secret_key=secret,
            expires_delta=timedelta(minutes=self.settings.access_token_expire_minutes),
        )

        # D) Record rotation success audit log
        await self.repository.record_audit_log(
            action="TOKEN_REFRESH_SUCCESS",
            resource_type="SESSION",
            resource_id=str(new_token_obj.id),
            user_id=user.id,
            organization_id=org.id,
            ip_address=client_ip,
            user_agent=user_agent,
            details={"token_family": str(token.token_family)},
        )

        return TokenRefreshResponse(
            access_token=access_token,
            refresh_token=new_raw_token,
            token_type="bearer",
            expires_in=self.settings.access_token_expire_minutes * 60,
        )

    async def logout(
        self,
        request: LogoutRequest,
        auth_header: str | None = None,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> LogoutResponse:
        """Revoke active refresh session and associated token family (§17.2)."""
        # If access token provided in Authorization header, validate it
        if auth_header:
            if not auth_header.startswith("Bearer "):
                raise UnauthorizedError("Invalid access token.")
            token_str = auth_header[7:].strip()
            secret = self.settings.secret_key
            if not secret:
                raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")
            try:
                decode_access_token(token_str, secret)
            except Exception:
                raise UnauthorizedError("Invalid access token.")

        raw_token = request.refresh_token.strip()
        token_hash = hash_token(raw_token)

        token = await self.repository.get_refresh_token_by_hash(token_hash, for_update=True)
        if token is None:
            raise UnauthorizedError("Invalid or expired refresh token.")

        # Invalidate token and entire token family
        token.is_revoked = True
        await self.repository.revoke_token_family(token.token_family)

        membership_info = await self.repository.get_active_membership_with_org(token.user_id)
        org_id = membership_info[1].id if membership_info else None

        await self.repository.record_audit_log(
            action="USER_LOGOUT",
            resource_type="SESSION",
            resource_id=str(token.id),
            user_id=token.user_id,
            organization_id=org_id,
            ip_address=client_ip,
            user_agent=user_agent,
            details={"token_family": str(token.token_family)},
        )

        return LogoutResponse(message="Logged out successfully.")

    async def set_password(
        self,
        user_id: uuid.UUID,
        organization_id: uuid.UUID,
        request: SetPasswordRequest,
        client_ip: str | None = None,
        user_agent: str | None = None,
    ) -> SetPasswordResponse:
        """Set a local password for an OAuth-only user or update an existing user's password."""
        user = await self.repository.get_user_by_id(user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("Account is inactive or not found.")

        had_password = user.hashed_password is not None
        if had_password:
            if not request.current_password or not verify_password(
                request.current_password, user.hashed_password  # type: ignore[arg-type]
            ):
                raise UnauthorizedError("Current password is incorrect.")

        if not validate_password_strength(request.new_password):
            raise ValidationError(
                "Password must be at least 12 characters and include uppercase, lowercase, and a digit or symbol.",
                details=[{"field": "new_password", "issue": "Does not meet password complexity requirements."}],
            )

        user.hashed_password = hash_password(request.new_password)
        await self.session.flush()

        await self.repository.record_audit_log(
            action="USER_PASSWORD_UPDATED",
            resource_type="AUTHENTICATION",
            resource_id=str(user.id),
            user_id=user.id,
            organization_id=organization_id,
            ip_address=client_ip,
            user_agent=user_agent,
            details={"mode": "change" if had_password else "initial_set"},
        )

        return SetPasswordResponse(message="Password updated successfully.", has_password=True)
