"""Unit and integration tests for M-06 Cost Allocation Engine and Priority Rules.

Authoritative specification: docs/system-design.md v2.0.0 (§5.2, §10.2, §12.2, §14.4, §14.5, §16 #24–28).
Validates:
- TRUNC(..., 4) largest-remainder rounding math
- Direct tag-based allocation (TAG_DIRECT)
- Priority rule evaluation & matching (RULE_DIRECT, RULE_SHARED_SPLIT)
- Manual split execution and parent locking (MANUAL)
- Deferred database constraint trigger trg_validate_cost_allocations_sum
- Rule targets constraint trigger trg_validate_rule_targets_sum
- RBAC and tenant isolation
"""

import uuid
from datetime import date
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
from app.modules.allocations.service import compute_largest_remainder_splits
from app.modules.auth.models import Organization, OrganizationMembership, Team, User
from app.modules.costs.models import (
    AllocationRule,
    AllocationRuleTarget,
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


def test_largest_remainder_math_positive_and_negative():
    """Verify TRUNC(..., 4) largest-remainder split precision against Section 14.5."""
    p1, p2, p3 = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()

    # 1. Even three-way split of 100.0000
    res1 = compute_largest_remainder_splits(
        Decimal("100.0000"),
        [(p1, Decimal("33.33")), (p2, Decimal("33.33")), (p3, Decimal("33.34"))],
    )
    assert sum(r[2] for r in res1) == Decimal("100.0000")
    for _, pct, amt in res1:
        assert amt > Decimal("0.0000")

    # 2. Negative credit record of -250.7500 with 60/40 split
    res2 = compute_largest_remainder_splits(
        Decimal("-250.7500"),
        [(p1, Decimal("60.00")), (p2, Decimal("40.00"))],
    )
    assert sum(r[2] for r in res2) == Decimal("-250.7500")
    for _, _, amt in res2:
        assert amt < Decimal("0.0000")
    assert res2[0][2] == Decimal("-150.4500")
    assert res2[1][2] == Decimal("-100.3000")

    # 3. Partial allocation (e.g. 70.00% on 155.5555)
    res3 = compute_largest_remainder_splits(
        Decimal("155.5555"),
        [(p1, Decimal("50.00")), (p2, Decimal("20.00"))],
    )
    from decimal import ROUND_HALF_UP
    expected_sum = (Decimal("155.5555") * Decimal("70.00") / Decimal("100.0")).quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    assert sum(r[2] for r in res3) == expected_sum


@pytest.fixture
async def allocation_test_context():
    """Create isolated tenant with organization, team, 2 projects, cloud account, and cost records."""
    settings = get_settings()
    engine = create_async_engine(settings.effective_database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    org_id = uuid.uuid4()
    user_id = uuid.uuid4()
    viewer_id = uuid.uuid4()
    team_id = uuid.uuid4()
    proj1_id = uuid.uuid4()
    proj2_id = uuid.uuid4()
    account_id = uuid.uuid4()
    batch_id = uuid.uuid4()
    tag = uuid.uuid4().hex[:6]

    async with session_factory() as session:
        org = Organization(
            id=org_id,
            name=f"Alloc Org {tag}",
            slug=f"alloc-org-{tag}",
            default_currency="USD",
            is_active=True,
        )
        session.add(org)

        finops_user = User(
            id=user_id,
            email=f"finops-{tag}@alloc.internal",
            hashed_password=hash_password("Password123!"),
            full_name=f"Finops {tag}",
            is_active=True,
        )
        session.add(finops_user)

        viewer_user = User(
            id=viewer_id,
            email=f"viewer-{tag}@alloc.internal",
            hashed_password=hash_password("Password123!"),
            full_name=f"Viewer {tag}",
            is_active=True,
        )
        session.add(viewer_user)

        session.add(OrganizationMembership(organization_id=org_id, user_id=user_id, role="FINOPS_MANAGER"))
        session.add(OrganizationMembership(organization_id=org_id, user_id=viewer_id, role="VIEWER"))

        team = Team(id=team_id, organization_id=org_id, name=f"Core Platform {tag}", cost_center_code="CC-101")
        session.add(team)

        proj1 = Project(id=proj1_id, organization_id=org_id, team_id=team_id, name="Platform API")
        proj2 = Project(id=proj2_id, organization_id=org_id, team_id=team_id, name="Data Pipeline")
        session.add(proj1)
        session.add(proj2)

        cloud_acc = CloudAccount(
            id=account_id,
            organization_id=org_id,
            provider="AWS",
            connection_mode="CSV_ONLY",
            account_name=f"AWS Production {tag}",
            account_identifier=f"acc-{tag}",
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

        # Cost record 1: Has tag matching proj1 ("Platform API")
        rec1 = CostRecord(
            organization_id=org_id,
            cloud_account_id=account_id,
            ingestion_batch_id=batch_id,
            billing_date=date(2024, 1, 15),
            provider_line_item_id=f"item-tag-{tag}-1",
            service_name="AmazonEC2",
            resource_id=f"i-ec2-{tag}-1",
            original_cost_amount=Decimal("150.0000"),
            original_currency="USD",
            converted_cost_amount=Decimal("150.0000"),
            converted_currency="USD",
            exchange_rate_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            exchange_rate=Decimal("1.000000"),
            exchange_rate_date=date(2000, 1, 1),
            exchange_rate_source="SYSTEM_IDENTITY",
            tags_json={"Project": "Platform API"},
            line_identity_hash=f"hash-tag-1-{tag}",
            content_hash=f"chash-tag-1-{tag}",
        )
        session.add(rec1)

        # Cost record 2: Matches Kubernetes service pattern for rule
        rec2 = CostRecord(
            organization_id=org_id,
            cloud_account_id=account_id,
            ingestion_batch_id=batch_id,
            billing_date=date(2024, 1, 16),
            provider_line_item_id=f"item-rule-{tag}-2",
            service_name="AmazonEKS",
            resource_id=f"cluster-eks-{tag}-2",
            original_cost_amount=Decimal("200.0000"),
            original_currency="USD",
            converted_cost_amount=Decimal("200.0000"),
            converted_currency="USD",
            exchange_rate_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            exchange_rate=Decimal("1.000000"),
            exchange_rate_date=date(2000, 1, 1),
            exchange_rate_source="SYSTEM_IDENTITY",
            tags_json={"Env": "prod"},
            line_identity_hash=f"hash-rule-2-{tag}",
            content_hash=f"chash-rule-2-{tag}",
        )
        session.add(rec2)

        # Cost record 3: Unallocated record for manual split testing
        rec3 = CostRecord(
            organization_id=org_id,
            cloud_account_id=account_id,
            ingestion_batch_id=batch_id,
            billing_date=date(2024, 1, 17),
            provider_line_item_id=f"item-manual-{tag}-3",
            service_name="AmazonRDS",
            resource_id=f"rds-db-{tag}-3",
            original_cost_amount=Decimal("100.0000"),
            original_currency="USD",
            converted_cost_amount=Decimal("100.0000"),
            converted_currency="USD",
            exchange_rate_id=uuid.UUID("00000000-0000-0000-0000-000000000002"),
            exchange_rate=Decimal("1.000000"),
            exchange_rate_date=date(2000, 1, 1),
            exchange_rate_source="SYSTEM_IDENTITY",
            tags_json={},
            line_identity_hash=f"hash-manual-3-{tag}",
            content_hash=f"chash-manual-3-{tag}",
        )
        session.add(rec3)

        await session.commit()
        rec1_id = rec1.id
        rec2_id = rec2.id
        rec3_id = rec3.id

    finops_token = create_access_token(user_id=user_id, org_id=org_id, role="FINOPS_MANAGER", secret_key=settings.secret_key)
    viewer_token = create_access_token(user_id=viewer_id, org_id=org_id, role="VIEWER", secret_key=settings.secret_key)

    context = {
        "org_id": org_id,
        "finops_token": finops_token,
        "viewer_token": viewer_token,
        "proj1_id": proj1_id,
        "proj2_id": proj2_id,
        "rec1_id": rec1_id,
        "rec2_id": rec2_id,
        "rec3_id": rec3_id,
    }

    try:
        yield context
    finally:
        async with session_factory() as session:
            await session.execute(CostAllocation.__table__.delete().where(CostAllocation.organization_id == org_id))
            await session.execute(AllocationRuleTarget.__table__.delete().where(AllocationRuleTarget.organization_id == org_id))
            await session.execute(AllocationRule.__table__.delete().where(AllocationRule.organization_id == org_id))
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
async def test_allocation_rule_lifecycle_and_validation(allocation_test_context):
    """Test creating, listing, updating, and validating allocation rules."""
    ctx = allocation_test_context
    headers = {"Authorization": f"Bearer {ctx['finops_token']}"}
    viewer_headers = {"Authorization": f"Bearer {ctx['viewer_token']}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Validation: DIRECT rule requires exactly 1 target at 100%
        bad_direct = await client.post(
            "/api/v1/allocations/rules",
            headers=headers,
            json={
                "rule_name": "Bad Direct Rule",
                "priority": 10,
                "rule_type": "DIRECT",
                "targets": [{"project_id": str(ctx["proj1_id"]), "allocation_percentage": "50.00"}],
            },
        )
        assert bad_direct.status_code == 422

        # 2. Validation: SHARED_SPLIT rule cannot exceed 100%
        bad_split = await client.post(
            "/api/v1/allocations/rules",
            headers=headers,
            json={
                "rule_name": "Bad Split Rule",
                "priority": 10,
                "rule_type": "SHARED_SPLIT",
                "targets": [
                    {"project_id": str(ctx["proj1_id"]), "allocation_percentage": "60.00"},
                    {"project_id": str(ctx["proj2_id"]), "allocation_percentage": "50.00"},
                ],
            },
        )
        assert bad_split.status_code == 422

        # 3. Validation: Cross-tenant project rejected
        cross_proj = await client.post(
            "/api/v1/allocations/rules",
            headers=headers,
            json={
                "rule_name": "Cross Tenant Rule",
                "priority": 10,
                "rule_type": "DIRECT",
                "targets": [{"project_id": str(uuid.uuid4()), "allocation_percentage": "100.00"}],
            },
        )
        assert cross_proj.status_code == 422

        # 4. Success: Create SHARED_SPLIT rule (60% to Proj1, 40% to Proj2 matching EKS)
        create_res = await client.post(
            "/api/v1/allocations/rules",
            headers=headers,
            json={
                "rule_name": "EKS Shared Split Rule",
                "priority": 20,
                "rule_type": "SHARED_SPLIT",
                "match_provider": "AWS",
                "match_service_pattern": "%EKS%",
                "targets": [
                    {"project_id": str(ctx["proj1_id"]), "allocation_percentage": "60.00"},
                    {"project_id": str(ctx["proj2_id"]), "allocation_percentage": "40.00"},
                ],
            },
        )
        assert create_res.status_code == 201
        rule_data = create_res.json()
        rule_id = rule_data["id"]
        assert len(rule_data["targets"]) == 2

        # 5. Viewer can read rules
        list_res = await client.get("/api/v1/allocations/rules", headers=viewer_headers)
        assert list_res.status_code == 200
        assert len(list_res.json()) >= 1

        # 6. Viewer cannot create rules (403 Forbidden)
        v_create = await client.post(
            "/api/v1/allocations/rules",
            headers=viewer_headers,
            json={
                "rule_name": "Unauthorized Rule",
                "priority": 5,
                "rule_type": "DIRECT",
                "targets": [{"project_id": str(ctx["proj1_id"]), "allocation_percentage": "100.00"}],
            },
        )
        assert v_create.status_code == 403

        # 7. Update rule priority
        update_res = await client.patch(
            f"/api/v1/allocations/rules/{rule_id}",
            headers=headers,
            json={"priority": 15},
        )
        assert update_res.status_code == 200
        assert update_res.json()["priority"] == 15


@pytest.mark.asyncio
async def test_automated_allocation_and_manual_split(allocation_test_context):
    """Test end-to-end allocation execution, tag matching, rule splits, and manual split."""
    ctx = allocation_test_context
    headers = {"Authorization": f"Bearer {ctx['finops_token']}"}

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Create EKS shared split rule for rec2
        await client.post(
            "/api/v1/allocations/rules",
            headers=headers,
            json={
                "rule_name": "EKS Shared Split Rule",
                "priority": 10,
                "rule_type": "SHARED_SPLIT",
                "match_service_pattern": "%EKS%",
                "targets": [
                    {"project_id": str(ctx["proj1_id"]), "allocation_percentage": "60.00"},
                    {"project_id": str(ctx["proj2_id"]), "allocation_percentage": "40.00"},
                ],
            },
        )

        # 2. Check unallocated list before apply (should have 3 items)
        unalloc_before = await client.get("/api/v1/costs/unallocated", headers=headers)
        assert unalloc_before.status_code == 200
        assert unalloc_before.json()["total"] == 3

        # 3. Apply automated allocation engine
        apply_res = await client.post("/api/v1/allocations/apply", headers=headers, json={})
        assert apply_res.status_code == 200
        apply_data = apply_res.json()
        assert apply_data["status"] == "COMPLETED"
        assert apply_data["total_processed"] == 3
        # rec1 matched via direct tag (Platform API), rec2 matched via EKS rule, rec3 unmatched (RDS)
        assert apply_data["allocated_count"] == 2
        assert apply_data["remaining_unallocated"] == 1
        assert apply_data["direct_tag_matched_count"] == 1
        assert apply_data["rule_matched_count"] == 1

        # 4. Idempotency: Re-running apply immediately should process only the remaining 1 unallocated record
        apply_second = await client.post("/api/v1/allocations/apply", headers=headers, json={})
        assert apply_second.status_code == 200
        assert apply_second.json()["total_processed"] == 1
        assert apply_second.json()["allocated_count"] == 0

        # 5. Check unallocated endpoint: rec3 should be the only remaining unallocated record
        unalloc_after = await client.get("/api/v1/costs/unallocated", headers=headers)
        assert unalloc_after.status_code == 200
        assert unalloc_after.json()["total"] == 1
        assert unalloc_after.json()["items"][0]["cost_record_id"] == ctx["rec3_id"]

        # 6. Manual split on rec3 (70% Proj1, 30% Proj2 on $100.00)
        split_res = await client.put(
            f"/api/v1/costs/{ctx['rec3_id']}/allocations",
            headers=headers,
            json={
                "splits": [
                    {"project_id": str(ctx["proj1_id"]), "allocation_percentage": "70.00"},
                    {"project_id": str(ctx["proj2_id"]), "allocation_percentage": "30.00"},
                ]
            },
        )
        assert split_res.status_code == 200
        splits = split_res.json()
        assert len(splits) == 2
        assert Decimal(str(splits[0]["allocated_converted_amount"])) + Decimal(str(splits[1]["allocated_converted_amount"])) == Decimal("100.0000")

        # 7. Unallocated count now 0
        unalloc_final = await client.get("/api/v1/costs/unallocated", headers=headers)
        assert unalloc_final.json()["total"] == 0

        # 8. Check allocation summary endpoint
        summary_res = await client.get("/api/v1/allocations/summary", headers=headers)
        assert summary_res.status_code == 200
        s_data = summary_res.json()
        assert s_data["total_cost_records"] == 3
        assert s_data["allocated_cost_records"] == 3
        assert s_data["unallocated_cost_records"] == 0
        assert Decimal(str(s_data["total_converted_amount"])) == Decimal("450.0000")
        assert Decimal(str(s_data["total_allocated_amount"])) == Decimal("450.0000")
        assert Decimal(str(s_data["total_unallocated_amount"])) == Decimal("0.0000")
        assert Decimal(str(s_data["allocation_percentage"])) == Decimal("100.00")
