"""FastAPI endpoints for budgets, stored procedure evaluation, and alert management.

Authoritative specification: docs/system-design.md v2.0.0 (§16 #29–35).
Enforces 3-role RBAC:
- SYSTEM_ADMIN, FINOPS_MANAGER: Create/edit budgets, evaluate thresholds, acknowledge alerts.
- VIEWER: Read-only inspection of budgets, utilization, and alerts. Forbidden from write actions.
- Scopes all queries strictly by caller's verified organization_id.
"""

import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    AuthenticatedUser,
    require_finops_or_admin,
    require_viewer_or_above,
)
from app.modules.budgets.schemas import (
    AlertResponse,
    AlertUnreadCountResponse,
    BudgetCreate,
    BudgetResponseWithSpend,
    BudgetUpdate,
    EvaluateBudgetsResponse,
)
from app.modules.budgets.service import BudgetService

budgets_router = APIRouter(tags=["budgets"])
alerts_router = APIRouter(tags=["alerts"])


# =============================================================================
# BUDGETS ENDPOINTS (§16 #29–32)
# =============================================================================

@budgets_router.get(
    "",
    response_model=list[BudgetResponseWithSpend],
    status_code=status.HTTP_200_OK,
    summary="List monthly budgets & live spend % (§16 #29)",
)
async def list_budgets(
    scope: str | None = Query(default=None, description="ORGANIZATION, TEAM, or PROJECT"),
    is_active: bool | None = Query(default=None, description="Filter active/inactive"),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[BudgetResponseWithSpend]:
    """Retrieve monthly budgets with real-time spend calculations in UTC month bounds."""
    service = BudgetService(db)
    return await service.list_budgets(
        organization_id=current_user.organization_id,
        scope=scope,
        is_active=is_active,
    )


@budgets_router.post(
    "",
    response_model=BudgetResponseWithSpend,
    status_code=status.HTTP_201_CREATED,
    summary="Create monthly budget (§16 #30)",
)
async def create_budget(
    payload: BudgetCreate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> BudgetResponseWithSpend:
    """Create a new monthly spending limit with scope and target validation."""
    service = BudgetService(db)
    client_ip = request.client.host if request.client else None
    budget = await service.create_budget(
        organization_id=current_user.organization_id,
        payload=payload,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return budget


@budgets_router.get(
    "/{budget_id}",
    response_model=BudgetResponseWithSpend,
    status_code=status.HTTP_200_OK,
    summary="Retrieve single budget with live spend metrics",
)
async def get_budget(
    budget_id: uuid.UUID,
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> BudgetResponseWithSpend:
    """Fetch budget details ensuring strict tenant ownership (IDOR prevention)."""
    service = BudgetService(db)
    return await service.get_budget(current_user.organization_id, budget_id)


@budgets_router.patch(
    "/{budget_id}",
    response_model=BudgetResponseWithSpend,
    status_code=status.HTTP_200_OK,
    summary="Update budget limit or threshold (§16 #31)",
)
async def update_budget(
    budget_id: uuid.UUID,
    payload: BudgetUpdate,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> BudgetResponseWithSpend:
    """Update budget limits, auto-incrementing revision when amounts/thresholds change."""
    service = BudgetService(db)
    client_ip = request.client.host if request.client else None
    updated = await service.update_budget(
        organization_id=current_user.organization_id,
        budget_id=budget_id,
        payload=payload,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return updated


@budgets_router.delete(
    "/{budget_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete budget",
)
async def delete_budget(
    budget_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a budget."""
    service = BudgetService(db)
    client_ip = request.client.host if request.client else None
    await service.delete_budget(
        organization_id=current_user.organization_id,
        budget_id=budget_id,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()


@budgets_router.post(
    "/evaluate",
    response_model=EvaluateBudgetsResponse,
    status_code=status.HTTP_200_OK,
    summary="Trigger stored procedure evaluation (§16 #32)",
)
async def evaluate_budgets(
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> EvaluateBudgetsResponse:
    """Invoke stored procedure `proc_evaluate_budgets(p_org_id UUID)` to generate alerts."""
    service = BudgetService(db)
    client_ip = request.client.host if request.client else None
    result = await service.evaluate_budgets(
        organization_id=current_user.organization_id,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return result


# =============================================================================
# ALERTS ENDPOINTS (§16 #33–35)
# =============================================================================

@alerts_router.get(
    "",
    response_model=dict[str, Any],
    status_code=status.HTTP_200_OK,
    summary="List budget & anomaly alerts (§16 #33)",
)
async def list_alerts(
    is_acknowledged: bool | None = Query(default=None),
    severity: str | None = Query(default=None),
    scope: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> dict[str, Any]:
    """List threshold breach alerts with pagination and severity filters."""
    service = BudgetService(db)
    items, total = await service.list_alerts(
        organization_id=current_user.organization_id,
        is_acknowledged=is_acknowledged,
        severity=severity,
        scope=scope,
        page=page,
        page_size=page_size,
    )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@alerts_router.get(
    "/unread-count",
    response_model=AlertUnreadCountResponse,
    status_code=status.HTTP_200_OK,
    summary="Count unacknowledged alerts (§16 #34)",
)
async def get_unread_alerts_count(
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> AlertUnreadCountResponse:
    """Retrieve unread/unacknowledged alert count for UI badge notifications."""
    service = BudgetService(db)
    return await service.get_unread_count(current_user.organization_id)


@alerts_router.patch(
    "/{alert_id}/acknowledge",
    response_model=AlertResponse,
    status_code=status.HTTP_200_OK,
    summary="Acknowledge active alert (§16 #35)",
)
async def acknowledge_alert(
    alert_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> AlertResponse:
    """Acknowledge alert. Enforces trigger trg_validate_alert_acknowledger_membership."""
    service = BudgetService(db)
    client_ip = request.client.host if request.client else None
    acked = await service.acknowledge_alert(
        organization_id=current_user.organization_id,
        alert_id=alert_id,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return acked
