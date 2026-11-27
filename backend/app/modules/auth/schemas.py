"""Pydantic schemas for authentication requests, user profiles, and login tokens."""

import re
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class LoginRequest(BaseModel):
    """Payload for user login authentication."""

    email: str = Field(min_length=3, max_length=255, description="User registered email address")
    password: str = Field(min_length=1, max_length=255, description="Plaintext account password")

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, value: str) -> str:
        """Validate and lowercase email format."""
        cleaned = value.strip().lower()
        if not EMAIL_REGEX.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned


class UserResponse(BaseModel):
    """Public user identity profile (passwords and internal hashes omitted)."""

    id: uuid.UUID
    email: str
    full_name: str
    is_active: bool
    has_password: bool = True
    oauth_provider: str | None = None

    model_config = ConfigDict(from_attributes=True)


class OrganizationResponse(BaseModel):
    """Active tenant workspace/organization profile."""

    id: uuid.UUID
    name: str
    slug: str
    default_currency: str
    workspace_type: str = "ORGANIZATION"
    description: str | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_validator("workspace_type", mode="before")
    @classmethod
    def default_workspace_type(cls, value: str | None) -> str:
        """Ensure in-memory ORM instances without flushed defaults serialize cleanly."""
        return value or "ORGANIZATION"


class WorkspaceSummaryResponse(BaseModel):
    """Workspace membership summary for workspace switcher."""

    organization: OrganizationResponse
    role: str
    is_active: bool = True


class LoginResponse(BaseModel):
    """Successful authentication response matching System Design §16 (#1)."""

    access_token: str = Field(description="Short-lived HS256 JWT access token")
    refresh_token: str | None = Field(default=None, description="Cryptographically secure refresh token")
    token_type: str = Field(default="bearer", description="OAuth2 token type")
    expires_in: int = Field(description="Token validity period in seconds")
    user: UserResponse = Field(description="Authenticated user identity details")
    organization: OrganizationResponse | None = Field(default=None, description="Resolved active workspace")
    role: str = Field(description="Resolved RBAC role")
    needs_onboarding: bool = Field(default=False, description="True when user has no workspace yet")
    workspaces: list[WorkspaceSummaryResponse] = Field(default_factory=list)


class TokenRefreshRequest(BaseModel):
    """Payload for rotating refresh token pair (§16 #2)."""

    refresh_token: str = Field(min_length=16, max_length=255, description="High-entropy refresh token")


class TokenRefreshResponse(BaseModel):
    """Response returned upon successful token rotation (§16 #2)."""

    access_token: str = Field(description="Newly issued short-lived HS256 JWT access token")
    refresh_token: str = Field(description="Newly rotated high-entropy refresh token")
    token_type: str = Field(default="bearer", description="OAuth2 token type")
    expires_in: int = Field(description="Token validity period in seconds")


class LogoutRequest(BaseModel):
    """Payload for revoking active refresh session (§16 #3)."""

    refresh_token: str = Field(min_length=16, max_length=255, description="Refresh token to revoke")


class LogoutResponse(BaseModel):
    """Response returned upon session revocation (§16 #3)."""

    message: str = Field(default="Logged out successfully.", description="Logout status message")


class CurrentUserResponse(BaseModel):
    """Authenticated caller profile with active tenant, workspaces, and role details."""

    user: UserResponse = Field(description="Authenticated user identity details")
    organization: OrganizationResponse | None = Field(default=None, description="Resolved active workspace")
    role: str = Field(description="Resolved RBAC role")
    needs_onboarding: bool = Field(default=False)
    workspaces: list[WorkspaceSummaryResponse] = Field(default_factory=list)


class SetPasswordRequest(BaseModel):
    """Payload for setting or updating a local account password (hybrid OAuth + password login)."""

    current_password: str | None = Field(
        default=None,
        max_length=255,
        description="Existing password (required when user already has a password configured)",
    )
    new_password: str = Field(
        min_length=12,
        max_length=255,
        description="New password (min 12 chars, uppercase, lowercase, digit or symbol)",
    )


class SetPasswordResponse(BaseModel):
    """Response returned after successfully setting or updating password."""

    message: str = Field(default="Password updated successfully.")
    has_password: bool = Field(default=True)

