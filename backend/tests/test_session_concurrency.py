"""Live PostgreSQL concurrency test proving refresh token race conditions are prevented."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.core.security import generate_refresh_token, hash_password, hash_token
from app.modules.auth.models import RefreshToken
from app.modules.auth.schemas import TokenRefreshRequest
from app.modules.auth.service import AuthService


@pytest.mark.asyncio
async def test_concurrent_refresh_requests_prevent_double_rotation() -> None:
    """Verify concurrent refresh requests with the same token cannot both succeed.

    Row-level locking (SELECT ... FOR UPDATE) ensures serial execution:
    one request rotates the token, and the competing request unblocks,
    detects token reuse, and revokes the entire token family.
    """
    settings = get_settings()
    local_engine = create_async_engine(settings.database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(local_engine, class_=AsyncSession, expire_on_commit=False)

    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    token_family = uuid.uuid4()
    synthetic_email = f"synth_concurrency_{uuid.uuid4().hex[:8]}@test.local"
    raw_token = generate_refresh_token()
    token_hash = hash_token(raw_token)
    expires_at = datetime.now(timezone.utc) + timedelta(days=7)

    # 1. Seed test user, org, membership, and initial refresh token in live PostgreSQL
    async with session_factory() as session:
        await session.execute(
            text(
                "INSERT INTO organizations (id, name, slug, default_currency, is_active) "
                "VALUES (:id, :name, :slug, 'USD', TRUE)"
            ),
            {"id": org_id, "name": "Concurrency Test Org", "slug": f"synth-org-{uuid.uuid4().hex[:8]}"},
        )
        await session.execute(
            text(
                "INSERT INTO users (id, email, hashed_password, full_name, is_active) "
                "VALUES (:id, :email, :pwd, 'Concurrency User', TRUE)"
            ),
            {"id": user_id, "email": synthetic_email, "pwd": hash_password("ValidPassword123!")},
        )
        await session.execute(
            text(
                "INSERT INTO organization_memberships (id, organization_id, user_id, role) "
                "VALUES (:id, :org_id, :user_id, 'SYSTEM_ADMIN')"
            ),
            {"id": uuid.uuid4(), "org_id": org_id, "user_id": user_id},
        )
        await session.execute(
            text(
                "INSERT INTO refresh_tokens (id, user_id, token_hash, token_family, is_revoked, expires_at) "
                "VALUES (:id, :user_id, :token_hash, :token_family, FALSE, :expires_at)"
            ),
            {
                "id": uuid.uuid4(),
                "user_id": user_id,
                "token_hash": token_hash,
                "token_family": token_family,
                "expires_at": expires_at,
            },
        )
        await session.commit()

    try:
        # 2. Concurrently execute two simultaneous refresh requests using separate sessions
        async def perform_refresh(client_label: str):
            async with session_factory() as session:
                service = AuthService(session)
                req = TokenRefreshRequest(refresh_token=raw_token)
                res = await service.refresh_token(req, client_ip="127.0.0.1", user_agent=client_label)
                await session.commit()
                return res

        # Launch concurrent tasks
        results = await asyncio.gather(
            perform_refresh("Client-A"),
            perform_refresh("Client-B"),
            return_exceptions=True,
        )

        successes = [r for r in results if not isinstance(r, Exception)]
        failures = [r for r in results if isinstance(r, Exception)]

        # Exactly ONE request succeeded, and exactly ONE failed with UnauthorizedError
        assert len(successes) == 1, f"Expected 1 success, got {len(successes)}"
        assert len(failures) == 1, f"Expected 1 failure, got {len(failures)}"
        assert isinstance(failures[0], UnauthorizedError)

        # 3. Verify in PostgreSQL that token reuse was detected and all family tokens were revoked
        async with session_factory() as session:
            family_tokens = (
                await session.execute(
                    select(RefreshToken).where(RefreshToken.token_family == token_family)
                )
            ).scalars().all()

            # There should be 2 tokens (original token + rotated child token from winning request)
            assert len(family_tokens) == 2
            # ALL tokens in the family must now be revoked (is_revoked = True) due to reuse detection
            assert all(t.is_revoked for t in family_tokens), "All tokens in family must be revoked on reuse"

    finally:
        # Cleanup synthetic test fixtures
        async with session_factory() as session:
            await session.execute(text("DELETE FROM refresh_tokens WHERE user_id = :uid"), {"uid": user_id})
            await session.execute(text("DELETE FROM organization_memberships WHERE user_id = :uid"), {"uid": user_id})
            await session.execute(text("UPDATE users SET is_active = FALSE WHERE id = :uid"), {"uid": user_id})
            await session.execute(text("UPDATE organizations SET is_active = FALSE WHERE id = :oid"), {"oid": org_id})
            await session.commit()
        await local_engine.dispose()
