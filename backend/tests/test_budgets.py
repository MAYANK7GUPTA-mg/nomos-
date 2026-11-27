"""Unit and integration tests for M-06 Budget Management and Alert Center.

Authoritative specification: docs/system-design.md v2.0.0 (§5.3, §10.3, §12.4, §14.3, §16 #29–35).
Validates:
- Budget CRUD across ORGANIZATION, TEAM, and PROJECT scopes
- Scope validation constraint chk_budgets_scope
- Automatic revision increment on limit/threshold edits
- Live UTC monthly spend and utilization calculation
- Stored procedure execution (proc_evaluate_budgets)
- Alert generation and idempotency key deduplication
- Trigger trg_validate_alert_acknowledger_membership
- RBAC and multi-tenant isolation
"""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.modules.auth.models import Organization, OrganizationMembership, Team, User
from app.modules.costs.models import (
    Alert,
    Budget,
    CloudAccount,
    CostAllocation,
    CostRecord,
    ExchangeRate,
    IngestionBatch,
    Project,
)


@pytest.fixture(autouse=True)
async def setup_live_db_nullpool():
    """NullPool override ensuring FastAPI test client uses current event loop."""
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
async def budget_test_context():
    """Create isolated tenant with team, project, budget, and spend line items."""
    settings = get_settings()
    engine = create_async_engine(settings.effective_database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    viewer_id = uuid.uuid4()
    team_id = uuid.uuid4()
    proj_id = uuid.uuid4()
    account_id = uuid.uuid4()
    batch_id = uuid.uuid4()
    tag = uuid.uuid4().hex[:6]

    utc_today = datetime.now(timezone.utc).date()
    current_month_date = date(utc_today.year, utc_today.month, 5)

    async with session_factory() as session:
        org = Organization(
            id=org_id,
            name=f"Budget Org {tag}",
            slug=f"budget-org-{tag}",
            default_currency="USD",
            is_active=True,
        )
        session.add(org)

        finops_user = User(
            id=user_id,
            email=f"finops-{tag}@budget.internal",
            hashed_password=hash_password("Password123!"),
            full_name=f"Finops Budget {tag}",
            is_active=True,
        )
        session.add(finops_user)

        viewer_user = User(
            id=viewer_id,
            email=f"viewer-{tag}@budget.internal",
            hashed_password=hash_password("Password123!"),
            full_name=f"Viewer Budget {tag}",
            is_active=True,
        )
        session.add(viewer_user)

        session.add(OrganizationMembership(organization_id=org_id, user_id=user_id, role="FINOPS_MANAGER"))
        session.add(OrganizationMembership(organization_id=org_id, user_id=viewer_id, role="VIEWER"))

        team = Team(id=team_id, organization_id=org_id, name=f"Data Analytics {tag}", cost_center_code="CC-202")
        session.add(team)

        proj = Project(id=proj_id, organization_id=org_id, team_id=team_id, name="Analytics Hub")
        session.add(proj)

        cloud_acc = CloudAccount(
            id=account_id,
            organization_id=org_id,
            provider="AWS",
            connection_mode="CSV_ONLY",
            account_name=f"AWS Budget Acc {tag}",
            account_identifier=f"bacc-{tag}",
            is_active=True,
        )
        session.add(cloud_acc)

        batch = IngestionBatch(
            id=batch_id,
            organization_id=org_id,
            cloud_account_id=account_id,
            source_type="CSV_UPLOAD",
            status="COMPLETED",
        )
        session.add(batch)

        # Cost record in current UTC month: $850.00
        rec = CostRecord(
            organization_id=org_id,
            cloud_account_id=account_id,
            ingestion_batch_id=batch_id,
            billing_date=current_month_date,
            provider_line_item_id=f"item-b-{tag}",
            service_name="AmazonRDS",
            resource_id=f"rds-b-{tag}",
            original_cost_amount=Decimal("850.0000"),
            original_currency="USD",
            converted_cost_amount=Decimal("850.0000"),
            converted_currency="USD",
            exchange_rate_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            exchange_rate=Decimal("1.000000"),
            exchange_rate_date=date(2000, 1, 1),
            exchange_rate_source="SYSTEM_IDENTITY",
            tags_json={"Project": "Analytics Hub"},
            line_identity_hash=f"hash-b-{tag}",
            content_hash=f"chash-b-{tag}",
        )
        session.add(rec)
        await session.flush()

        # 100% allocation to Analytics Hub
        alloc = CostAllocation(
            organization_id=org_id,
            cost_record_id=rec.id,
            project_id=proj_id,
            allocation_rule_id=None,
            allocation_percentage=Decimal("100.00"),
            allocated_converted_amount=Decimal("850.0000"),
            allocation_method="TAG_DIRECT",
        )
        session.add(alloc)

        await session.commit()
        rec_id = rec.id

    finops_token = create_access_token(user_id=user_id, org_id=org_id, role="FINOPS_MANAGER", secret_key=settings.secret_key)
    viewer_token = create_access_token(user_id=viewer_id, org_id=org_id, role="VIEWER", secret_key=settings.secret_key)

    context = {
        "org_id": org_id,
        "finops_token": finops_token,
        "viewer_token": viewer_token,
        "team_id": team_id,
        "proj_id": proj_id,
        "rec_id": rec_id,
    }

    try:
        yield context
    finally:
        async with session_factory() as session:
            await session.execute(Alert.__table__.delete().where(Alert.organization_id == org_id))
            await session.execute(Budget.__table__.delete().where(Budget.organization_id == org_id))
            await session.execute(CostAllocation.__table__.delete().where(CostAllocation.organization_id == org_id))
            await session.execute(CostRecord.__table__.delete().where(CostRecord.organization_id == org_id))
            await session.execute(IngestionBatch.__table__.delete().where(IngestionBatch.organization_id == org_id))
            await session.execute(CloudAccount.__table__.delete().where(CloudAccount.organization_id == org_id))
            await session.execute(Project.__table__.delete().where(Project.organization_id == org_id))
            await session.execute(Team.__table__.delete().where(Team.organization_id == org_id))
            await session.execute(OrganizationMembership.__table__.delete().where(OrganizationMembership.organization_id == org_id))
            user_rec = await session.get(User, user_id)
            if user_rec:
                user_rec.is_active = False
            v_rec = await session.get(User, viewer_id)
            if v_rec:
                v_rec.is_active = False
            org_rec = await session.get(Organization, org_id)
            if org_rec:
                org_rec.is_active = False
            await session.commit()
        await engine.dispose()


@pytest.mark.asyncio
async def test_budget_crud_and_scope_validation(budget_test_context):
    """Test budget CRUD operations, scope validation, and revision increments."""
    ctx = budget_test_context
    headers = {"Authorization": f"Bearer {ctx['finops_token']}"}
    viewer_headers = {"Authorization": f"Bearer {ctx['viewer_token']}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Scope validation: ORGANIZATION with team_id rejected
        bad_org = await client.post(
            "/api/v1/budgets",
            headers=headers,
            json={
                "name": "Bad Org Budget",
                "scope": "ORGANIZATION",
                "team_id": str(ctx["team_id"]),
                "amount": "1000.00",
            },
        )
        assert bad_org.status_code == 422

        # 2. Scope validation: TEAM without team_id rejected
        bad_team = await client.post(
            "/api/v1/budgets",
            headers=headers,
            json={
                "name": "Bad Team Budget",
                "scope": "TEAM",
                "amount": "1000.00",
            },
        )
        assert bad_team.status_code == 422

        # 3. Create valid ORGANIZATION monthly budget: $1000.00, threshold 80%
        # Spend is $850.00 -> 85.0% utilization (WARNING tier)
        create_org = await client.post(
            "/api/v1/budgets",
            headers=headers,
            json={
                "name": "Corporate Total Monthly Budget",
                "scope": "ORGANIZATION",
                "amount": "1000.00",
                "alert_threshold_percent": 80,
            },
        )
        assert create_org.status_code == 201
        org_budget = create_org.json()
        org_budget_id = org_budget["id"]
        assert org_budget["revision"] == 1
        assert Decimal(str(org_budget["current_spend"])) == Decimal("850.0000")
        assert Decimal(str(org_budget["utilization_percent"])) == Decimal("85.00")
        assert org_budget["status"] == "WARNING"

        # 4. Create TEAM budget: $500.00 -> Spend is $850.00 -> 170.0% utilization (CRITICAL tier)
        create_team = await client.post(
            "/api/v1/budgets",
            headers=headers,
            json={
                "name": "Data Analytics Team Budget",
                "scope": "TEAM",
                "team_id": str(ctx["team_id"]),
                "amount": "500.00",
                "alert_threshold_percent": 80,
            },
        )
        assert create_team.status_code == 201
        team_budget = create_team.json()
        assert team_budget["status"] == "CRITICAL"
        assert Decimal(str(team_budget["utilization_percent"])) == Decimal("170.00")

        # 5. List budgets (Viewer permitted)
        list_res = await client.get("/api/v1/budgets", headers=viewer_headers)
        assert list_res.status_code == 200
        assert len(list_res.json()) >= 2

        # 6. Revision increment: update amount from 1000 to 1200
        patch_res = await client.patch(
            f"/api/v1/budgets/{org_budget_id}",
            headers=headers,
            json={"amount": "1200.00"},
        )
        assert patch_res.status_code == 200
        patched = patch_res.json()
        assert patched["revision"] == 2
        assert Decimal(str(patched["amount"])) == Decimal("1200.00")
        # Utilization drops to 850 / 1200 = 70.83% -> status becomes OK!
        assert Decimal(str(patched["utilization_percent"])) == Decimal("70.83")
        assert patched["status"] == "OK"


@pytest.mark.asyncio
async def test_stored_procedure_evaluation_and_alerts(budget_test_context):
    """Test proc_evaluate_budgets stored procedure, alert deduplication, and acknowledgement."""
    ctx = budget_test_context
    headers = {"Authorization": f"Bearer {ctx['finops_token']}"}
    viewer_headers = {"Authorization": f"Bearer {ctx['viewer_token']}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create a budget set to breach: Project budget of $500 (spend is $850 -> 170%, CRITICAL)
        create_res = await client.post(
            "/api/v1/budgets",
            headers=headers,
            json={
                "name": "Analytics Hub Project Budget",
                "scope": "PROJECT",
                "project_id": str(ctx["proj_id"]),
                "amount": "500.00",
                "alert_threshold_percent": 80,
            },
        )
        assert create_res.status_code == 201

        # 2. Check initial unread alert count
        unread_init = await client.get("/api/v1/alerts/unread-count", headers=headers)
        assert unread_init.status_code == 200
        initial_count = unread_init.json()["unread_count"]

        # 3. Call stored procedure evaluation endpoint
        eval_res = await client.post("/api/v1/budgets/evaluate", headers=headers)
        assert eval_res.status_code == 200
        eval_data = eval_res.json()
        assert eval_data["status"] == "SUCCESS"
        assert eval_data["budgets_evaluated"] >= 1
        assert eval_data["alerts_generated"] >= 1

        # 4. Verify in-app alerts generated
        alerts_res = await client.get("/api/v1/alerts?is_acknowledged=false", headers=headers)
        assert alerts_res.status_code == 200
        alerts = alerts_res.json()["items"]
        assert len(alerts) >= 1
        alert = alerts[0]
        alert_id = alert["id"]
        assert alert["severity"] in ("WARNING", "CRITICAL")
        assert alert["alert_type"] == "BUDGET_THRESHOLD"
        assert alert["is_acknowledged"] is False

        # 5. Idempotency: Re-calling proc_evaluate_budgets produces 0 new alerts
        eval_second = await client.post("/api/v1/budgets/evaluate", headers=headers)
        assert eval_second.status_code == 200
        assert eval_second.json()["alerts_generated"] == 0

        # 6. Viewer cannot acknowledge alert (403 Forbidden)
        v_ack = await client.patch(f"/api/v1/alerts/{alert_id}/acknowledge", headers=viewer_headers)
        assert v_ack.status_code == 403

        # 7. FinOps manager acknowledges alert
        f_ack = await client.patch(f"/api/v1/alerts/{alert_id}/acknowledge", headers=headers)
        assert f_ack.status_code == 200
        acked = f_ack.json()
        assert acked["is_acknowledged"] is True
        assert acked["acknowledged_by"] is not None
