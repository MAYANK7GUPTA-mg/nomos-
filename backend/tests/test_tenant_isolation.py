"""Tests for multi-tenant isolation, IDOR prevention, and BaseRepository helpers (§18.1)."""

import uuid
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy import BigInteger, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.dependencies import Role
from app.core.exceptions import ForbiddenError
from app.core.security import create_access_token
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, Team, User
from app.modules.base import BaseRepository

# Known seeded database identifiers from 001_demo_data.sql
ORG_PRIMARY_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
ORG_SECONDARY_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")

USER_PRIMARY_ADMIN_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000001")
USER_PRIMARY_MANAGER_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000002")
USER_PRIMARY_VIEWER_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000003")
USER_SECONDARY_ADMIN_ID = uuid.UUID("bbbbbbbb-2222-0000-0000-000000000001")

TEAM_PRIMARY_ENG_ID = uuid.UUID("00000005-1111-0000-0000-000000000001")
TEAM_PRIMARY_DATA_ID = uuid.UUID("00000005-1111-0000-0000-000000000002")
TEAM_SECONDARY_OPS_ID = uuid.UUID("00000005-2222-0000-0000-000000000001")


class NonTenantDummyModel(Base):
    """Dummy model lacking an organization_id column for unit testing."""

    __tablename__ = "test_non_tenant_dummy"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


@pytest.fixture(autouse=True)
async def setup_live_db_nullpool():
    """Ensure each async test function gets a dedicated NullPool engine to prevent event loop collision."""
    settings = get_settings()
    if not settings.effective_database_url:
        yield
        return

    test_engine = create_async_engine(settings.effective_database_url, poolclass=NullPool)
    test_sessionmaker = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db():
        async with test_sessionmaker() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        await test_engine.dispose()


def _make_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> str:
    """Helper to mint test access tokens using effective application secret key."""
    return create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=get_settings().secret_key,
    )


# ---------------------------------------------------------------------------
# 1. BaseRepository Unit Tests
# ---------------------------------------------------------------------------


def test_base_repository_scope_query_filters_by_org() -> None:
    """Verify BaseRepository.scope_query appends organization_id condition."""
    repo = BaseRepository[Team](AsyncMock())
    org_id = uuid.uuid4()
    stmt = repo.scope_query(select(Team), Team, org_id)

    compiled = str(stmt.compile())
    assert "teams.organization_id =" in compiled


def test_base_repository_scope_query_rejects_unscoped_model() -> None:
    """Verify BaseRepository.scope_query raises ValueError when model has no organization_id."""
    repo = BaseRepository[NonTenantDummyModel](AsyncMock())
    with pytest.raises(ValueError, match="does not contain an organization_id"):
        repo.scope_query(select(NonTenantDummyModel), NonTenantDummyModel, uuid.uuid4())


async def test_base_repository_get_by_id_scoped_filters_strictly() -> None:
    """Verify get_by_id_scoped executes query with both ID and organization_id."""
    session = AsyncMock()
    mock_result = MagicMock()
    mock_result.scalars.return_value.first.return_value = None
    session.execute.return_value = mock_result

    repo = BaseRepository[Team](session)
    team_id = uuid.uuid4()
    org_id = uuid.uuid4()

    result = await repo.get_by_id_scoped(Team, team_id, org_id)
    assert result is None
    session.execute.assert_awaited_once()

    call_stmt = session.execute.call_args[0][0]
    compiled_stmt = str(call_stmt.compile())
    assert "teams.id =" in compiled_stmt
    assert "teams.organization_id =" in compiled_stmt


def test_base_repository_verify_tenant_ownership_enforcement() -> None:
    """Verify verify_tenant_ownership succeeds on match and raises ForbiddenError on mismatch."""
    repo = BaseRepository[Team](AsyncMock())
    org_a = uuid.uuid4()
    org_b = uuid.uuid4()

    # Matching org must not raise
    repo.verify_tenant_ownership(org_a, org_a)

    # Mismatched org must raise ForbiddenError
    with pytest.raises(ForbiddenError, match="Cross-tenant"):
        repo.verify_tenant_ownership(org_a, org_b)


# ---------------------------------------------------------------------------
# 2. Live Database Tenant Isolation & IDOR Verification Tests
# ---------------------------------------------------------------------------


async def test_live_tenant_isolation_get_organization() -> None:
    """Verify Primary Org and Secondary Org users each receive only their tenant's settings."""
    primary_token = _make_token(USER_PRIMARY_ADMIN_ID, ORG_PRIMARY_ID, Role.SYSTEM_ADMIN)
    secondary_token = _make_token(USER_SECONDARY_ADMIN_ID, ORG_SECONDARY_ID, Role.SYSTEM_ADMIN)

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Primary Org request
        resp_prim = await client.get(
            "/api/v1/organization",
            headers={"Authorization": f"Bearer {primary_token}"},
        )
        assert resp_prim.status_code == 200
        data_prim = resp_prim.json()
        assert data_prim["id"] == str(ORG_PRIMARY_ID)
        assert data_prim["slug"] == "primary-org"

        # Secondary Org request
        resp_sec = await client.get(
            "/api/v1/organization",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert resp_sec.status_code == 200
        data_sec = resp_sec.json()
        assert data_sec["id"] == str(ORG_SECONDARY_ID)
        assert data_sec["slug"] == "secondary-org"


async def test_live_tenant_isolation_list_teams() -> None:
    """Verify team list queries are isolated strictly by organization_id."""
    primary_token = _make_token(USER_PRIMARY_MANAGER_ID, ORG_PRIMARY_ID, Role.FINOPS_MANAGER)
    secondary_token = _make_token(USER_SECONDARY_ADMIN_ID, ORG_SECONDARY_ID, Role.SYSTEM_ADMIN)

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # Primary org team list
        resp_prim = await client.get(
            "/api/v1/teams",
            headers={"Authorization": f"Bearer {primary_token}"},
        )
        assert resp_prim.status_code == 200
        teams_prim = resp_prim.json()
        prim_team_ids = [t["id"] for t in teams_prim]

        assert str(TEAM_PRIMARY_ENG_ID) in prim_team_ids
        assert str(TEAM_PRIMARY_DATA_ID) in prim_team_ids
        assert str(TEAM_SECONDARY_OPS_ID) not in prim_team_ids  # Secondary team MUST NOT leak

        # Secondary org team list
        resp_sec = await client.get(
            "/api/v1/teams",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert resp_sec.status_code == 200
        teams_sec = resp_sec.json()
        sec_team_ids = [t["id"] for t in teams_sec]

        assert str(TEAM_SECONDARY_OPS_ID) in sec_team_ids
        assert str(TEAM_PRIMARY_ENG_ID) not in sec_team_ids
        assert str(TEAM_PRIMARY_DATA_ID) not in sec_team_ids


async def test_live_idor_prevention_cross_tenant_access_blocked() -> None:
    """Verify Insecure Direct Object Reference (IDOR) attacks are blocked with HTTP 404.

    When an attacker in Primary Org attempts to access an entity ID that legitimately exists
    in Secondary Org, the system returns 404 Not Found without leaking existence or metadata.
    """
    primary_token = _make_token(USER_PRIMARY_ADMIN_ID, ORG_PRIMARY_ID, Role.SYSTEM_ADMIN)
    secondary_token = _make_token(USER_SECONDARY_ADMIN_ID, ORG_SECONDARY_ID, Role.SYSTEM_ADMIN)

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        # 1. Primary Org user legitimately reads their own Engineering team -> 200 OK
        resp_valid = await client.get(
            f"/api/v1/teams/{TEAM_PRIMARY_ENG_ID}",
            headers={"Authorization": f"Bearer {primary_token}"},
        )
        assert resp_valid.status_code == 200
        assert resp_valid.json()["name"] == "Engineering"

        # 2. Primary Org user attempts IDOR attack on Secondary Org's Operations team -> 404 NOT FOUND
        resp_idor_attack = await client.get(
            f"/api/v1/teams/{TEAM_SECONDARY_OPS_ID}",
            headers={"Authorization": f"Bearer {primary_token}"},
        )
        assert resp_idor_attack.status_code == 404
        assert resp_idor_attack.json()["error"]["code"] == "NOT_FOUND"

        # 3. Secondary Org user attempts IDOR attack on Primary Org's Engineering team -> 404 NOT FOUND
        resp_reverse_idor = await client.get(
            f"/api/v1/teams/{TEAM_PRIMARY_ENG_ID}",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert resp_reverse_idor.status_code == 404
        assert resp_reverse_idor.json()["error"]["code"] == "NOT_FOUND"

        # 4. Secondary Org user legitimately reads their own Operations team -> 200 OK
        resp_sec_valid = await client.get(
            f"/api/v1/teams/{TEAM_SECONDARY_OPS_ID}",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert resp_sec_valid.status_code == 200
        assert resp_sec_valid.json()["name"] == "Operations"


async def test_live_client_supplied_org_claim_cannot_bypass_db() -> None:
    """Verify that crafting a token with an unauthorized organization_id is rejected.

    An attacker from Primary Org who crafts a JWT token claiming membership in
    Secondary Org (without holding actual database membership in Secondary Org)
    must be rejected with HTTP 401 Unauthorized.
    """
    forged_token = _make_token(USER_PRIMARY_ADMIN_ID, ORG_SECONDARY_ID, Role.SYSTEM_ADMIN)

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/organization",
            headers={"Authorization": f"Bearer {forged_token}"},
        )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHORIZED"
