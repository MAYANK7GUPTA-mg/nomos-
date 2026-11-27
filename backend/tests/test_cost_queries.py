"""Tests for cost analytics queries, KPIs, filters, pagination, and multi-tenant isolation.

Authoritative specification: docs/system-design.md v2.0.0 (§16, §18.1).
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
async def test_cost_records_pagination_and_filters():
    """Viewer can query paginated cost records with filters."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")

        # 1. Base paginated query
        res = await client.get(
            "/api/v1/costs?page=1&page_size=10",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        body = res.json()
        assert "items" in body
        assert "total" in body
        assert body["page"] == 1
        assert body["page_size"] == 10
        assert len(body["items"]) <= 10

        # Verify all returned records belong to Primary Organization
        for item in body["items"]:
            assert item["organization_id"] == str(PRIMARY_ORG_ID)
            assert item["converted_currency"] == "INR"

        # 2. Service name filter
        ec2_res = await client.get(
            "/api/v1/costs?service_name=AmazonEC2",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert ec2_res.status_code == 200
        ec2_body = ec2_res.json()
        assert all("AmazonEC2" in item["service_name"] for item in ec2_body["items"])

        # 3. Date range filter
        date_res = await client.get(
            "/api/v1/costs?start_date=2024-02-01&end_date=2024-02-28",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert date_res.status_code == 200
        date_body = date_res.json()
        assert all("2024-02" in item["billing_date"] for item in date_body["items"])


@pytest.mark.asyncio
async def test_cost_summary_kpis():
    """Summary endpoint computes executive KPIs with currency and MoM change."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")
        res = await client.get(
            "/api/v1/costs/summary",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        body = res.json()
        assert "total_expenditure" in body
        assert "current_month_expenditure" in body
        assert "previous_month_expenditure" in body
        assert "mom_percentage_change" in body
        assert "total_cost_records" in body
        assert "active_cloud_accounts" in body
        assert "total_ingestion_batches" in body
        assert body["currency"] == "INR"
        assert body["total_cost_records"] >= 20
        assert body["active_cloud_accounts"] >= 2


@pytest.mark.asyncio
async def test_monthly_spending_trends():
    """Monthly trends endpoint returns time-ordered spending aggregated by month."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")
        res = await client.get(
            "/api/v1/costs/trends/monthly",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        body = res.json()
        assert isinstance(body, list)
        assert len(body) >= 1
        months = [item["billing_month"] for item in body]
        assert months == sorted(months)  # Check chronological order
        for item in body:
            assert float(item["total_spend"]) > 0
            assert item["currency"] == "INR"


@pytest.mark.asyncio
async def test_service_spending_breakdown():
    """Service breakdown endpoint aggregates spending slices by cloud service."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")
        res = await client.get(
            "/api/v1/costs/breakdown/service",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        body = res.json()
        assert isinstance(body, list)
        assert len(body) >= 1
        # Check percentage calculation
        total_pct = sum(item["percentage"] for item in body)
        assert 99.0 <= total_pct <= 101.0  # Sum of percentages around 100%


@pytest.mark.asyncio
async def test_team_and_project_spending_breakdown():
    """Team and project breakdowns aggregate spending slices."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")

        # Team breakdown
        team_res = await client.get(
            "/api/v1/costs/breakdown/team",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert team_res.status_code == 200
        teams = team_res.json()
        assert isinstance(teams, list)
        assert len(teams) >= 1

        # Project breakdown
        proj_res = await client.get(
            "/api/v1/costs/breakdown/project",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert proj_res.status_code == 200
        projs = proj_res.json()
        assert isinstance(projs, list)


@pytest.mark.asyncio
async def test_cloud_accounts_list():
    """Cloud accounts endpoint returns active provider accounts scoped to tenant."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        token = get_token(VIEWER_PRIMARY_ID, PRIMARY_ORG_ID, "VIEWER")
        res = await client.get(
            "/api/v1/costs/cloud-accounts",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert res.status_code == 200
        accounts = res.json()
        assert len(accounts) >= 2
        for acc in accounts:
            assert acc["organization_id"] == str(PRIMARY_ORG_ID)
            assert acc["provider"] in ("AWS", "AZURE")
            assert acc["is_active"] is True


@pytest.mark.asyncio
async def test_tenant_isolation_on_cost_records():
    """Secondary tenant cannot see Primary tenant's cost records or summary spend."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        secondary_token = get_token(ADMIN_SECONDARY_ID, SECONDARY_ORG_ID, "SYSTEM_ADMIN")

        # Secondary tenant costs
        res = await client.get(
            "/api/v1/costs",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert res.status_code == 200
        body = res.json()
        # All records must belong strictly to Secondary tenant
        for item in body["items"]:
            assert item["organization_id"] == str(SECONDARY_ORG_ID)
            assert item["organization_id"] != str(PRIMARY_ORG_ID)

        # Secondary tenant summary
        sum_res = await client.get(
            "/api/v1/costs/summary",
            headers={"Authorization": f"Bearer {secondary_token}"},
        )
        assert sum_res.status_code == 200
        sum_body = sum_res.json()
        assert sum_body["currency"] == "USD"
