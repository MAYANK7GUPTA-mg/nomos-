"""Tests for Cloud Account Registration and CSV subscription_id / ambiguity resolution."""

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import ASGITransport

from app.core.config import get_settings
from app.core.database import get_db
from app.core.dependencies import Role
from app.core.security import create_access_token
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, User
from app.modules.costs.models import CloudAccount, ExchangeRate, IngestionBatch
from app.modules.costs.service import CostService

TEST_SECRET = get_settings().secret_key or "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"


def _make_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> str:
    return create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=TEST_SECRET,
        expires_delta=timedelta(minutes=30),
    )


def _mock_auth_row(user_id: uuid.UUID, org_id: uuid.UUID, role: str):
    user = User(id=user_id, email="owner@org.com", hashed_password=None, full_name="Owner", is_active=True)
    org = Organization(id=org_id, name="Test Org", slug="test-org", default_currency="USD", workspace_type="ORGANIZATION", is_active=True)
    mem = OrganizationMembership(id=uuid.uuid4(), organization_id=org_id, user_id=user_id, role=role, is_active=True)
    res = MagicMock()
    res.first.return_value = (user, mem, org)
    return res, user, org


@pytest.mark.asyncio
async def test_create_cloud_account_success_and_duplicate_conflict() -> None:
    """POST /costs/cloud-accounts creates AZURE SYNTHETIC account and rejects duplicates."""
    uid = uuid.uuid4()
    oid = uuid.uuid4()
    token = _make_token(uid, oid, Role.OWNER)
    auth_res, _, _ = _mock_auth_row(uid, oid, Role.OWNER)

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=auth_res)

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.modules.costs.router.CostRepository") as MockCostRepo, patch(
            "app.modules.costs.router.AuthRepository"
        ) as MockAuthRepo:
            cost_repo = MockCostRepo.return_value
            cost_repo.get_cloud_account_by_provider_and_identifier = AsyncMock(return_value=None)
            created_acc = CloudAccount(
                id=uuid.uuid4(),
                organization_id=oid,
                provider="AZURE",
                connection_mode="SYNTHETIC",
                account_name="Azure Demo Subscription",
                account_identifier="sub-demo-001",
                auth_credentials_vault_ref=None,
                is_active=True,
                created_at=datetime.now(timezone.utc),
            )
            cost_repo.create_cloud_account = AsyncMock(return_value=created_acc)
            MockAuthRepo.return_value.record_audit_log = AsyncMock()

            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                resp = await client.post(
                    "/api/v1/costs/cloud-accounts",
                    json={
                        "provider": "azure",
                        "connection_mode": "synthetic",
                        "account_name": "Azure Demo Subscription",
                        "account_identifier": "sub-demo-001",
                    },
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert resp.status_code == 201
            body = resp.json()
            assert body["provider"] == "AZURE"
            assert body["connection_mode"] == "SYNTHETIC"
            assert body["account_identifier"] == "sub-demo-001"
            assert body["organization_id"] == str(oid)
            assert body["is_active"] is True

            # Duplicate attempt -> 409 Conflict
            cost_repo.get_cloud_account_by_provider_and_identifier = AsyncMock(return_value=created_acc)
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                dup_resp = await client.post(
                    "/api/v1/costs/cloud-accounts",
                    json={
                        "provider": "AZURE",
                        "connection_mode": "SYNTHETIC",
                        "account_name": "Azure Demo Subscription",
                        "account_identifier": "sub-demo-001",
                    },
                    headers={"Authorization": f"Bearer {token}"},
                )
            assert dup_resp.status_code == 409
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_create_cloud_account_rejects_viewer_and_untrusted_fields() -> None:
    """VIEWER receives 403 Forbidden; extra untrusted fields like organization_id return 422."""
    uid = uuid.uuid4()
    oid = uuid.uuid4()

    viewer_res, _, _ = _mock_auth_row(uid, oid, Role.VIEWER)
    owner_res, _, _ = _mock_auth_row(uid, oid, Role.OWNER)

    mock_db = AsyncMock()

    async def override_db():
        yield mock_db

    app.dependency_overrides[get_db] = override_db
    try:
        with patch("app.core.dependencies.AuthRepository") as DepRepo:
            DepRepo.return_value.record_audit_log = AsyncMock()

            mock_db.execute = AsyncMock(return_value=viewer_res)
            viewer_token = _make_token(uid, oid, Role.VIEWER)
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_viewer = await client.post(
                    "/api/v1/costs/cloud-accounts",
                    json={
                        "provider": "AZURE",
                        "connection_mode": "SYNTHETIC",
                        "account_name": "Viewer Attempt",
                        "account_identifier": "sub-demo-001",
                    },
                    headers={"Authorization": f"Bearer {viewer_token}"},
                )
            assert r_viewer.status_code == 403

            mock_db.execute = AsyncMock(return_value=owner_res)
            owner_token = _make_token(uid, oid, Role.OWNER)
            async with httpx.AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                r_extra = await client.post(
                    "/api/v1/costs/cloud-accounts",
                    json={
                        "provider": "AZURE",
                        "connection_mode": "SYNTHETIC",
                        "account_name": "Spoof Attempt",
                        "account_identifier": "sub-demo-001",
                        "organization_id": str(uuid.uuid4()),
                    },
                    headers={"Authorization": f"Bearer {owner_token}"},
                )
            assert r_extra.status_code == 422
    finally:
        app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_csv_import_subscription_id_matching_and_ambiguity() -> None:
    """CSV import resolves subscription_id='sub-demo-001', rejects inactive/ambiguous matches."""
    oid = uuid.uuid4()
    uid = uuid.uuid4()
    org = Organization(id=oid, name="Demo", slug="demo", default_currency="USD", is_active=True)

    azure_acc = CloudAccount(
        id=uuid.uuid4(),
        organization_id=oid,
        provider="AZURE",
        connection_mode="SYNTHETIC",
        account_name="Azure Demo",
        account_identifier="sub-demo-001",
        is_active=True,
    )
    aws_acc = CloudAccount(
        id=uuid.uuid4(),
        organization_id=oid,
        provider="AWS",
        connection_mode="SYNTHETIC",
        account_name="AWS Same Ident",
        account_identifier="sub-demo-001",
        is_active=True,
    )

    csv_bytes = (
        b"billing_date,service_name,resource_id,original_cost_amount,original_currency,subscription_id\n"
        b"2026-11-01,Virtual Machines,vm-001,12.5000,USD,sub-demo-001\n"
    )

    mock_db = AsyncMock()
    service = CostService(mock_db)
    service.auth_repository = MagicMock()
    service.auth_repository.record_audit_log = AsyncMock()

    def _setup_repo_for_matches(matches):
        repo = MagicMock()
        repo.create_ingestion_batch = AsyncMock(side_effect=lambda b: setattr(b, "id", uuid.uuid4()) or b)
        repo.update_ingestion_batch = AsyncMock()
        repo.find_active_cloud_accounts_by_identifier = AsyncMock(return_value=matches)
        repo.get_active_cloud_accounts = AsyncMock(return_value=[])
        repo.get_existing_hashes = AsyncMock(return_value={})
        repo.bulk_insert_cost_records = AsyncMock()
        repo.record_row_errors = AsyncMock()
        repo.get_effective_exchange_rate = AsyncMock(
            return_value=ExchangeRate(
                id=uuid.uuid4(),
                organization_id=oid,
                base_currency="USD",
                target_currency="USD",
                rate=Decimal("1.0"),
                effective_date=datetime(2026, 11, 1).date(),
            )
        )
        return repo

    # 1. Exact subscription_id match -> ingested_rows == 1
    service.repository = _setup_repo_for_matches([azure_acc])
    res_ok = await service.ingest_csv(
        file_bytes=csv_bytes,
        filename="azure_demo.csv",
        organization=org,
        user_id=uid,
    )
    assert res_ok.ingested_rows == 1
    assert res_ok.error_rows == 0

    # 2. Ambiguous match across providers -> error_rows == 1 with clear message
    service.repository = _setup_repo_for_matches([azure_acc, aws_acc])
    res_ambig = await service.ingest_csv(
        file_bytes=csv_bytes,
        filename="azure_demo.csv",
        organization=org,
        user_id=uid,
    )
    assert res_ambig.ingested_rows == 0
    assert res_ambig.error_rows == 1
    err_objs = service.repository.record_row_errors.call_args[0][0]
    assert "Ambiguous cloud account identifier" in err_objs[0].error_message

    # 3. Inactive / missing match -> error_rows == 1
    service.repository = _setup_repo_for_matches([])
    res_none = await service.ingest_csv(
        file_bytes=csv_bytes,
        filename="azure_demo.csv",
        organization=org,
        user_id=uid,
    )
    assert res_none.ingested_rows == 0
    assert res_none.error_rows == 1
    err_none = service.repository.record_row_errors.call_args[0][0]
    assert err_none[0].error_message == "No valid active cloud account found for record."
