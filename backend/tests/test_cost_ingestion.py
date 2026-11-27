"""Tests for cost CSV ingestion, validation, deduplication, and row error reporting.

Authoritative specification: docs/system-design.md v2.0.0 (§12.1, §12.2, §16, §18.1).
"""

import uuid
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token
from app.main import app

PRIMARY_ORG_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
SECONDARY_ORG_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")

ADMIN_PRIMARY_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000001")
MANAGER_PRIMARY_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000002")
VIEWER_PRIMARY_ID = uuid.UUID("aaaaaaaa-1111-0000-0000-000000000003")
ADMIN_SECONDARY_ID = uuid.UUID("bbbbbbbb-2222-0000-0000-000000000001")

AWS_PRIMARY_ACCOUNT_ID = uuid.UUID("00000007-1111-0000-0000-000000000001")


@pytest.fixture(autouse=True)
async def setup_live_db_nullpool():
    """Ensure dedicated NullPool engine to prevent event loop collision across async tests."""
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


def get_token(user_id: uuid.UUID, org_id: uuid.UUID, role: str) -> str:
    settings = get_settings()
    return create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=settings.secret_key,
    )


@pytest.mark.asyncio
async def test_csv_upload_requires_authentication():
    """Unauthenticated request must return 401."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        files = {"file": ("test.csv", b"dummy content", "text/csv")}
        res = await client.post("/api/v1/costs/ingest/csv", files=files)
        assert res.status_code == 401
        assert res.json()["error"]["code"] == "UNAUTHORIZED"


@pytest.mark.asyncio
async def test_csv_upload_viewer_forbidden():
    """VIEWER role must receive 403 Forbidden for CSV upload."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")
        files = {"file": ("test.csv", b"dummy content", "text/csv")}
        res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers={"Authorization": f"Bearer {token}"},
            files=files,
        )
        assert res.status_code == 403
        assert res.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.asyncio
async def test_csv_upload_missing_required_columns():
    """Missing required columns must return 422 with informative error."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(MANAGER_PRIMARY_ID, PRIMARY_ORG_ID, "FINOPS_MANAGER")
        bad_csv = "service_name,resource_id\nAmazonEC2,i-1234\n"
        files = {"file": ("bad.csv", bad_csv.encode("utf-8"), "text/csv")}
        res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers={"Authorization": f"Bearer {token}"},
            files=files,
        )
        assert res.status_code == 422
        body = res.json()
        assert "Missing required CSV column" in body["error"]["message"]


@pytest.mark.asyncio
async def test_csv_upload_and_deduplication():
    """FINOPS_MANAGER successfully uploads CSV with deduplication and error handling."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(MANAGER_PRIMARY_ID, PRIMARY_ORG_ID, "FINOPS_MANAGER")

        # Read sample dataset and customize item IDs with run-specific prefix for idempotency
        run_id = uuid.uuid4().hex[:8]
        with open("data/sample_billing.csv", "r", encoding="utf-8") as f:
            template_text = f.read()

        # Replace item- with run-specific prefix
        csv_text = template_text.replace("item-", f"run-{run_id}-")
        csv_data = csv_text.encode("utf-8")

        files = {"file": ("sample_billing.csv", csv_data, "text/csv")}
        data = {"cloud_account_id": str(AWS_PRIMARY_ACCOUNT_ID)}
        res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers={"Authorization": f"Bearer {token}"},
            files=files,
            data=data,
        )
        assert res.status_code == 201
        body = res.json()
        assert body["status"] == "COMPLETED"
        assert body["total_rows"] == 23
        assert body["error_rows"] == 2  # invalid-date and not-a-number
        assert body["duplicate_rows"] == 1  # 2nd copy of item-aws-ec2-inr-01
        assert body["ingested_rows"] == 20
        assert len(body["errors"]) == 2

        batch_id = body["batch_id"]

        # Check batch list endpoint
        batches_res = await client.get(
            "/api/v1/costs/ingest/batches",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert batches_res.status_code == 200
        batch_items = batches_res.json()
        assert len(batch_items) >= 1
        assert any(b["id"] == batch_id for b in batch_items)

        # Check batch errors endpoint
        errors_res = await client.get(
            f"/api/v1/costs/ingest/batches/{batch_id}/errors",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert errors_res.status_code == 200
        batch_errors = errors_res.json()
        assert len(batch_errors) == 2
        assert any("billing_date" in e["error_message"] for e in batch_errors)
        assert any("original_cost_amount" in e["error_message"] for e in batch_errors)

        # Second upload of the exact same CSV: all previously ingested rows should now be detected as duplicates
        files_re = {"file": ("sample_billing.csv", csv_data, "text/csv")}
        res_re = await client.post(
            "/api/v1/costs/ingest/csv",
            headers={"Authorization": f"Bearer {token}"},
            files=files_re,
            data=data,
        )
        assert res_re.status_code == 201
        body_re = res_re.json()
        assert body_re["status"] == "COMPLETED"
        assert body_re["total_rows"] == 23
        assert body_re["ingested_rows"] == 0  # all already present
        assert body_re["duplicate_rows"] == 21  # 20 previous + 1 internal duplicate
        assert body_re["error_rows"] == 2


@pytest.mark.asyncio
async def test_tenant_isolation_on_cost_ingestion_batches():
    """Secondary tenant cannot see Primary tenant's ingestion batches or errors."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        primary_token = get_token(ADMIN_PRIMARY_ID, PRIMARY_ORG_ID, "SYSTEM_ADMIN")
        secondary_token = get_token(ADMIN_SECONDARY_ID, SECONDARY_ORG_ID, "SYSTEM_ADMIN")

        # Get primary batches
        p_res = await client.get(
            "/api/v1/costs/ingest/batches",
            headers={"Authorization": f"Bearer {primary_token}"},
        )
        assert p_res.status_code == 200
        p_batches = p_res.json()
        assert len(p_batches) >= 1
        primary_batch_id = p_batches[0]["id"]

        # Secondary tenant querying batches: should not see primary batches
        s_res = await client.get(
            "/api/v1/costs/ingest/batches",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert s_res.status_code == 200
        s_batches = s_res.json()
        for b in s_batches:
            assert b["organization_id"] == str(SECONDARY_ORG_ID)
            assert b["id"] != primary_batch_id

        # Secondary tenant attempting IDOR on primary batch errors: returns 404
        s_err_res = await client.get(
            f"/api/v1/costs/ingest/batches/{primary_batch_id}/errors",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert s_err_res.status_code == 404


@pytest.mark.asyncio
async def test_delete_ingestion_batch_and_reupload_cleanly():
    """Deleting a CSV batch removes its cost records and errors, enforces RBAC/tenant isolation, and permits re-upload."""
    transport = ASGITransport(app=app)
    unique_tag = uuid.uuid4().hex[:8]
    csv_text = (
        "billing_date,service_name,resource_id,original_cost_amount,original_currency,provider_line_item_id\n"
        f"2026-11-10,AmazonEC2,i-deltest-{unique_tag},25.0000,USD,del-item-{unique_tag}\n"
        "bad-date,AmazonEC2,i-delerr,10.0000,USD,del-err-01\n"
    )

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        manager_token = get_token(MANAGER_PRIMARY_ID, PRIMARY_ORG_ID, "FINOPS_MANAGER")
        viewer_token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")
        secondary_token = get_token(ADMIN_SECONDARY_ID, SECONDARY_ORG_ID, "SYSTEM_ADMIN")

        up_res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers={"Authorization": f"Bearer {manager_token}"},
            files={"file": (f"delete_test_{unique_tag}.csv", csv_text.encode("utf-8"), "text/csv")},
            data={"cloud_account_id": str(AWS_PRIMARY_ACCOUNT_ID)},
        )
        assert up_res.status_code == 201
        batch_id = up_res.json()["batch_id"]
        assert up_res.json()["ingested_rows"] == 1
        assert up_res.json()["error_rows"] == 1

        # VIEWER cannot delete batches
        v_del = await client.delete(
            f"/api/v1/costs/ingest/batches/{batch_id}",
            headers={"Authorization": f"Bearer {viewer_token}"},
        )
        assert v_del.status_code == 403

        # Secondary tenant cannot delete primary tenant batch
        s_del = await client.delete(
            f"/api/v1/costs/ingest/batches/{batch_id}",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert s_del.status_code == 404

        # Owner/Manager can remove the uploaded batch
        del_res = await client.delete(
            f"/api/v1/costs/ingest/batches/{batch_id}",
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        assert del_res.status_code == 200
        del_body = del_res.json()
        assert del_body["batch_id"] == batch_id
        assert del_body["deleted_cost_records"] == 1

        # Batch is no longer listed
        list_res = await client.get(
            "/api/v1/costs/ingest/batches",
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        assert list_res.status_code == 200
        assert all(b["id"] != batch_id for b in list_res.json())

        # Re-uploading the same CSV should ingest cleanly again (dedup keys were removed)
        reup_res = await client.post(
            "/api/v1/costs/ingest/csv",
            headers={"Authorization": f"Bearer {manager_token}"},
            files={"file": (f"delete_test_{unique_tag}.csv", csv_text.encode("utf-8"), "text/csv")},
            data={"cloud_account_id": str(AWS_PRIMARY_ACCOUNT_ID)},
        )
        assert reup_res.status_code == 201
        assert reup_res.json()["ingested_rows"] == 1
        reup_batch_id = reup_res.json()["batch_id"]

        # Clean up test batch
        cleanup_res = await client.delete(
            f"/api/v1/costs/ingest/batches/{reup_batch_id}",
            headers={"Authorization": f"Bearer {manager_token}"},
        )
        assert cleanup_res.status_code == 200
