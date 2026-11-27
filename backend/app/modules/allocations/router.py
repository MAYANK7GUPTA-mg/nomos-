"""FastAPI endpoints for cost allocation rules and automated execution engine.

Authoritative specification: docs/system-design.md v2.0.0 (§16 #25–27).
Enforces 3-role RBAC:
- SYSTEM_ADMIN, FINOPS_MANAGER: Create, update, delete rules, apply allocation engine.
- VIEWER: Read-only inspection of rules and allocation summaries.
- Strict multi-tenant isolation by caller's organization_id.
"""

import uuid
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    AuthenticatedUser,
    require_finops_or_admin,
    require_viewer_or_above,
)
from app.modules.allocations.repository import AllocationRepository
from app.modules.allocations.schemas import (
    AllocationRuleCreate,
    AllocationRuleResponse,
    AllocationRuleUpdate,
    AllocationSummaryResponse,
    ApplyAllocationsRequest,
    ApplyAllocationsResponse,
    CostAllocationResponse,
)
from app.modules.allocations.service import AllocationService

router = APIRouter(tags=["allocations"])


@router.get(
    "/rules",
    response_model=list[AllocationRuleResponse],
    status_code=status.HTTP_200_OK,
    summary="List priority allocation rules (§16 #25)",
)
async def list_allocation_rules(
    is_active: bool | None = Query(default=None, description="Filter active/inactive rules"),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[AllocationRuleResponse]:
    """Retrieve priority-ordered allocation rules strictly scoped to caller's tenant."""
    service = AllocationService(db)
    return await service.list_rules(current_user.organization_id, is_active=is_active)


@router.post(
    "/rules",
    response_model=AllocationRuleResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create allocation rule and targets (§16 #26)",
)
async def create_allocation_rule(
    payload: AllocationRuleCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> AllocationRuleResponse:
    """Create a new priority allocation rule and validate target project splits."""
    service = AllocationService(db)
    client_ip = request.client.host if request.client else None
    rule = await service.create_rule(
        organization_id=current_user.organization_id,
        payload=payload,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return rule


@router.get(
    "/rules/{rule_id}",
    response_model=AllocationRuleResponse,
    status_code=status.HTTP_200_OK,
    summary="Get single allocation rule by ID",
)
async def get_allocation_rule(
    rule_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> AllocationRuleResponse:
    """Fetch allocation rule ensuring strict tenant ownership (IDOR prevention)."""
    service = AllocationService(db)
    return await service.get_rule(current_user.organization_id, rule_id)


@router.patch(
    "/rules/{rule_id}",
    response_model=AllocationRuleResponse,
    status_code=status.HTTP_200_OK,
    summary="Update allocation rule details or targets",
)
async def update_allocation_rule(
    rule_id: uuid.UUID,
    payload: AllocationRuleUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> AllocationRuleResponse:
    """Update priority rule properties or project split percentages."""
    service = AllocationService(db)
    client_ip = request.client.host if request.client else None
    updated = await service.update_rule(
        organization_id=current_user.organization_id,
        rule_id=rule_id,
        payload=payload,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return updated


@router.delete(
    "/rules/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete allocation rule",
)
async def delete_allocation_rule(
    rule_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete priority rule and cascade delete target splits."""
    service = AllocationService(db)
    client_ip = request.client.host if request.client else None
    await service.delete_rule(
        organization_id=current_user.organization_id,
        rule_id=rule_id,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()


@router.post(
    "/apply",
    response_model=ApplyAllocationsResponse,
    status_code=status.HTTP_200_OK,
    summary="Execute automated allocation engine (§16 #27)",
)
async def apply_allocations(
    payload: ApplyAllocationsRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> ApplyAllocationsResponse:
    """Execute automated rule-based and direct tag-based cost allocation."""
    service = AllocationService(db)
    client_ip = request.client.host if request.client else None
    result = await service.apply_automated_allocations(
        organization_id=current_user.organization_id,
        start_date=payload.start_date,
        end_date=payload.end_date,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return result


@router.get(
    "/summary",
    response_model=AllocationSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Fetch allocation and reconciliation summary",
)
async def get_allocation_summary(
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> AllocationSummaryResponse:
    """Retrieve allocated vs unallocated totals, breakdown by team and project."""
    repo = AllocationRepository(db)
    summary_data = await repo.get_allocation_summary(current_user.organization_id)
    return AllocationSummaryResponse(**summary_data)


@router.get(
    "",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="Query allocated cost lines with filters",
)
async def list_allocations(
    team_id: uuid.UUID | None = Query(default=None),
    project_id: uuid.UUID | None = Query(default=None),
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """Retrieve paginated cost allocations strictly filtered by tenant."""
    repo = AllocationRepository(db)
    items, total = await repo.list_allocations(
        organization_id=current_user.organization_id,
        team_id=team_id,
        project_id=project_id,
        start_date=start_date,
        end_date=end_date,
        page=page,
        page_size=page_size,
    )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }
