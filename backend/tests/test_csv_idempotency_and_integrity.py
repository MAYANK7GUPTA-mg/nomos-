"""Automated verification for M-05 CSV Idempotency, Data Integrity, and Transaction Rollback.

Authoritative specification: docs/system-design.md v2.0.0 (§12.1, §12.2, §16, §18.1).
Guarantees:
1. Clean isolated test context (zero pre-existing records)
2. First-import behavior (20 inserted, 1 duplicate skipped, 2 errors logged)
3. Second-import idempotency (0 inserted, 21 duplicates skipped, zero record count change)
4. Dashboard totals remain identical before and after second import
5. FX-conversion accuracy against trg_validate_cost_record_fx_snapshot
6. Cross-tenant isolation
7. Atomic rollback behavior on persistence failure
"""

import hashlib
import uuid
from decimal import Decimal
from unittest.mock import patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, User
from app.modules.costs.models import (
    CloudAccount,
    CostRecord,
    IngestionBatch,
    IngestionRowError,
)

PRIMARY_ORG_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")


@pytest.fixture(autouse=True)
async def setup_live_db_nullpool():
    """Dedicated NullPool engine preventing event loop collision across async tests."""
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


@pytest.fixture
async def isolated_test_context():
    """Create a pristine, isolated test organization and cloud account; clean up on teardown."""
    settings = get_settings()
    engine = create_async_engine(settings.effective_database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    test_org_id = uuid.uuid4()
    test_user_id = uuid.uuid4()
    test_account_id = uuid.uuid4()
    test_run_tag = uuid.uuid4().hex[:8]

    async with session_factory() as session:
        # Create test organization
        test_org = Organization(
            id=test_org_id,
            name=f"Isolated Test Org {test_run_tag}",
            slug=f"test-org-{test_run_tag}",
            default_currency="INR",
            is_active=True,
        )
        session.add(test_org)

        # Create test user
        test_user = User(
            id=test_user_id,
            email=f"finops-{test_run_tag}@testorg.internal",
            hashed_password=hash_password("Password123!"),
            full_name=f"Test FinOps Manager {test_run_tag}",
            is_active=True,
        )
        session.add(test_user)

        # Create active FINOPS_MANAGER membership
        membership = OrganizationMembership(
            organization_id=test_org_id,
            user_id=test_user_id,
            role="FINOPS_MANAGER",
        )
        session.add(membership)

        # Create test cloud account
        cloud_acc = CloudAccount(
            id=test_account_id,
            organization_id=test_org_id,
            provider="AWS",
            connection_mode="CSV_ONLY",
            account_name=f"Test AWS Production {test_run_tag}",
            account_identifier=f"test-acc-{test_run_tag}",
            is_active=True,
        )
        session.add(cloud_acc)
        await session.commit()

    token = create_access_token(
        user_id=test_user_id,
        org_id=test_org_id,
        role="FINOPS_MANAGER",
        secret_key=settings.secret_key,
    )

    context = {
        "org_id": test_org_id,
        "user_id": test_user_id,
        "account_id": test_account_id,
        "token": token,
        "tag": test_run_tag,
    }

    try:
        yield context
    finally:
        # Clean up test cost records, errors, batches, accounts, memberships, and deactivate user & org
        # (audit_logs table is strictly append-only via trigger, so User/Org are deactivated rather than deleted)
        async with session_factory() as session:
            await session.execute(delete(CostRecord).where(CostRecord.organization_id == test_org_id))
            await session.execute(delete(IngestionRowError).where(IngestionRowError.organization_id == test_org_id))
            await session.execute(delete(IngestionBatch).where(IngestionBatch.organization_id == test_org_id))
            await session.execute(delete(CloudAccount).where(CloudAccount.organization_id == test_org_id))
            await session.execute(delete(OrganizationMembership).where(OrganizationMembership.organization_id == test_org_id))
            user_rec = await session.get(User, test_user_id)
            if user_rec:
                user_rec.is_active = False
            org_rec = await session.get(Organization, test_org_id)
            if org_rec:
                org_rec.is_active = False
            await session.commit()
        await engine.dispose()


def generate_synthetic_csv(account_id: uuid.UUID, tag: str) -> bytes:
    """Generate a controlled 23-row CSV: 20 unique valid, 1 duplicate, 2 invalid rows."""
    header = (
        "billing_date,cloud_account_id,provider_line_item_id,service_name,resource_id,"
        "resource_name,region,sku_id,meter_name,usage_type,charge_type,pricing_unit,"
        "usage_quantity,original_cost_amount,original_currency,tags\n"
    )

    rows = []
    # 18 USD rows (convert to INR via rate 83.500000)
    for i in range(1, 19):
        day = f"{i:02d}"
        rows.append(
            f"2024-01-{day},{account_id},item-{tag}-usd-{i},AmazonEC2,i-{tag}-{i:04d},"
            f"vm-{i},ap-south-1,SKU-EC2,BoxUsage,RunInstances,Usage,Hrs,"
            f"100.000000,{10.0 + i:.4f},USD,\"{{\"Project\": \"Platform\"}}\""
        )

    # 2 INR rows (convert to INR via identity rate 1.000000)
    rows.append(
        f"2024-02-01,{account_id},item-{tag}-inr-01,AmazonRDS,rds-{tag}-01,"
        f"db-01,ap-south-1,SKU-RDS,InstanceUsage,Usage,Usage,Hrs,"
        f"50.000000,5000.0000,INR,\"{{\"Project\": \"Data\"}}\""
    )
    rows.append(
        f"2024-02-02,{account_id},item-{tag}-inr-02,AmazonS3,s3-{tag}-02,"
        f"bucket-02,ap-south-1,SKU-S3,TimedStorage,StandardStorage,Usage,GB-Mo,"
        f"500.000000,2500.0000,INR,\"{{\"Project\": \"Data\"}}\""
    )

    # 1 Duplicate row: exact copy of item-inr-02 (same date, account, and line item ID)
    rows.append(
        f"2024-02-02,{account_id},item-{tag}-inr-02,AmazonS3,s3-{tag}-02,"
        f"bucket-02,ap-south-1,SKU-S3,TimedStorage,StandardStorage,Usage,GB-Mo,"
        f"500.000000,2500.0000,INR,\"{{\"Project\": \"Data\"}}\""
    )

    # 2 Malformed rows
    rows.append(
        f"invalid-date-format,{account_id},item-{tag}-err-01,AmazonEC2,i-err1,"
        f"err-1,ap-south-1,SKU-ERR,Meter,Usage,Usage,Hrs,10.000000,100.0000,USD,\"\""
    )
    rows.append(
        f"2024-02-10,{account_id},item-{tag}-err-02,AmazonEC2,i-err2,"
        f"err-2,ap-south-1,SKU-ERR,Meter,Usage,Usage,Hrs,10.000000,non-numeric-amount,USD,\"\""
    )

    return (header + "\n".join(rows)).encode("utf-8")


@pytest.mark.asyncio
async def test_first_import_and_second_import_idempotency(isolated_test_context):
    """Verify first-import insertion, second-import idempotency, and dashboard stability."""
    ctx = isolated_test_context
    org_id = ctx["org_id"]
    account_id = ctx["account_id"]
    token = ctx["token"]
    tag = ctx["tag"]

    csv_bytes = generate_synthetic_csv(account_id, tag)
    headers = {"Authorization": f"Bearer {token}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # ----------------------------------------------------------------------
        # Phase 1: Verify Initial Clean State
        # ----------------------------------------------------------------------
        init_summary = await client.get("/api/v1/costs/summary", headers=headers)
        assert init_summary.status_code == 200
        assert init_summary.json()["total_cost_records"] == 0
        assert float(init_summary.json()["total_expenditure"]) == 0.0

        # ----------------------------------------------------------------------
        # Phase 2: First Import
        # ----------------------------------------------------------------------
        files = {"file": (f"synthetic_{tag}.csv", csv_bytes, "text/csv")}
        first_resp = await client.post(
            "/api/v1/costs/ingest/csv",
            headers=headers,
            files=files,
            data={"cloud_account_id": str(account_id)},
        )
        assert first_resp.status_code == 201
        first_body = first_resp.json()

        assert first_body["status"] == "COMPLETED"
        assert first_body["total_rows"] == 23
        assert first_body["ingested_rows"] == 20
        assert first_body["duplicate_rows"] == 1
        assert first_body["error_rows"] == 2
        assert len(first_body["errors"]) == 2

        # Verify DB counts after first import
        rec_list = await client.get("/api/v1/costs?page=1&page_size=100", headers=headers)
        assert rec_list.status_code == 200
        assert rec_list.json()["total"] == 20

        # Verify dashboard totals after first import
        dashboard_v1 = await client.get("/api/v1/costs/summary", headers=headers)
        assert dashboard_v1.status_code == 200
        d1 = dashboard_v1.json()
        assert d1["total_cost_records"] == 20
        d1_total_spend = Decimal(str(d1["total_expenditure"]))
        d1_current_month = Decimal(str(d1["current_month_expenditure"]))
        d1_prev_month = Decimal(str(d1["previous_month_expenditure"]))
        assert d1_total_spend > Decimal("0.0000")

        # ----------------------------------------------------------------------
        # Phase 3: Second Import (Exact Same CSV File)
        # ----------------------------------------------------------------------
        files_re = {"file": (f"synthetic_{tag}.csv", csv_bytes, "text/csv")}
        second_resp = await client.post(
            "/api/v1/costs/ingest/csv",
            headers=headers,
            files=files_re,
            data={"cloud_account_id": str(account_id)},
        )
        assert second_resp.status_code == 201
        second_body = second_resp.json()

        # Idempotency assertions
        assert second_body["status"] == "COMPLETED"
        assert second_body["total_rows"] == 23
        assert second_body["ingested_rows"] == 0  # Zero new records inserted
        assert second_body["duplicate_rows"] == 21  # 20 previously ingested + 1 within-file duplicate
        assert second_body["error_rows"] == 2

        # Verify DB record count remains exactly 20 (zero additional records)
        rec_list_after = await client.get("/api/v1/costs?page=1&page_size=100", headers=headers)
        assert rec_list_after.json()["total"] == 20

        # ----------------------------------------------------------------------
        # Phase 4: Verify Dashboard Totals are Strictly Identical
        # ----------------------------------------------------------------------
        dashboard_v2 = await client.get("/api/v1/costs/summary", headers=headers)
        assert dashboard_v2.status_code == 200
        d2 = dashboard_v2.json()

        assert Decimal(str(d2["total_expenditure"])) == d1_total_spend
        assert Decimal(str(d2["current_month_expenditure"])) == d1_current_month
        assert Decimal(str(d2["previous_month_expenditure"])) == d1_prev_month
        assert d2["mom_percentage_change"] == d1["mom_percentage_change"]
        assert d2["total_cost_records"] == d1["total_cost_records"] == 20

        # ----------------------------------------------------------------------
        # Phase 5: FX Snapshot Calculations Verification
        # ----------------------------------------------------------------------
        for r in rec_list_after.json()["items"]:
            assert r["organization_id"] == str(org_id)
            assert r["converted_currency"] == "INR"

            orig_amt = Decimal(str(r["original_cost_amount"]))
            conv_amt = Decimal(str(r["converted_cost_amount"]))
            rate = Decimal(str(r["exchange_rate"]))

            # Enforce trigger math: converted == round(original * rate, 4)
            expected_conv = round(orig_amt * rate, 4)
            assert conv_amt == expected_conv

            if r["original_currency"] == "INR":
                assert rate == Decimal("1.000000")
            elif r["original_currency"] == "USD":
                assert rate == Decimal("83.500000")

        # ----------------------------------------------------------------------
        # Phase 6: Multi-Tenant Isolation
        # ----------------------------------------------------------------------
        # Primary Org Admin querying costs: must NOT see any of test org's records
        settings = get_settings()
        primary_admin_id = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000001")
        primary_token = create_access_token(
            user_id=primary_admin_id,
            org_id=PRIMARY_ORG_ID,
            role="SYSTEM_ADMIN",
            secret_key=settings.secret_key,
        )
        primary_costs = await client.get(
            "/api/v1/costs?page=1&page_size=100",
            headers={"Authorization": f"Bearer {primary_token}"},
        )
        assert primary_costs.status_code == 200
        for item in primary_costs.json()["items"]:
            assert item["organization_id"] == str(PRIMARY_ORG_ID)
            assert item["organization_id"] != str(org_id)


@pytest.mark.asyncio
async def test_transaction_rollback_on_persistence_failure(isolated_test_context):
    """Verify atomic transaction rollback when persistence encounters an unexpected error."""
    ctx = isolated_test_context
    org_id = ctx["org_id"]
    account_id = ctx["account_id"]
    token = ctx["token"]
    tag = ctx["tag"]

    # Create a fresh CSV with new un-ingested records so bulk_insert_cost_records is invoked
    fail_csv_bytes = generate_synthetic_csv(account_id, f"fail-{uuid.uuid4().hex[:6]}")
    headers = {"Authorization": f"Bearer {token}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Check initial record count
        cnt_before = await client.get("/api/v1/costs", headers=headers)
        assert cnt_before.json()["total"] == 0

        # Simulate unexpected failure during bulk_insert_cost_records
        with patch(
            "app.modules.costs.repository.CostRepository.bulk_insert_cost_records",
            side_effect=RuntimeError("Simulated unrecoverable DB I/O failure during bulk persistence"),
        ):
            files = {"file": (f"rollback_test_{tag}.csv", fail_csv_bytes, "text/csv")}
            resp = await client.post(
                "/api/v1/costs/ingest/csv",
                headers=headers,
                files=files,
                data={"cloud_account_id": str(account_id)},
            )
            # Must fail with 500
            assert resp.status_code == 500

        # Verify database consistency: ZERO phantom records inserted
        cnt_after = await client.get("/api/v1/costs", headers=headers)
        assert cnt_after.json()["total"] == 0
        summary_after = await client.get("/api/v1/costs/summary", headers=headers)
        assert summary_after.json()["total_cost_records"] == 0
        assert Decimal(str(summary_after.json()["total_expenditure"])) == Decimal("0.0000")
