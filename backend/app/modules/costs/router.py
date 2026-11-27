"""FastAPI endpoints for cost ingestion, cost records, and analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§16, §18.1).
Strictly enforces RBAC:
- SYSTEM_ADMIN & FINOPS_MANAGER: Can ingest CSV files and view batch/error details.
- VIEWER: Read-only access to costs, summary KPIs, and trends. Forbidden from ingestion.
- Tenant isolation: All queries strictly scoped by caller's organization_id.
"""

import math
import uuid
from datetime import date

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Query,
    Request,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.dependencies import (
    AuthenticatedUser,
    require_finops_or_admin,
    require_viewer_or_above,
)
from app.core.exceptions import ConflictError, NotFoundError
from app.modules.auth.repository import AuthRepository
from app.modules.costs.models import CloudAccount
from app.modules.costs.repository import CostRepository
from app.modules.costs.schemas import (
    CloudAccountResponse,
    CostRecordResponse,
    CostRecordsPaginatedResponse,
    CostSummaryResponse,
    CreateCloudAccountRequest,
    CsvIngestResponse,
    DeleteIngestionBatchResponse,
    IngestionBatchResponse,
    IngestionRowErrorResponse,
    MonthlySpendingTrendItem,
    SpendingBreakdownItem,
)
from app.modules.costs.service import CostService

router = APIRouter(tags=["costs"])


@router.post(
    "/ingest/csv",
    response_model=CsvIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload and ingest cost billing CSV file",
)
async def ingest_cost_csv(
    request: Request,
    file: UploadFile = File(...),
    cloud_account_id: uuid.UUID | None = Form(None),
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> CsvIngestResponse:
    """Upload and process a multi-cloud billing CSV file with validation and deduplication."""
    file_bytes = await file.read()
    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    service = CostService(db)
    result = await service.ingest_csv(
        file_bytes=file_bytes,
        filename=file.filename or "upload.csv",
        organization=current_user.organization,
        user_id=current_user.user_id,
        default_cloud_account_id=cloud_account_id,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    return result


@router.get(
    "/ingest/batches",
    response_model=list[IngestionBatchResponse],
    status_code=status.HTTP_200_OK,
    summary="List recent ingestion batches for tenant",
)
async def list_ingestion_batches(
    limit: int = Query(50, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> list[IngestionBatchResponse]:
    """List recent ingestion batches scoped strictly to caller's organization."""
    repo = CostRepository(db)
    batches = await repo.get_ingestion_batches(current_user.organization_id, limit=limit)
    return [IngestionBatchResponse.model_validate(b) for b in batches]


@router.get(
    "/ingest/batches/{batch_id}/errors",
    response_model=list[IngestionRowErrorResponse],
    status_code=status.HTTP_200_OK,
    summary="List row-level errors for an ingestion batch",
)
async def list_batch_row_errors(
    batch_id: uuid.UUID,
    limit: int = Query(200, ge=1, le=1000),
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> list[IngestionRowErrorResponse]:
    """Retrieve row-level parsing/validation errors for a specific ingestion batch."""
    repo = CostRepository(db)
    batch = await repo.get_batch_by_id(batch_id, current_user.organization_id)
    if not batch:
        raise NotFoundError("Ingestion batch not found.")

    errors = await repo.get_batch_row_errors(batch_id, current_user.organization_id, limit=limit)
    return [IngestionRowErrorResponse.model_validate(e) for e in errors]


@router.delete(
    "/ingest/batches/{batch_id}",
    response_model=DeleteIngestionBatchResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove an uploaded ingestion batch and its cost records",
)
async def delete_ingestion_batch(
    batch_id: uuid.UUID,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> DeleteIngestionBatchResponse:
    """Permanently delete a previously uploaded CSV batch and its associated cost records."""
    service = CostService(db)
    return await service.delete_ingestion_batch(
        batch_id=batch_id,
        organization=current_user.organization,
        user_id=current_user.user_id,
        client_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )


@router.get(
    "",
    response_model=CostRecordsPaginatedResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve paginated cost records with multi-dimensional filtering",
)
async def list_cost_records(
    start_date: date | None = Query(None, description="Filter records on or after this billing date"),
    end_date: date | None = Query(None, description="Filter records on or before this billing date"),
    cloud_account_id: uuid.UUID | None = Query(None, description="Filter by cloud provider account ID"),
    service_name: str | None = Query(None, description="Filter by cloud service name"),
    resource_id: str | None = Query(None, description="Filter by cloud resource ID"),
    team_id: uuid.UUID | None = Query(None, description="Filter by allocated team ID"),
    project_id: uuid.UUID | None = Query(None, description="Filter by allocated project ID"),
    search: str | None = Query(None, description="Free text search across service, resource, region"),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    page_size: int = Query(50, ge=1, le=500, description="Items per page"),
    sort_by: str = Query("billing_date", description="Field to sort by"),
    sort_order: str = Query("desc", pattern="^(asc|desc|ASC|DESC)$", description="Sort direction"),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> CostRecordsPaginatedResponse:
    """Retrieve server-side paginated cost records strictly scoped to caller's tenant."""
    repo = CostRepository(db)
    records, total_count = await repo.get_cost_records_paginated(
        organization_id=current_user.organization_id,
        start_date=start_date,
        end_date=end_date,
        cloud_account_id=cloud_account_id,
        service_name=service_name,
        resource_id=resource_id,
        search=search,
        team_id=team_id,
        project_id=project_id,
        page=page,
        page_size=page_size,
        sort_by=sort_by,
        sort_order=sort_order,
    )
    total_pages = math.ceil(total_count / page_size) if total_count > 0 else 1
    items = [CostRecordResponse.model_validate(r) for r in records]

    return CostRecordsPaginatedResponse(
        items=items,
        total=total_count,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get(
    "/summary",
    response_model=CostSummaryResponse,
    status_code=status.HTTP_200_OK,
    summary="Retrieve executive KPI cost summary metrics",
)
async def get_cost_summary(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> CostSummaryResponse:
    """Retrieve executive KPI cards (total spend, current month, previous month, MoM %, record count)."""
    repo = CostRepository(db)
    kpis = await repo.get_cost_kpis(
        organization_id=current_user.organization_id,
        default_currency=current_user.organization.default_currency,
        start_date=start_date,
        end_date=end_date,
    )
    return CostSummaryResponse(**kpis)


@router.get(
    "/trends/monthly",
    response_model=list[MonthlySpendingTrendItem],
    status_code=status.HTTP_200_OK,
    summary="Retrieve monthly spending trends time series",
)
async def get_monthly_trends(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[MonthlySpendingTrendItem]:
    """Retrieve aggregate monthly spending time series for charting."""
    repo = CostRepository(db)
    trends = await repo.get_monthly_spending_trends(
        organization_id=current_user.organization_id,
        default_currency=current_user.organization.default_currency,
        start_date=start_date,
        end_date=end_date,
    )
    return [MonthlySpendingTrendItem(**t) for t in trends]


@router.get(
    "/breakdown/service",
    response_model=list[SpendingBreakdownItem],
    status_code=status.HTTP_200_OK,
    summary="Retrieve spending breakdown by cloud service",
)
async def get_breakdown_by_service(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    limit: int = Query(10, ge=1, le=50),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[SpendingBreakdownItem]:
    """Retrieve categorical spending breakdown grouped by cloud service name."""
    repo = CostRepository(db)
    items = await repo.get_spending_by_service(
        organization_id=current_user.organization_id,
        default_currency=current_user.organization.default_currency,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
    )
    return [SpendingBreakdownItem(**i) for i in items]


@router.get(
    "/breakdown/team",
    response_model=list[SpendingBreakdownItem],
    status_code=status.HTTP_200_OK,
    summary="Retrieve spending breakdown by organizational team",
)
async def get_breakdown_by_team(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[SpendingBreakdownItem]:
    """Retrieve spending breakdown grouped by team with unallocated residual support."""
    repo = CostRepository(db)
    items = await repo.get_spending_by_team(
        organization_id=current_user.organization_id,
        default_currency=current_user.organization.default_currency,
        start_date=start_date,
        end_date=end_date,
    )
    return [SpendingBreakdownItem(**i) for i in items]


@router.get(
    "/breakdown/project",
    response_model=list[SpendingBreakdownItem],
    status_code=status.HTTP_200_OK,
    summary="Retrieve spending breakdown by project",
)
async def get_breakdown_by_project(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[SpendingBreakdownItem]:
    """Retrieve spending breakdown grouped by project."""
    repo = CostRepository(db)
    items = await repo.get_spending_by_project(
        organization_id=current_user.organization_id,
        default_currency=current_user.organization.default_currency,
        start_date=start_date,
        end_date=end_date,
    )
    return [SpendingBreakdownItem(**i) for i in items]


@router.get(
    "/cloud-accounts",
    response_model=list[CloudAccountResponse],
    status_code=status.HTTP_200_OK,
    summary="List cloud accounts for tenant",
)
async def list_cloud_accounts(
    include_inactive: bool = Query(False),
    current_user: AuthenticatedUser = Depends(require_viewer_or_above),
    db: AsyncSession = Depends(get_db),
) -> list[CloudAccountResponse]:
    """List cloud accounts scoped to tenant for dropdown filters and upload selectors."""
    repo = CostRepository(db)
    accounts = (
        await repo.get_all_cloud_accounts(current_user.organization_id)
        if include_inactive
        else await repo.get_active_cloud_accounts(current_user.organization_id)
    )
    return [CloudAccountResponse.model_validate(a) for a in accounts]


@router.post(
    "/cloud-accounts",
    response_model=CloudAccountResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a CSV_ONLY or SYNTHETIC cloud account in the active workspace",
)
async def create_cloud_account(
    payload: CreateCloudAccountRequest,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
) -> CloudAccountResponse:
    """Register a workspace-scoped cloud account without storing any real cloud credentials."""
    from sqlalchemy.exc import IntegrityError

    repo = CostRepository(db)
    existing = await repo.get_cloud_account_by_provider_and_identifier(
        current_user.organization_id,
        payload.provider,
        payload.account_identifier,
    )
    if existing is not None:
        raise ConflictError(
            f"A {payload.provider} cloud account with identifier '{payload.account_identifier}' "
            "already exists in this workspace."
        )

    account = CloudAccount(
        organization_id=current_user.organization_id,
        provider=payload.provider,
        connection_mode=payload.connection_mode,
        account_name=payload.account_name,
        account_identifier=payload.account_identifier,
        auth_credentials_vault_ref=None,
        is_active=True,
    )
    try:
        created = await repo.create_cloud_account(account)
    except IntegrityError:
        raise ConflictError(
            f"A {payload.provider} cloud account with identifier '{payload.account_identifier}' "
            "already exists in this workspace."
        )

    auth_repo = AuthRepository(db)
    await auth_repo.record_audit_log(
        action="CLOUD_ACCOUNT_CREATED",
        resource_type="CLOUD_ACCOUNT",
        resource_id=str(created.id),
        user_id=current_user.user_id,
        organization_id=current_user.organization_id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        details={
            "provider": created.provider,
            "connection_mode": created.connection_mode,
            "account_identifier": created.account_identifier,
        },
    )

    return CloudAccountResponse.model_validate(created)


@router.get(
    "/unallocated",
    status_code=status.HTTP_200_OK,
    summary="Inspect unallocated billing lines (§16 #24)",
)
async def get_unallocated_costs(
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Retrieve billing lines with unallocated residual balances. Restricted from VIEWER role."""
    from app.modules.allocations.repository import AllocationRepository

    repo = AllocationRepository(db)
    items, total = await repo.get_unallocated_cost_records(
        organization_id=current_user.organization_id,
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


@router.put(
    "/{cost_record_id}/allocations",
    status_code=status.HTTP_200_OK,
    summary="Manual split across projects (§16 #28)",
)
async def update_cost_record_allocations(
    cost_record_id: int,
    request: Request,
    current_user: AuthenticatedUser = Depends(require_finops_or_admin),
    db: AsyncSession = Depends(get_db),
):
    """Manually allocate or split a specific billing record across projects with TRUNC rounding."""
    from app.modules.allocations.schemas import ManualSplitRequest
    from app.modules.allocations.service import AllocationService

    body = await request.json()
    payload = ManualSplitRequest.model_validate(body)
    service = AllocationService(db)
    client_ip = request.client.host if request.client else None
    allocations = await service.manual_cost_split(
        organization_id=current_user.organization_id,
        cost_record_id=cost_record_id,
        splits_input=payload.splits,
        user_id=current_user.user_id,
        ip_address=client_ip,
    )
    await db.commit()
    return allocations
