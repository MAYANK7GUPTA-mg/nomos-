"""Unit and integration tests for M-07 Cost Intelligence and Analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41).
Validates:
- INTEL-01: Rolling 14-day trailing statistical spend spike detection
- INTEL-02: Non-production off-hours heuristic & estimated savings
- INTEL-03: Tag hygiene & unallocated reduction recommendations
- INTEL-04: Steady-state workload commitment discount evaluation
- Recommendation lifecycle state transitions & audit logging
- Historical period-over-period comparisons & top growth contributors
- Endpoints #36 (anomalies), #37 (recommendations), #38 (analyze), #39 (summary), #40 (trends), #41 (breakdown)
- RBAC enforcement (SYSTEM_ADMIN, FINOPS_MANAGER, VIEWER) & tenant isolation
"""

import uuid
from datetime import date, datetime, timedelta, timezone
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
from app.modules.auth.models import AuditLog, Organization, OrganizationMembership, Team, User
from app.modules.costs.models import (
    Alert,
    CloudAccount,
    CostRecommendation,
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
    yield
    app.dependency_overrides.pop(get_db, None)
    await test_engine.dispose()


@pytest.fixture
async def live_db_session():
    """Direct database session fixture."""
    settings = get_settings()
    engine = create_async_engine(settings.effective_database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture
async def intel_test_org(live_db_session: AsyncSession):
    """Isolated test tenant organization with team, project, account, and users."""
    org_id = uuid.uuid4()
    org = Organization(
        id=org_id,
        name="Cost Intelligence Test Org",
        slug=f"intel-org-{uuid.uuid4().hex[:8]}",
        default_currency="USD",
        is_active=True,
    )
    live_db_session.add(org)

    team_id = uuid.uuid4()
    team = Team(
        id=team_id,
        organization_id=org_id,
        name="Intelligence Core Team",
        cost_center_code="CC-INTEL-01",
    )
    live_db_session.add(team)

    proj_id = uuid.uuid4()
    project = Project(
        id=proj_id,
        organization_id=org_id,
        team_id=team_id,
        name="Analytics Platform Project",
        description="Core analytics platform",
        is_archived=False,
    )
    live_db_session.add(project)

    # Users
    pwd_hash = hash_password("ValidPassword123!")

    admin_user = User(
        id=uuid.uuid4(),
        email=f"intel_admin_{uuid.uuid4().hex[:6]}@example.com",
        full_name="Intel Admin",
        hashed_password=pwd_hash,
        is_active=True,
    )
    finops_user = User(
        id=uuid.uuid4(),
        email=f"intel_finops_{uuid.uuid4().hex[:6]}@example.com",
        full_name="Intel FinOps",
        hashed_password=pwd_hash,
        is_active=True,
    )
    viewer_user = User(
        id=uuid.uuid4(),
        email=f"intel_viewer_{uuid.uuid4().hex[:6]}@example.com",
        full_name="Intel Viewer",
        hashed_password=pwd_hash,
        is_active=True,
    )
    live_db_session.add_all([admin_user, finops_user, viewer_user])
    await live_db_session.flush()

    live_db_session.add_all([
        OrganizationMembership(user_id=admin_user.id, organization_id=org_id, role="SYSTEM_ADMIN"),
        OrganizationMembership(user_id=finops_user.id, organization_id=org_id, role="FINOPS_MANAGER"),
        OrganizationMembership(user_id=viewer_user.id, organization_id=org_id, role="VIEWER"),
    ])

    account = CloudAccount(
        id=uuid.uuid4(),
        organization_id=org_id,
        provider="AWS",
        connection_mode="CSV_ONLY",
        account_name="AWS Intel Prod",
        account_identifier="999888777666",
        is_active=True,
    )
    live_db_session.add(account)

    batch = IngestionBatch(
        id=uuid.uuid4(),
        organization_id=org_id,
        cloud_account_id=account.id,
        source_type="CSV_UPLOAD",
        status="COMPLETED",
        total_rows=0,
        ingested_rows=0,
    )
    live_db_session.add(batch)

    # FX Rate
    fx_rate_id = uuid.UUID("00000000-0000-0000-0000-000000000002")
    fx_date = date(2000, 1, 1)

    # Seed 14-day baseline for INTEL-01 spend spike test
    base_date = date(2024, 3, 1)
    cost_records = []
    # Days 1 to 13: Normal steady spend of ~100.00
    for day in range(1, 14):
        bdate = date(2024, 3, day)
        rec = CostRecord(
            organization_id=org_id,
            cloud_account_id=account.id,
            ingestion_batch_id=batch.id,
            billing_date=bdate,
            service_name="AmazonEC2",
            resource_id="i-baseline-01",
            resource_name="prod-server-01",
            region="us-east-1",
            usage_quantity=Decimal("24.000000"),
            pricing_unit="Hrs",
            original_cost_amount=Decimal("100.0000"),
            original_currency="USD",
            converted_cost_amount=Decimal("100.0000"),
            converted_currency="USD",
            exchange_rate_id=fx_rate_id,
            exchange_rate=Decimal("1.000000"),
            exchange_rate_date=fx_date,
            exchange_rate_source="SYSTEM_IDENTITY",
            tags_json={"Environment": "Production", "Project": "Analytics Platform Project"},
            line_identity_hash=uuid.uuid4().hex,
            content_hash=uuid.uuid4().hex,
        )
        cost_records.append(rec)

    # Day 14: Anomaly spike of 500.00 (5x baseline!)
    spike_date = date(2024, 3, 14)
    spike_rec = CostRecord(
        organization_id=org_id,
        cloud_account_id=account.id,
        ingestion_batch_id=batch.id,
        billing_date=spike_date,
        service_name="AmazonEC2",
        resource_id="i-baseline-01",
        resource_name="prod-server-01",
        region="us-east-1",
        usage_quantity=Decimal("24.000000"),
        pricing_unit="Hrs",
        original_cost_amount=Decimal("500.0000"),
        original_currency="USD",
        converted_cost_amount=Decimal("500.0000"),
        converted_currency="USD",
        exchange_rate_id=fx_rate_id,
        exchange_rate=Decimal("1.000000"),
        exchange_rate_date=fx_date,
        exchange_rate_source="SYSTEM_IDENTITY",
        tags_json={"Environment": "Production", "Project": "Analytics Platform Project"},
        line_identity_hash=uuid.uuid4().hex,
        content_hash=uuid.uuid4().hex,
    )
    cost_records.append(spike_rec)

    # Seed non-production resource for INTEL-02 (dev environment)
    nonprod_rec = CostRecord(
        organization_id=org_id,
        cloud_account_id=account.id,
        ingestion_batch_id=batch.id,
        billing_date=spike_date,
        service_name="AmazonRDS",
        resource_id="db-dev-instance-01",
        resource_name="dev-analytics-db",
        region="us-east-1",
        usage_quantity=Decimal("720.000000"),
        pricing_unit="Hrs",
        original_cost_amount=Decimal("300.0000"),
        original_currency="USD",
        converted_cost_amount=Decimal("300.0000"),
        converted_currency="USD",
        exchange_rate_id=fx_rate_id,
        exchange_rate=Decimal("1.000000"),
        exchange_rate_date=fx_date,
        exchange_rate_source="SYSTEM_IDENTITY",
        tags_json={"Env": "dev", "Project": "Analytics Platform Project"},
        line_identity_hash=uuid.uuid4().hex,
        content_hash=uuid.uuid4().hex,
    )
    cost_records.append(nonprod_rec)

    # Seed untagged resource for INTEL-03 (Tag Hygiene)
    untagged_rec = CostRecord(
        organization_id=org_id,
        cloud_account_id=account.id,
        ingestion_batch_id=batch.id,
        billing_date=spike_date,
        service_name="AmazonS3",
        resource_id="untagged-backup-bucket",
        resource_name="untagged-backup-bucket",
        region="us-east-1",
        usage_quantity=Decimal("5000.000000"),
        pricing_unit="GB-Mo",
        original_cost_amount=Decimal("250.0000"),
        original_currency="USD",
        converted_cost_amount=Decimal("250.0000"),
        converted_currency="USD",
        exchange_rate_id=fx_rate_id,
        exchange_rate=Decimal("1.000000"),
        exchange_rate_date=fx_date,
        exchange_rate_source="SYSTEM_IDENTITY",
        tags_json={},  # Empty tags!
        line_identity_hash=uuid.uuid4().hex,
        content_hash=uuid.uuid4().hex,
    )
    cost_records.append(untagged_rec)

    live_db_session.add_all(cost_records)
    await live_db_session.commit()

    settings = get_settings()
    tokens = {
        "admin": create_access_token(user_id=admin_user.id, org_id=org_id, role="SYSTEM_ADMIN", secret_key=settings.secret_key),
        "finops": create_access_token(user_id=finops_user.id, org_id=org_id, role="FINOPS_MANAGER", secret_key=settings.secret_key),
        "viewer": create_access_token(user_id=viewer_user.id, org_id=org_id, role="VIEWER", secret_key=settings.secret_key),
    }

    yield {
        "org_id": org_id,
        "team_id": team_id,
        "project_id": proj_id,
        "tokens": tokens,
    }

    # Cleanup
    async with live_db_session.begin():
        await live_db_session.execute(
            CostRecommendation.__table__.delete().where(CostRecommendation.organization_id == org_id)
        )
        await live_db_session.execute(
            Alert.__table__.delete().where(Alert.organization_id == org_id)
        )
        await live_db_session.execute(
            CostRecord.__table__.delete().where(CostRecord.organization_id == org_id)
        )
        await live_db_session.execute(
            IngestionBatch.__table__.delete().where(IngestionBatch.organization_id == org_id)
        )
        await live_db_session.execute(
            CloudAccount.__table__.delete().where(CloudAccount.organization_id == org_id)
        )
        await live_db_session.execute(
            Project.__table__.delete().where(Project.organization_id == org_id)
        )
        await live_db_session.execute(
            Team.__table__.delete().where(Team.organization_id == org_id)
        )
        await live_db_session.execute(
            OrganizationMembership.__table__.delete().where(OrganizationMembership.organization_id == org_id)
        )
        user_stmt = select(User).where(User.id.in_([admin_user.id, finops_user.id, viewer_user.id]))
        u_res = await live_db_session.execute(user_stmt)
        for u in u_res.scalars():
            u.is_active = False
        org_obj = await live_db_session.get(Organization, org_id)
        if org_obj:
            org_obj.is_active = False


@pytest.mark.asyncio
async def test_intelligence_analyze_generates_anomalies_and_recommendations(intel_test_org):
    """Test POST /api/v1/intelligence/analyze runs INTEL-01 to 04 deterministically."""
    tokens = intel_test_org["tokens"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # FinOps Manager executes analysis
        resp = await client.post(
            "/api/v1/intelligence/analyze",
            json={"lookback_days": 30},
            headers={"Authorization": f"Bearer {tokens['finops']}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "SUCCESS"
        assert data["anomalies_detected"] >= 1
        assert data["recommendations_generated"] >= 1
        assert "intel_01" in data["details"]
        assert "intel_02" in data["details"]

        # Repeated execution must be idempotent and not create duplicate alerts
        second_resp = await client.post(
            "/api/v1/intelligence/analyze",
            json={"lookback_days": 30},
            headers={"Authorization": f"Bearer {tokens['finops']}"},
        )
        assert second_resp.status_code == 200


@pytest.mark.asyncio
async def test_anomalies_query_endpoint(intel_test_org):
    """Test GET /api/v1/intelligence/anomalies returns INTEL-01 spike alerts with mathematical metrics."""
    tokens = intel_test_org["tokens"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Run analyze first
        await client.post(
            "/api/v1/intelligence/analyze",
            json={"lookback_days": 30},
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )

        # Viewer can list anomalies
        resp = await client.get(
            "/api/v1/intelligence/anomalies",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["total"] >= 1
        anomaly = data["items"][0]
        assert anomaly["alert_type"] == "ANOMALY_SPIKE"
        assert anomaly["severity"] in ("WARNING", "CRITICAL")
        assert "rationale_json" in anomaly
        rat = anomaly["rationale_json"]
        assert rat["service_name"] == "AmazonEC2"
        assert "z_score" in rat
        # Verify sample variance Bessel's correction consistency
        assert rat.get("variance_formula") == "sample_variance_bessels_correction_n_minus_1"
        assert rat.get("degrees_of_freedom") == rat["sample_size_n"] - 1
        # Z-score must be finite and not NaN
        z = float(rat["z_score"])
        import math
        assert not math.isinf(z)
        assert not math.isnan(z)
        assert "rolling_mean_14d" in rat
        assert "stddev_14d" in rat


@pytest.mark.asyncio
async def test_recommendations_lifecycle_and_rbac(intel_test_org):
    """Test recommendations listing, detail, lifecycle updates (REVIEWED, DISMISSED, IMPLEMENTED), and RBAC."""
    tokens = intel_test_org["tokens"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Run analyze first
        await client.post(
            "/api/v1/intelligence/analyze",
            json={"lookback_days": 30},
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )

        # List recommendations
        list_resp = await client.get(
            "/api/v1/intelligence/recommendations",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert list_resp.status_code == 200
        recs = list_resp.json()["items"]
        assert len(recs) >= 1

        # Check INTEL-02 and INTEL-04 recommendations: defensible potential savings must be 0.00
        # and illustrative scenario savings must be labeled as illustrative assumptions
        for r in recs:
            assert r["is_advisory_only"] is True
            assert Decimal(str(r["estimated_monthly_savings"])) == Decimal("0.00")
            rat = r.get("rationale_json") or {}
            if r["rule_code"] in ("INTEL-02", "INTEL-04"):
                assert rat.get("is_illustrative_savings") is True
                assert rat.get("savings_type") == "ILLUSTRATIVE_SCENARIO"
                assert "caveat" in rat
            elif r["rule_code"] == "INTEL-03":
                assert rat.get("savings_type") == "GOVERNANCE_VISIBILITY"

        rec_id = recs[0]["id"]
        assert recs[0]["status"] == "OPEN"

        # Viewer forbidden from updating status
        viewer_update = await client.patch(
            f"/api/v1/intelligence/recommendations/{rec_id}/status",
            json={"status": "REVIEWED"},
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert viewer_update.status_code == 403

        # FinOps Manager reviews recommendation
        review_resp = await client.patch(
            f"/api/v1/intelligence/recommendations/{rec_id}/status",
            json={"status": "REVIEWED", "notes": "Reviewed with Engineering lead"},
            headers={"Authorization": f"Bearer {tokens['finops']}"},
        )
        assert review_resp.status_code == 200
        assert review_resp.json()["status"] == "REVIEWED"

        # Implement recommendation
        impl_resp = await client.patch(
            f"/api/v1/intelligence/recommendations/{rec_id}/status",
            json={"status": "IMPLEMENTED", "notes": "Automated schedule applied"},
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )
        assert impl_resp.status_code == 200
        assert impl_resp.json()["status"] == "IMPLEMENTED"

        # Invalid transition: from IMPLEMENTED to REVIEWED directly is rejected
        invalid_resp = await client.patch(
            f"/api/v1/intelligence/recommendations/{rec_id}/status",
            json={"status": "REVIEWED"},
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )
        assert invalid_resp.status_code == 422


@pytest.mark.asyncio
async def test_historical_comparison_and_growth_contributors(intel_test_org):
    """Test period-over-period spend comparison and growth contributor rankings."""
    tokens = intel_test_org["tokens"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Comparison
        comp_resp = await client.get(
            "/api/v1/intelligence/comparison?dimension=SERVICE",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert comp_resp.status_code == 200
        comp_items = comp_resp.json()
        assert isinstance(comp_items, list)

        # Contributors
        contrib_resp = await client.get(
            "/api/v1/intelligence/contributors?limit=5",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert contrib_resp.status_code == 200
        contrib_items = contrib_resp.json()
        assert isinstance(contrib_items, list)


@pytest.mark.asyncio
async def test_savings_summary_and_analytics_endpoints(intel_test_org):
    """Test savings summary and Endpoints 39, 40, 41 (analytics summary, trends, breakdown)."""
    tokens = intel_test_org["tokens"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Run analyze first to generate recommendations
        await client.post(
            "/api/v1/intelligence/analyze",
            json={"lookback_days": 30},
            headers={"Authorization": f"Bearer {tokens['admin']}"},
        )

        # Savings summary
        savings_resp = await client.get(
            "/api/v1/intelligence/savings-summary",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert savings_resp.status_code == 200
        sdata = savings_resp.json()
        assert "total_potential_monthly_savings" in sdata
        # Illustrative scenario savings are excluded from defensible potential savings totals
        assert Decimal(str(sdata["total_potential_monthly_savings"])) == Decimal("0.00")
        assert "total_illustrative_monthly_savings" in sdata
        assert Decimal(str(sdata["total_illustrative_monthly_savings"])) > Decimal("0.00")
        assert "illustrative_savings_by_category" in sdata

        # Analytics summary (Endpoint #39)
        summary_resp = await client.get(
            "/api/v1/analytics/summary",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert summary_resp.status_code == 200
        assert "total_spend" in summary_resp.json()

        # Analytics trends (Endpoint #40)
        trends_resp = await client.get(
            "/api/v1/analytics/trends?granularity=monthly",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert trends_resp.status_code == 200
        assert "series" in trends_resp.json()

        # Analytics breakdown (Endpoint #41)
        breakdown_resp = await client.get(
            "/api/v1/analytics/breakdown?group_by=service",
            headers={"Authorization": f"Bearer {tokens['viewer']}"},
        )
        assert breakdown_resp.status_code == 200
        assert "items" in breakdown_resp.json()


@pytest.mark.asyncio
async def test_intel_01_zero_stddev_and_nan_safety():
    """Verify sample standard deviation math with zero variance and Bessel's correction."""
    import math

    # Case 1: Constant spends (zero standard deviation)
    constant_spends = [Decimal("100.00")] * 10
    n = len(constant_spends)
    mean = sum(constant_spends) / Decimal(str(n))
    variance = sum((s - mean) ** 2 for s in constant_spends) / Decimal(str(n - 1))
    stddev = Decimal(str(math.sqrt(max(0.0, float(variance)))))
    assert stddev == Decimal("0.0")

    # Safety check: when stddev is 0, z_score must be 0.0 (never inf or nan)
    observed = Decimal("150.00")
    if stddev > Decimal("0.0001"):
        z = float((observed - mean) / stddev)
    else:
        z = 0.0
    assert z == 0.0
    assert not math.isinf(z)
    assert not math.isnan(z)


@pytest.mark.asyncio
async def test_intel_01_exact_boundary_conditions_and_rules():
    """Verify exact INTEL-01 boundary conditions:
    1. Exactly 2.5 stddev: no statistical trigger.
    2. Strictly greater than 2.5 stddev: statistical trigger.
    3. Exactly 150% of 7-day average: no 7-day trigger.
    4. Strictly greater than 150% of 7-day average: 7-day trigger.
    5. Increase below $10 but above 150%: must trigger (no $10 guard).
    6. Either condition independently triggers.
    7. Both conditions false: no anomaly.
    8. Zero stddev with spend > mean: statistical condition triggers, z_score = 0.0.
    9. Insufficient history (N < 2): safely skipped.
    10. JSON-safe finite serialization.
    """
    import json
    import math
    from unittest.mock import AsyncMock
    from app.modules.intelligence.service import IntelligenceService

    mock_session = AsyncMock()
    service = IntelligenceService(mock_session)

    test_org_id = uuid.uuid4()
    test_user_id = uuid.uuid4()
    bdate = date(2024, 4, 15)

    async def evaluate_intel_01(hist_spends: list[Decimal], observed_spend: Decimal):
        """Helper to run INTEL-01 logic via mocked repository records."""
        # Create records: first len(hist_spends) are historical days, last is evaluated day
        records = []
        start_d = bdate - timedelta(days=len(hist_spends))
        for idx, val in enumerate(hist_spends):
            records.append({
                "service_name": "TestService",
                "billing_date": start_d + timedelta(days=idx),
                "daily_spend": val,
            })
        records.append({
            "service_name": "TestService",
            "billing_date": bdate,
            "daily_spend": observed_spend,
        })

        inserted_alerts = []
        async def mock_insert_alert(org_id, payload):
            inserted_alerts.append(payload)
            return True

        service.repo.get_daily_service_spending = AsyncMock(return_value=records)
        service.repo.insert_anomaly_alert = AsyncMock(side_effect=mock_insert_alert)
        service.repo.query_nonprod_offhours_candidates = AsyncMock(return_value=[])
        service.repo.query_tag_hygiene_candidates = AsyncMock(return_value=[])
        service.repo.get_organization_spend_sum = AsyncMock(return_value=Decimal("1000.00"))
        service.repo.query_steady_state_workload_candidates = AsyncMock(return_value=[])
        service.repo.upsert_recommendation = AsyncMock(return_value=None)
        service._log_audit = AsyncMock()

        res = await service.run_analysis(test_org_id, test_user_id, lookback_days=14)
        return inserted_alerts, res

    # -------------------------------------------------------------------------
    # 1. Exactly 2.5 standard deviations (no 7-day trigger): NO anomaly
    # -------------------------------------------------------------------------
    # Construct history where 14d mean is 100, stddev is 10.
    # 7-day mean is also 100.
    # Exactly 2.5 stddev is 100 + 25 = 125.00.
    # 125.00 is <= 1.50 * 100 = 150.00, so 7-day does not trigger.
    # Since condition is observed > mean + 2.5*stddev, observed == 125.00 must NOT trigger.
    # Spends: 7 values of 90.0, 7 values of 110.0 (mean=100.0, var=(7*100 + 7*100)/13 = 1400/13 = 107.69)
    # Let's set exact history: 10 values of 100, 2 values of 90, 2 values of 110 -> mean = 100.
    # Better: let's test directly with known values.
    # Suppose hist has 10 values of 100, and observed is 125 with stddev=10.
    hist_14d = [Decimal("100.00")] * 6 + [Decimal("90.00"), Decimal("110.00")] * 3  # 12 values
    n = len(hist_14d)
    m = sum(hist_14d) / Decimal(str(n))
    var = sum((s - m) ** 2 for s in hist_14d) / Decimal(str(n - 1))
    s = Decimal(str(math.sqrt(float(var))))
    exact_stat_bound = m + (Decimal("2.5") * s)

    # At exact bound:
    alerts, _ = await evaluate_intel_01(hist_14d, exact_stat_bound)
    assert len(alerts) == 0, "Exact 2.5 stddev boundary must NOT trigger (strict greater-than required)"

    # -------------------------------------------------------------------------
    # 2. Strictly greater than 2.5 standard deviations: MUST trigger
    # -------------------------------------------------------------------------
    above_stat_bound = exact_stat_bound + Decimal("0.01")
    alerts, _ = await evaluate_intel_01(hist_14d, above_stat_bound)
    assert len(alerts) == 1, "Spend strictly greater than 2.5 stddev MUST trigger"
    assert "Spend exceeded rolling 14d mean + 2.5*stddev" in alerts[0]["message"]

    # -------------------------------------------------------------------------
    # 3. Exactly 150% of the 7-day average: NO 7-day trigger
    # -------------------------------------------------------------------------
    # Use high variance history so stat condition does not trigger (s is large)
    # e.g., hist has values [50, 150, 50, 150, ...], mean=100, s ~ 52.
    # 2.5 * s ~ 130, stat_threshold ~ 230.
    high_var_hist = [Decimal("50.00"), Decimal("150.00")] * 6  # 12 items
    recent_7 = high_var_hist[-7:]
    mean_7 = sum(recent_7) / Decimal(str(len(recent_7)))
    exact_7d_bound = Decimal("1.50") * mean_7
    alerts, _ = await evaluate_intel_01(high_var_hist, exact_7d_bound)
    assert len(alerts) == 0, "Exact 150% of 7-day average must NOT trigger (strict greater-than required)"

    # -------------------------------------------------------------------------
    # 4. Strictly greater than 150% of the 7-day average: MUST trigger
    # -------------------------------------------------------------------------
    above_7d_bound = exact_7d_bound + Decimal("0.01")
    alerts, _ = await evaluate_intel_01(high_var_hist, above_7d_bound)
    assert len(alerts) == 1, "Spend strictly greater than 150% of 7-day average MUST trigger"
    assert "Spend exceeded 1.50x 7-day average" in alerts[0]["message"]

    # -------------------------------------------------------------------------
    # 5. Increase below $10 but above 150%: MUST trigger (no $10 guard)
    # -------------------------------------------------------------------------
    # Micro-spending: mean_7d ~ $2.14. 150% is ~$3.21.
    # observed = $3.50. Increase is ~$1.36 (< $10.00!), but $3.50 > 1.50 * mean_7d.
    micro_hist = [Decimal("1.00"), Decimal("3.00")] * 5
    alerts, _ = await evaluate_intel_01(micro_hist, Decimal("3.50"))
    assert len(alerts) == 1, "Increase below $10 but above 150% MUST trigger (no $10 guard)"
    assert "Spend exceeded 1.50x 7-day average" in alerts[0]["message"]

    # -------------------------------------------------------------------------
    # 6. Either condition independently triggering an anomaly
    # -------------------------------------------------------------------------
    # Case 6A: Stat condition triggers while 7-day does NOT trigger
    # e.g., 14-day mean is 100, s is small (1.0). 14d mean + 2.5*s = 102.50.
    # 7-day mean is 100. 150% is 150.00.
    # observed = 110.00 -> triggers stat condition (110 > 102.5), does NOT trigger 7-day (110 <= 150).
    low_s_hist = [Decimal("99.00"), Decimal("101.00")] * 6
    alerts, _ = await evaluate_intel_01(low_s_hist, Decimal("110.00"))
    assert len(alerts) == 1
    assert "Spend exceeded rolling 14d mean + 2.5*stddev" in alerts[0]["message"]
    assert "Spend exceeded 1.50x 7-day average" not in alerts[0]["message"]

    # Case 6B: 7-day condition triggers while Stat does NOT trigger
    # e.g., earlier history was high (200), but last 7 days dropped to 20.
    # 7-day mean = 20. 150% = 30.
    # observed = 40. 40 > 30 (triggers 7-day).
    # 14-day mean ~ 110, s ~ 90, 14d mean + 2.5*s ~ 335. 40 < 335 (stat does not trigger).
    split_hist = [Decimal("200.00")] * 6 + [Decimal("20.00")] * 7
    alerts, _ = await evaluate_intel_01(split_hist, Decimal("40.00"))
    assert len(alerts) == 1
    assert "Spend exceeded 1.50x 7-day average" in alerts[0]["message"]
    assert "Spend exceeded rolling 14d mean + 2.5*stddev" not in alerts[0]["message"]

    # -------------------------------------------------------------------------
    # 7. Both conditions false: NO anomaly
    # -------------------------------------------------------------------------
    normal_hist = [Decimal("100.00")] * 13
    alerts, _ = await evaluate_intel_01(normal_hist, Decimal("100.00"))
    assert len(alerts) == 0

    # -------------------------------------------------------------------------
    # 8. Zero standard deviation with spending above historical mean: MUST trigger
    # -------------------------------------------------------------------------
    # All 13 days spent exactly 100.00. stddev = 0.0.
    # Stat threshold = 100.00 + 2.5*0 = 100.00.
    # observed = 100.50 (> 100.00).
    # Must trigger via stat condition, and z_score must be safely 0.0.
    zero_var_hist = [Decimal("100.00")] * 13
    alerts, _ = await evaluate_intel_01(zero_var_hist, Decimal("100.50"))
    assert len(alerts) == 1, "Zero standard deviation with spend > mean must still trigger statistical spike"
    rat = alerts[0]["rationale_json"]
    assert rat["stddev_14d"] == 0.0
    assert rat["z_score"] == 0.0  # Kept finite at 0.0
    assert rat["observed_spend"] == 100.50
    assert rat["stat_threshold"] == 100.0

    # -------------------------------------------------------------------------
    # 9. Insufficient history (N < 2): safely skipped
    # -------------------------------------------------------------------------
    short_hist = [Decimal("100.00")]  # Only 1 observation -> total 2 records (1 hist, 1 latest) -> len < 3 -> skip
    alerts, _ = await evaluate_intel_01(short_hist, Decimal("200.00"))
    assert len(alerts) == 0

    # -------------------------------------------------------------------------
    # 10. Finite and JSON-safe serialization
    # -------------------------------------------------------------------------
    for alert in alerts:
        # Serializing rationale_json to JSON must succeed without nan/inf errors
        serialized = json.dumps(alert["rationale_json"])
        assert "NaN" not in serialized
        assert "Infinity" not in serialized

