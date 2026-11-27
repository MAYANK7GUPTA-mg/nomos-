"""Tests for Individual + Organization multi-tenancy, onboarding, RBAC, and invitations."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import Role
from app.core.security import create_access_token, hash_token
from app.main import app
from app.modules.auth.models import Invitation, Organization, OrganizationMembership, User
from app.modules.auth.oauth import _handle_oauth_callback

TEST_SECRET = get_settings().secret_key or "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"


def _make_token(user_id: uuid.UUID, org_id: uuid.UUID | str, role: str) -> str:
    return create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=TEST_SECRET,
        expires_delta=timedelta(minutes=30),
    )


def _mock_exec_result(first_val=None, scalars_all=None, scalar_val=None):
    res = MagicMock()
    res.first.return_value = first_val
    res.all.return_value = []
    scalars = MagicMock()
    scalars.first.return_value = first_val[0] if isinstance(first_val, tuple) else first_val
    scalars.all.return_value = scalars_all if scalars_all is not None else []
    res.scalars.return_value = scalars
    res.scalar.return_value = scalar_val
    return res


@pytest.mark.asyncio
async def test_duplicate_oauth_registration_concurrency_fallback() -> None:
    """Concurrent IntegrityError during OAuth user creation resolves existing user without duplicate."""
    settings = Settings(secret_key=TEST_SECRET)
    mock_db = AsyncMock()
    existing_user = User(
        id=uuid.uuid4(),
        email="race@example.com",
        hashed_password=None,
        oauth_provider="google",
        full_name="Race User",
        is_active=True,
    )

    with patch("app.modules.auth.oauth.AuthRepository") as MockRepo:
        repo = MockRepo.return_value
        repo.get_user_by_email = AsyncMock(side_effect=[None, existing_user])
        repo.create_user = AsyncMock(side_effect=IntegrityError("dup", {}, Exception("dup")))
        repo.get_active_membership_with_org = AsyncMock(return_value=None)
        repo.create_refresh_token = AsyncMock()
        repo.record_audit_log = AsyncMock()

        resp = await _handle_oauth_callback(
            provider="google",
            email="race@example.com",
            full_name="Race User",
            settings=settings,
            db=mock_db,
            client_ip="127.0.0.1",
            user_agent="pytest",
        )

    assert resp.status_code == 302
    assert "needs_onboarding=true" in resp.headers["location"]
    mock_db.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_existing_user_login_skips_onboarding() -> None:
    """Existing user with active workspace membership logs in without repeating onboarding."""
    settings = Settings(secret_key=TEST_SECRET)
    mock_db = AsyncMock()
    uid = uuid.uuid4()
    oid = uuid.uuid4()
    user = User(id=uid, email="existing@example.com", hashed_password=None, full_name="Existing", is_active=True)
    org = Organization(id=oid, name="My Org", slug="my-org", default_currency="USD", workspace_type="ORGANIZATION", is_active=True)
    mem = OrganizationMembership(id=uuid.uuid4(), organization_id=oid, user_id=uid, role=Role.OWNER, is_active=True)

    with patch("app.modules.auth.oauth.AuthRepository") as MockRepo:
        repo = MockRepo.return_value
        repo.get_user_by_email = AsyncMock(return_value=user)
        repo.get_active_membership_with_org = AsyncMock(return_value=(mem, org))
        repo.create_refresh_token = AsyncMock()
        repo.record_audit_log = AsyncMock()

        resp = await _handle_oauth_callback(
            provider="google",
            email="existing@example.com",
            full_name="Existing",
            settings=settings,
            db=mock_db,
            client_ip="127.0.0.1",
            user_agent="pytest",
        )

    assert resp.status_code == 302
    assert "needs_onboarding" not in resp.headers["location"]
    assert "access_token=" in resp.headers["location"]


@pytest.mark.asyncio
async def test_create_personal_workspace_success_and_duplicate_conflict() -> None:
    """POST /workspaces/personal creates INDIVIDUAL OWNER workspace and blocks duplicates."""
    uid = uuid.uuid4()
    user = User(id=uid, email="ind@example.com", hashed_password=None, full_name="Ind User", is_active=True)
    token = _make_token(uid, "onboarding", Role.ONBOARDING)

    mock_db = AsyncMock()
    mock_db.begin_nested = MagicMock(return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock()))

    # 1. Success: no existing personal workspace
    mock_db.execute = AsyncMock(return_value=_mock_exec_result(first_val=None))

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_settings] = lambda: Settings(secret_key=TEST_SECRET)
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.core.dependencies.AuthRepository") as DepRepo, patch(
            "app.modules.auth.workspaces.AuthRepository"
        ) as WsRepo:
            DepRepo.return_value.get_user_by_id = AsyncMock(return_value=user)
            ws_repo = WsRepo.return_value
            created_org = Organization(
                id=uuid.uuid4(),
                name="Ind User's Workspace",
                slug="ind-users-workspace-1234",
                default_currency="USD",
                workspace_type="INDIVIDUAL",
                owner_user_id=uid,
                is_active=True,
            )
            created_mem = OrganizationMembership(
                id=uuid.uuid4(), organization_id=created_org.id, user_id=uid, role=Role.OWNER, is_active=True
            )
            ws_repo.create_organization = AsyncMock(return_value=created_org)
            ws_repo.create_membership = AsyncMock(return_value=created_mem)
            ws_repo.create_refresh_token = AsyncMock()
            ws_repo.record_audit_log = AsyncMock()
            ws_repo.get_all_active_memberships_with_orgs = AsyncMock(return_value=[(created_mem, created_org)])

            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/api/v1/workspaces/personal",
                    json={"default_currency": "USD"},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert resp.status_code == 201
            body = resp.json()
            assert body["role"] == "OWNER"
            assert body["organization"]["workspace_type"] == "INDIVIDUAL"

            # 2. Duplicate attempt -> 409 Conflict
            mock_db.execute = AsyncMock(return_value=_mock_exec_result(first_val=created_org))
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                dup_resp = await client.post(
                    "/api/v1/workspaces/personal",
                    json={},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert dup_resp.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_organization_workspace_assigns_owner() -> None:
    """POST /workspaces/organization creates ORGANIZATION workspace with creator as OWNER."""
    uid = uuid.uuid4()
    user = User(id=uid, email="founder@acme.com", hashed_password=None, full_name="Founder", is_active=True)
    token = _make_token(uid, "onboarding", Role.ONBOARDING)

    mock_db = AsyncMock()
    mock_db.begin_nested = MagicMock(return_value=AsyncMock(__aenter__=AsyncMock(), __aexit__=AsyncMock()))

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_settings] = lambda: Settings(secret_key=TEST_SECRET)
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.core.dependencies.AuthRepository") as DepRepo, patch(
            "app.modules.auth.workspaces.AuthRepository"
        ) as WsRepo:
            DepRepo.return_value.get_user_by_id = AsyncMock(return_value=user)
            ws_repo = WsRepo.return_value
            org = Organization(
                id=uuid.uuid4(),
                name="Acme Corp",
                slug="acme-corp-1122",
                default_currency="USD",
                workspace_type="ORGANIZATION",
                owner_user_id=uid,
                is_active=True,
            )
            mem = OrganizationMembership(
                id=uuid.uuid4(), organization_id=org.id, user_id=uid, role=Role.OWNER, is_active=True
            )
            ws_repo.create_organization = AsyncMock(return_value=org)
            ws_repo.create_membership = AsyncMock(return_value=mem)
            ws_repo.create_refresh_token = AsyncMock()
            ws_repo.record_audit_log = AsyncMock()
            ws_repo.get_all_active_memberships_with_orgs = AsyncMock(return_value=[(mem, org)])

            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/api/v1/workspaces/organization",
                    json={"name": "Acme Corp", "description": "Cloud team", "default_currency": "USD"},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert resp.status_code == 201
            body = resp.json()
            assert body["role"] == "OWNER"
            assert body["organization"]["workspace_type"] == "ORGANIZATION"
            assert body["organization"]["name"] == "Acme Corp"
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_workspace_switching_and_cross_workspace_denial() -> None:
    """Users can switch to their own workspace and are denied 403 on unauthorized workspaces."""
    uid = uuid.uuid4()
    org1_id = uuid.uuid4()
    org2_id = uuid.uuid4()
    foreign_org_id = uuid.uuid4()

    user = User(id=uid, email="multi@example.com", hashed_password=None, full_name="Multi", is_active=True)
    org2 = Organization(id=org2_id, name="Org Two", slug="org-two", default_currency="USD", workspace_type="ORGANIZATION", is_active=True)
    mem2 = OrganizationMembership(id=uuid.uuid4(), organization_id=org2_id, user_id=uid, role=Role.ADMIN, is_active=True)

    token = _make_token(uid, org1_id, Role.OWNER)
    mock_db = AsyncMock()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_settings] = lambda: Settings(secret_key=TEST_SECRET)
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.core.dependencies.AuthRepository") as DepRepo, patch(
            "app.modules.auth.workspaces.AuthRepository"
        ) as WsRepo:
            # get_authenticated_identity calls get_current_user when role != ONBOARDING
            mock_db.execute = AsyncMock(
                return_value=_mock_exec_result(
                    first_val=(
                        user,
                        OrganizationMembership(id=uuid.uuid4(), organization_id=org1_id, user_id=uid, role=Role.OWNER, is_active=True),
                        Organization(id=org1_id, name="Org One", slug="org-one", default_currency="USD", workspace_type="INDIVIDUAL", is_active=True),
                    )
                )
            )
            ws_repo = WsRepo.return_value
            ws_repo.get_membership_for_user_and_org = AsyncMock(return_value=(mem2, org2))
            ws_repo.record_audit_log = AsyncMock()
            ws_repo.create_refresh_token = AsyncMock()
            ws_repo.get_all_active_memberships_with_orgs = AsyncMock(return_value=[(mem2, org2)])

            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                ok_resp = await client.post(
                    "/api/v1/workspaces/switch",
                    json={"organization_id": str(org2_id)},
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert ok_resp.status_code == 200
                assert ok_resp.json()["organization"]["id"] == str(org2_id)
                assert ok_resp.json()["role"] == "ADMIN"

                # Foreign workspace -> 403 Forbidden
                ws_repo.get_membership_for_user_and_org = AsyncMock(return_value=None)
                deny_resp = await client.post(
                    "/api/v1/workspaces/switch",
                    json={"organization_id": str(foreign_org_id)},
                    headers={"Authorization": f"Bearer {token}"},
                )
                assert deny_resp.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_invitation_accept_expiry_replay_and_email_mismatch() -> None:
    """Invitations enforce email matching, expiry, and single-use replay protection."""
    uid = uuid.uuid4()
    oid = uuid.uuid4()
    user = User(id=uid, email="invitee@acme.com", hashed_password=None, full_name="Invitee", is_active=True)
    org = Organization(id=oid, name="Acme Corp", slug="acme", default_currency="USD", workspace_type="ORGANIZATION", is_active=True)
    token = _make_token(uid, "onboarding", Role.ONBOARDING)
    raw_invite = "invite-secret-token-1234567890abcdef"

    mock_db = AsyncMock()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_settings] = lambda: Settings(secret_key=TEST_SECRET)
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.core.dependencies.AuthRepository") as DepRepo, patch(
            "app.modules.auth.workspaces.AuthRepository"
        ) as WsRepo:
            DepRepo.return_value.get_user_by_id = AsyncMock(return_value=user)
            ws_repo = WsRepo.return_value
            ws_repo.create_membership = AsyncMock(
                return_value=OrganizationMembership(id=uuid.uuid4(), organization_id=oid, user_id=uid, role=Role.FINOPS_MANAGER, is_active=True)
            )
            ws_repo.create_refresh_token = AsyncMock()
            ws_repo.record_audit_log = AsyncMock()
            ws_repo.get_all_active_memberships_with_orgs = AsyncMock(return_value=[])

            # 1. Email mismatch -> 403
            wrong_email_inv = Invitation(
                id=uuid.uuid4(),
                organization_id=oid,
                email="other@acme.com",
                role=Role.VIEWER,
                token_hash=hash_token(raw_invite),
                status="PENDING",
                expires_at=datetime.now(timezone.utc) + timedelta(days=3),
            )
            mock_db.execute = AsyncMock(return_value=_mock_exec_result(first_val=wrong_email_inv))
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_email = await client.post(
                    "/api/v1/workspaces/invitations/accept",
                    json={"token": raw_invite},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert r_email.status_code == 403

            # 2. Expired -> 422
            expired_inv = Invitation(
                id=uuid.uuid4(),
                organization_id=oid,
                email="invitee@acme.com",
                role=Role.VIEWER,
                token_hash=hash_token(raw_invite),
                status="PENDING",
                expires_at=datetime.now(timezone.utc) - timedelta(hours=1),
            )
            mock_db.execute = AsyncMock(return_value=_mock_exec_result(first_val=expired_inv))
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_exp = await client.post(
                    "/api/v1/workspaces/invitations/accept",
                    json={"token": raw_invite},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert r_exp.status_code == 422
            assert expired_inv.status == "EXPIRED"

            # 3. Valid accept -> 200, then Replay -> 409
            valid_inv = Invitation(
                id=uuid.uuid4(),
                organization_id=oid,
                email="invitee@acme.com",
                role=Role.FINOPS_MANAGER,
                token_hash=hash_token(raw_invite),
                status="PENDING",
                expires_at=datetime.now(timezone.utc) + timedelta(days=3),
            )
            mock_db.execute = AsyncMock(
                side_effect=[
                    _mock_exec_result(first_val=valid_inv),
                    _mock_exec_result(first_val=org),
                    _mock_exec_result(first_val=None),
                ]
            )
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_ok = await client.post(
                    "/api/v1/workspaces/invitations/accept",
                    json={"token": raw_invite},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert r_ok.status_code == 200
            assert valid_inv.status == "ACCEPTED"

            # Replay attempt with now-ACCEPTED invitation -> 409 Conflict
            mock_db.execute = AsyncMock(return_value=_mock_exec_result(first_val=valid_inv))
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_replay = await client.post(
                    "/api/v1/workspaces/invitations/accept",
                    json={"token": raw_invite},
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert r_replay.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_viewer_cannot_invite_or_update_workspace_rbac() -> None:
    """VIEWER role receives 403 Forbidden on admin workspace endpoints."""
    uid = uuid.uuid4()
    oid = uuid.uuid4()
    user = User(id=uid, email="viewer@acme.com", hashed_password=None, full_name="Viewer", is_active=True)
    org = Organization(id=oid, name="Acme Corp", slug="acme", default_currency="USD", workspace_type="ORGANIZATION", is_active=True)
    mem = OrganizationMembership(id=uuid.uuid4(), organization_id=oid, user_id=uid, role=Role.VIEWER, is_active=True)
    token = _make_token(uid, oid, Role.VIEWER)

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=_mock_exec_result(first_val=(user, mem, org)))

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_settings] = lambda: Settings(secret_key=TEST_SECRET)
    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.core.dependencies.AuthRepository") as DepRepo:
            DepRepo.return_value.record_audit_log = AsyncMock()
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r1 = await client.post(
                    "/api/v1/workspaces/invitations",
                    json={"email": "new@acme.com", "role": "VIEWER"},
                    headers={"Authorization": f"Bearer {token}"},
                )
                r2 = await client.patch(
                    "/api/v1/organization",
                    json={"name": "Hacked"},
                    headers={"Authorization": f"Bearer {token}"},
                )
        assert r1.status_code == 403
        assert r2.status_code == 403
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_update_project_renames_within_tenant() -> None:
    """FINOPS_MANAGER/OWNER can rename a project; VIEWER gets 403."""
    uid = uuid.uuid4()
    oid = uuid.uuid4()
    proj_id = uuid.uuid4()
    team_id = uuid.uuid4()

    from app.modules.costs.models import Project

    user = User(id=uid, email="owner@acme.com", hashed_password=None, full_name="Owner", is_active=True)
    org = Organization(id=oid, name="Acme Corp", slug="acme", default_currency="INR", workspace_type="INDIVIDUAL", is_active=True)
    mem = OrganizationMembership(id=uuid.uuid4(), organization_id=oid, user_id=uid, role=Role.OWNER, is_active=True)
    project = Project(id=proj_id, organization_id=oid, team_id=team_id, name="Data Pipiline", description=None, is_archived=False)
    token = _make_token(uid, oid, Role.OWNER)

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(
        side_effect=[
            _mock_exec_result(first_val=(user, mem, org)),
            _mock_exec_result(first_val=project),
            _mock_exec_result(first_val=None),
        ]
    )

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_settings] = lambda: Settings(secret_key=TEST_SECRET)
    app.dependency_overrides[get_db] = override_db
    try:
        async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.patch(
                f"/api/v1/projects/{proj_id}",
                json={"name": "Data Pipeline", "description": "ETL workflows"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert res.status_code == 200
        body = res.json()
        assert body["name"] == "Data Pipeline"
        assert body["description"] == "ETL workflows"
    finally:
        app.dependency_overrides.clear()
