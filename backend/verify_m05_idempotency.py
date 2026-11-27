"""Standalone verification runner for M-05 CSV Idempotency and Data Integrity.

Executes:
1. Creation of safe, isolated test organization and cloud account.
2. Initial state verification (0 records, 0 expenditure).
3. First CSV import (20 unique, 1 duplicate, 2 errors).
4. Actual DB query verification of inserted rows and row-level errors.
5. Capture of Dashboard KPIs before re-import.
6. Second CSV import with the exact same file.
7. Verification that 0 additional records were inserted, 21 duplicates reported.
8. Capture and comparison of Dashboard KPIs after re-import (must be identical).
9. Verification of FX calculations (USD -> INR @ 83.500000, INR -> INR @ 1.000000).
10. Verification of multi-tenant isolation against Primary Org.
11. Verification of atomic transaction rollback when persistence fails.
12. Safe teardown of test organization, preserving existing database untouched.
"""

import asyncio
import uuid
from decimal import Decimal
from unittest.mock import patch

from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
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


def generate_synthetic_csv(account_id: uuid.UUID, tag: str) -> bytes:
    """Generate controlled 23-row CSV: 20 unique valid, 1 duplicate, 2 invalid rows."""
    header = (
        "billing_date,cloud_account_id,provider_line_item_id,service_name,resource_id,"
        "resource_name,region,sku_id,meter_name,usage_type,charge_type,pricing_unit,"
        "usage_quantity,original_cost_amount,original_currency,tags\n"
    )
    rows = []
    # 18 USD rows
    for i in range(1, 19):
        day = f"{i:02d}"
        rows.append(
            f"2024-01-{day},{account_id},item-{tag}-usd-{i},AmazonEC2,i-{tag}-{i:04d},"
            f"vm-{i},ap-south-1,SKU-EC2,BoxUsage,RunInstances,Usage,Hrs,"
            f"100.000000,{10.0 + i:.4f},USD,\"{{\"Project\": \"Platform\"}}\""
        )
    # 2 INR rows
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
    # 1 Duplicate row: exact repeat of item-inr-02
    rows.append(
        f"2024-02-02,{account_id},item-{tag}-inr-02,AmazonS3,s3-{tag}-02,"
        f"bucket-02,ap-south-1,SKU-S3,TimedStorage,StandardStorage,Usage,GB-Mo,"
        f"500.000000,2500.0000,INR,\"{{\"Project\": \"Data\"}}\""
    )
    # 2 Malformed rows
    rows.append(
        f"malformed-date,{account_id},item-{tag}-err-01,AmazonEC2,i-err1,"
        f"err-1,ap-south-1,SKU-ERR,Meter,Usage,Usage,Hrs,10.000000,100.0000,USD,\"\""
    )
    rows.append(
        f"2024-02-10,{account_id},item-{tag}-err-02,AmazonEC2,i-err2,"
        f"err-2,ap-south-1,SKU-ERR,Meter,Usage,Usage,Hrs,10.000000,invalid-amount,USD,\"\""
    )
    return (header + "\n".join(rows)).encode("utf-8")


async def main():
    print("=" * 80)
    print("M-05 FINAL CSV IDEMPOTENCY & DATA INTEGRITY VERIFICATION")
    print("=" * 80)

    settings = get_settings()
    engine = create_async_engine(settings.effective_database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    test_org_id = uuid.uuid4()
    test_user_id = uuid.uuid4()
    test_account_id = uuid.uuid4()
    test_tag = uuid.uuid4().hex[:8]

    print(f"\n[Step 1] Initializing isolated test context:")
    print(f"  * Organization ID : {test_org_id}")
    print(f"  * Organization Slug: test-org-{test_tag}")
    print(f"  * Default Currency : INR")
    print(f"  * Cloud Account ID : {test_account_id}")

    # Create test fixtures
    async with session_factory() as session:
        test_org = Organization(
            id=test_org_id,
            name=f"Isolated Test Org {test_tag}",
            slug=f"test-org-{test_tag}",
            default_currency="INR",
            is_active=True,
        )
        session.add(test_org)

        test_user = User(
            id=test_user_id,
            email=f"finops-{test_tag}@testorg.internal",
            hashed_password=hash_password("Password123!"),
            full_name=f"Test FinOps Manager {test_tag}",
            is_active=True,
        )
        session.add(test_user)

        membership = OrganizationMembership(
            organization_id=test_org_id,
            user_id=test_user_id,
            role="FINOPS_MANAGER",
        )
        session.add(membership)

        cloud_acc = CloudAccount(
            id=test_account_id,
            organization_id=test_org_id,
            provider="AWS",
            connection_mode="CSV_ONLY",
            account_name=f"Test AWS Production {test_tag}",
            account_identifier=f"test-acc-{test_tag}",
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
    headers = {"Authorization": f"Bearer {token}"}
    csv_bytes = generate_synthetic_csv(test_account_id, test_tag)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://localhost:8000") as client:
        # ------------------------------------------------------------------
        # Step 2: Initial State Verification
        # ------------------------------------------------------------------
        print("\n[Step 2] Verifying initial clean database state for test organization:")
        init_sum_res = await client.get("/api/v1/costs/summary", headers=headers)
        assert init_sum_res.status_code == 200
        init_sum = init_sum_res.json()
        print(f"  * Initial Total Records: {init_sum['total_cost_records']}")
        print(f"  * Initial Spend Amount : {init_sum['currency']} {init_sum['total_expenditure']}")
        assert init_sum["total_cost_records"] == 0
        assert Decimal(str(init_sum["total_expenditure"])) == Decimal("0.0000")

        # ------------------------------------------------------------------
        # Step 3: First CSV Import
        # ------------------------------------------------------------------
        print("\n[Step 3] Executing First CSV Import (23 total rows):")
        files = {"file": (f"test_run_{test_tag}.csv", csv_bytes, "text/csv")}
        first_res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers=headers,
            files=files,
            data={"cloud_account_id": str(test_account_id)},
        )
        assert first_res.status_code == 201, f"First import failed: {first_res.text}"
        first_data = first_res.json()
        print(f"  * Ingestion Status : {first_data['status']}")
        print(f"  * Total Rows Input : {first_data['total_rows']}")
        print(f"  * Ingested Rows    : {first_data['ingested_rows']} (Expected: 20)")
        print(f"  * Duplicate Rows   : {first_data['duplicate_rows']} (Expected: 1)")
        print(f"  * Error Rows       : {first_data['error_rows']} (Expected: 2)")

        assert first_data["status"] == "COMPLETED"
        assert first_data["total_rows"] == 23
        assert first_data["ingested_rows"] == 20
        assert first_data["duplicate_rows"] == 1
        assert first_data["error_rows"] == 2
        batch_id = first_data["batch_id"]

        # ------------------------------------------------------------------
        # Step 4: Verify Database State via Direct SQL
        # ------------------------------------------------------------------
        print("\n[Step 4] Direct Database Inspection after First Import:")
        async with session_factory() as session:
            cost_cnt_res = await session.execute(
                select(func.count(CostRecord.id)).where(CostRecord.organization_id == test_org_id)
            )
            db_cost_count = cost_cnt_res.scalar()

            err_cnt_res = await session.execute(
                select(func.count(IngestionRowError.id)).where(IngestionRowError.organization_id == test_org_id)
            )
            db_err_count = err_cnt_res.scalar()

        print(f"  * Actual cost_records in DB      : {db_cost_count} (Matches: {db_cost_count == 20})")
        print(f"  * Actual ingestion_row_errors in DB: {db_err_count} (Matches: {db_err_count == 2})")
        assert db_cost_count == 20
        assert db_err_count == 2

        # ------------------------------------------------------------------
        # Step 5: Capture Dashboard Totals Before Second Import
        # ------------------------------------------------------------------
        print("\n[Step 5] Capturing Dashboard Totals Before Second Import:")
        dash_before_res = await client.get("/api/v1/costs/summary", headers=headers)
        assert dash_before_res.status_code == 200
        dash_before = dash_before_res.json()
        spend_before = Decimal(str(dash_before["total_expenditure"]))
        cur_before = Decimal(str(dash_before["current_month_expenditure"]))
        prev_before = Decimal(str(dash_before["previous_month_expenditure"]))
        mom_before = dash_before["mom_percentage_change"]
        recs_before = dash_before["total_cost_records"]
        print(f"  * Total Spend           : INR {spend_before:,.4f}")
        print(f"  * Latest Month Spend    : INR {cur_before:,.4f}")
        print(f"  * Preceding Month Spend : INR {prev_before:,.4f}")
        print(f"  * MoM Change (%)        : {mom_before}%")
        print(f"  * Total Cost Records    : {recs_before}")

        # ------------------------------------------------------------------
        # Step 6: Second CSV Import (Exact Same CSV)
        # ------------------------------------------------------------------
        print("\n[Step 6] Executing Second Import (Exact Same CSV File):")
        files_re = {"file": (f"test_run_{test_tag}.csv", csv_bytes, "text/csv")}
        second_res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers=headers,
            files=files_re,
            data={"cloud_account_id": str(test_account_id)},
        )
        assert second_res.status_code == 201, f"Second import failed: {second_res.text}"
        second_data = second_res.json()
        print(f"  * Ingestion Status : {second_data['status']}")
        print(f"  * Total Rows Input : {second_data['total_rows']}")
        print(f"  * Ingested Rows    : {second_data['ingested_rows']} (Expected: 0)")
        print(f"  * Duplicate Rows   : {second_data['duplicate_rows']} (Expected: 21)")
        print(f"  * Error Rows       : {second_data['error_rows']} (Expected: 2)")

        assert second_data["status"] == "COMPLETED"
        assert second_data["ingested_rows"] == 0
        assert second_data["duplicate_rows"] == 21
        assert second_data["error_rows"] == 2

        # ------------------------------------------------------------------
        # Step 7: Verify Database Record Counts Post-Reimport
        # ------------------------------------------------------------------
        print("\n[Step 7] Direct Database Inspection after Second Import:")
        async with session_factory() as session:
            cost_cnt_after_res = await session.execute(
                select(func.count(CostRecord.id)).where(CostRecord.organization_id == test_org_id)
            )
            db_cost_count_after = cost_cnt_after_res.scalar()

        print(f"  * cost_records count post-reimport: {db_cost_count_after} (Delta: {db_cost_count_after - db_cost_count})")
        assert db_cost_count_after == 20, "Idempotency failure: record count increased!"

        # ------------------------------------------------------------------
        # Step 8: Compare Dashboard Totals (Before vs After)
        # ------------------------------------------------------------------
        print("\n[Step 8] Comparing Dashboard Totals Before vs After Second Import:")
        dash_after_res = await client.get("/api/v1/costs/summary", headers=headers)
        assert dash_after_res.status_code == 200
        dash_after = dash_after_res.json()
        spend_after = Decimal(str(dash_after["total_expenditure"]))
        cur_after = Decimal(str(dash_after["current_month_expenditure"]))
        prev_after = Decimal(str(dash_after["previous_month_expenditure"]))
        mom_after = dash_after["mom_percentage_change"]
        recs_after = dash_after["total_cost_records"]

        print(f"  * Total Spend Match         : {spend_before} == {spend_after} -> {spend_before == spend_after}")
        print(f"  * Latest Month Spend Match   : {cur_before} == {cur_after} -> {cur_before == cur_after}")
        print(f"  * Preceding Month Spend Match: {prev_before} == {prev_after} -> {prev_before == prev_after}")
        print(f"  * MoM % Change Match        : {mom_before} == {mom_after} -> {mom_before == mom_after}")
        print(f"  * Total Records Match        : {recs_before} == {recs_after} -> {recs_before == recs_after}")

        assert spend_before == spend_after
        assert cur_before == cur_after
        assert prev_before == prev_after
        assert mom_before == mom_after
        assert recs_before == recs_after == 20

        # ------------------------------------------------------------------
        # Step 9: Verify FX Snapshot Math Against Trigger Invariant
        # ------------------------------------------------------------------
        print("\n[Step 9] Verifying FX Conversions against Trigger Invariant:")
        rec_list_res = await client.get("/api/v1/costs?page=1&page_size=100", headers=headers)
        items = rec_list_res.json()["items"]
        usd_checked = 0
        inr_checked = 0
        for item in items:
            orig = Decimal(str(item["original_cost_amount"]))
            conv = Decimal(str(item["converted_cost_amount"]))
            rate = Decimal(str(item["exchange_rate"]))
            expected_conv = round(orig * rate, 4)
            assert conv == expected_conv, f"FX conversion discrepancy: {conv} != {expected_conv}"

            if item["original_currency"] == "USD":
                assert rate == Decimal("83.500000")
                usd_checked += 1
            elif item["original_currency"] == "INR":
                assert rate == Decimal("1.000000")
                inr_checked += 1

        print(f"  * Validated {usd_checked} USD rows converted at 83.500000.")
        print(f"  * Validated {inr_checked} INR rows converted at 1.000000 identity rate.")
        assert usd_checked == 18
        assert inr_checked == 2

        # ------------------------------------------------------------------
        # Step 10: Verify Multi-Tenant Isolation
        # ------------------------------------------------------------------
        print("\n[Step 10] Verifying Multi-Tenant Isolation:")
        primary_token = create_access_token(
            user_id=uuid.UUID("aaaaaaaa-1111-0000-0000-000000000001"),
            org_id=PRIMARY_ORG_ID,
            role="SYSTEM_ADMIN",
            secret_key=settings.secret_key,
        )
        p_res = await client.get("/api/v1/costs?page=1&page_size=100", headers={"Authorization": f"Bearer {primary_token}"})
        p_items = p_res.json()["items"]
        for pi in p_items:
            assert pi["organization_id"] != str(test_org_id), "LEAKAGE: Primary Org saw test org records!"

        print(f"  * Checked {len(p_items)} Primary Org records; zero records leaked from test organization.")

        # ------------------------------------------------------------------
        # Step 11: Verify Transaction Rollback on Failure
        # ------------------------------------------------------------------
        print("\n[Step 11] Verifying Atomic Rollback Behavior on Persistence Failure:")
        fail_csv_bytes = generate_synthetic_csv(test_account_id, f"fail-{uuid.uuid4().hex[:6]}")
        with patch(
            "app.modules.costs.repository.CostRepository.bulk_insert_cost_records",
            side_effect=RuntimeError("Simulated database failure during bulk insert"),
        ):
            bad_upload = await client.post(
                "/api/v1/costs/ingest/csv",
                headers=headers,
                files={"file": ("fail_test.csv", fail_csv_bytes, "text/csv")},
                data={"cloud_account_id": str(test_account_id)},
            )
            assert bad_upload.status_code == 500, f"Expected 500 on simulated DB error, got {bad_upload.status_code}"
            print("  * Simulated persistence exception raised HTTP 500 as expected.")

        # Re-check database count to ensure zero partial/phantom records were left behind
        async with session_factory() as session:
            final_cnt_res = await session.execute(
                select(func.count(CostRecord.id)).where(CostRecord.organization_id == test_org_id)
            )
            final_db_count = final_cnt_res.scalar()

        print(f"  * Database record count after failure: {final_db_count} (Unchanged: {final_db_count == 20})")
        assert final_db_count == 20, "Rollback failed: phantom records found in database!"

    # ----------------------------------------------------------------------
    # Step 12: Safe Teardown
    # ----------------------------------------------------------------------
    print("\n[Step 12] Performing safe teardown of test organization...")
    async with session_factory() as session:
        await session.execute(delete(CostRecord).where(CostRecord.organization_id == test_org_id))
        await session.execute(delete(IngestionRowError).where(IngestionRowError.organization_id == test_org_id))
        await session.execute(delete(IngestionBatch).where(IngestionBatch.organization_id == test_org_id))
        await session.execute(delete(CloudAccount).where(CloudAccount.organization_id == test_org_id))
        await session.execute(delete(OrganizationMembership).where(OrganizationMembership.organization_id == test_org_id))
        # Note: audit_logs table is strictly append-only (trg_prevent_audit_logs_mutation).
        # We deactivate the test user and organization rather than deleting rows referenced by audit_logs.
        user_rec = await session.get(User, test_user_id)
        if user_rec:
            user_rec.is_active = False
        org_rec = await session.get(Organization, test_org_id)
        if org_rec:
            org_rec.is_active = False
        await session.commit()
    await engine.dispose()
    print("  * Test organization cleanly cleaned and deactivated. Existing finops_db demonstration data untouched.")

    print("\n" + "=" * 80)
    print("✅ M-05 FINAL IDEMPOTENCY & INTEGRITY VERIFICATION SUCCEEDED WITH 100% PASS RATE")
    print("=" * 80)


if __name__ == "__main__":
    asyncio.run(main())
