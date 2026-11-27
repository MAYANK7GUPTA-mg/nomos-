"""Repository for cost queries, cloud accounts, ingestion batches, and analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§12.1, §12.2, §16, §18.1).
Guarantees strict tenant isolation by scoping every query with organization_id.
"""

import inspect
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    and_,
    case,
    delete,
    desc,
    func,
    or_,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import Organization, Team
from app.modules.base import BaseRepository
from app.modules.costs.models import (
    CloudAccount,
    CostAllocation,
    CostRecord,
    ExchangeRate,
    IngestionBatch,
    IngestionRowError,
    Project,
)


class CostRepository(BaseRepository[CostRecord]):
    """Async repository providing tenant-isolated queries for costs and ingestion."""

    def __init__(self, session: AsyncSession) -> None:
        super().__init__(session)

    async def get_active_cloud_accounts(self, organization_id: uuid.UUID) -> list[CloudAccount]:
        """Fetch all active cloud provider accounts for the tenant."""
        stmt = (
            select(CloudAccount)
            .where(
                CloudAccount.organization_id == organization_id,
                CloudAccount.is_active == True,  # noqa: E712
            )
            .order_by(CloudAccount.account_name.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_all_cloud_accounts(self, organization_id: uuid.UUID) -> list[CloudAccount]:
        """Fetch all cloud provider accounts (active and inactive) for the tenant."""
        stmt = (
            select(CloudAccount)
            .where(CloudAccount.organization_id == organization_id)
            .order_by(CloudAccount.is_active.desc(), CloudAccount.account_name.asc())
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_cloud_account_by_id(
        self, account_id: uuid.UUID, organization_id: uuid.UUID
    ) -> CloudAccount | None:
        """Fetch a specific cloud account scoped strictly to the caller's tenant."""
        stmt = select(CloudAccount).where(
            CloudAccount.id == account_id,
            CloudAccount.organization_id == organization_id,
        )
        res = await self.session.execute(stmt)
        return res.scalars().first()

    async def find_active_cloud_accounts_by_identifier(
        self,
        identifier: str,
        organization_id: uuid.UUID,
        provider: str | None = None,
    ) -> list[CloudAccount]:
        """Fetch active cloud accounts matching account_identifier or account_name within tenant."""
        stmt = select(CloudAccount).where(
            CloudAccount.organization_id == organization_id,
            CloudAccount.is_active == True,  # noqa: E712
            or_(
                CloudAccount.account_identifier == identifier,
                CloudAccount.account_name == identifier,
            ),
        )
        if provider:
            stmt = stmt.where(CloudAccount.provider == provider.strip().upper())
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_cloud_account_by_identifier(
        self, identifier: str, organization_id: uuid.UUID
    ) -> CloudAccount | None:
        """Fetch an active cloud account by account_identifier or account_name scoped to tenant."""
        matches = await self.find_active_cloud_accounts_by_identifier(identifier, organization_id)
        return matches[0] if matches else None

    async def get_cloud_account_by_provider_and_identifier(
        self, organization_id: uuid.UUID, provider: str, account_identifier: str
    ) -> CloudAccount | None:
        """Check whether a cloud account exists for (organization_id, provider, account_identifier)."""
        stmt = select(CloudAccount).where(
            CloudAccount.organization_id == organization_id,
            CloudAccount.provider == provider,
            CloudAccount.account_identifier == account_identifier,
        )
        res = await self.session.execute(stmt)
        return res.scalars().first()

    async def create_cloud_account(self, account: CloudAccount) -> CloudAccount:
        """Persist a new CloudAccount entity scoped to the caller's tenant."""
        self.session.add(account)
        await self.session.flush()
        return account

    async def get_effective_exchange_rate(
        self,
        organization_id: uuid.UUID,
        base_currency: str,
        target_currency: str,
        billing_date: date,
    ) -> ExchangeRate | None:
        """Find the applicable exchange rate for currency conversion.

        Strictly enforces System Design trigger rules:
        - base_currency == original_currency
        - target_currency == converted_currency (organization default)
        - organization_id IS NULL (global system rate) OR organization_id == caller org
        - effective_date <= billing_date AND (expires_at IS NULL OR expires_at >= billing_date)
        - Ordered by source_priority ASC, effective_date DESC
        """
        stmt = (
            select(ExchangeRate)
            .where(
                ExchangeRate.base_currency == base_currency,
                ExchangeRate.target_currency == target_currency,
                or_(
                    ExchangeRate.organization_id == organization_id,
                    ExchangeRate.organization_id.is_(None),
                ),
                ExchangeRate.effective_date <= billing_date,
                or_(
                    ExchangeRate.expires_at.is_(None),
                    ExchangeRate.expires_at >= billing_date,
                ),
            )
            .order_by(
                ExchangeRate.source_priority.asc(),
                ExchangeRate.effective_date.desc(),
            )
            .limit(1)
        )
        res = await self.session.execute(stmt)
        return res.scalars().first()

    async def create_ingestion_batch(self, batch: IngestionBatch) -> IngestionBatch:
        """Persist a new ingestion batch record."""
        self.session.add(batch)
        await self.session.flush()
        return batch

    async def update_ingestion_batch(self, batch: IngestionBatch) -> IngestionBatch:
        """Flush changes to an existing ingestion batch."""
        await self.session.flush()
        return batch

    async def get_ingestion_batches(
        self, organization_id: uuid.UUID, limit: int = 50
    ) -> list[IngestionBatch]:
        """List recent ingestion batches scoped strictly to caller's tenant."""
        stmt = (
            select(IngestionBatch)
            .where(IngestionBatch.organization_id == organization_id)
            .order_by(IngestionBatch.created_at.desc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_batch_by_id(
        self, batch_id: uuid.UUID, organization_id: uuid.UUID
    ) -> IngestionBatch | None:
        """Fetch an ingestion batch by ID scoped strictly to caller's tenant."""
        stmt = select(IngestionBatch).where(
            IngestionBatch.id == batch_id,
            IngestionBatch.organization_id == organization_id,
        )
        res = await self.session.execute(stmt)
        return res.scalars().first()

    async def record_row_errors(self, errors: list[IngestionRowError]) -> None:
        """Persist row-level errors for an ingestion batch."""
        if not errors:
            return
        self.session.add_all(errors)
        await self.session.flush()

    async def get_batch_row_errors(
        self, batch_id: uuid.UUID, organization_id: uuid.UUID, limit: int = 500
    ) -> list[IngestionRowError]:
        """Fetch row-level error details for an ingestion batch scoped to tenant."""
        stmt = (
            select(IngestionRowError)
            .where(
                IngestionRowError.ingestion_batch_id == batch_id,
                IngestionRowError.organization_id == organization_id,
            )
            .order_by(IngestionRowError.row_number.asc())
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def delete_batch_and_records(
        self, batch_id: uuid.UUID, organization_id: uuid.UUID
    ) -> int:
        """Delete all cost records linked to a batch (cascading allocations), then delete the batch."""
        cost_del_res = await self.session.execute(
            delete(CostRecord).where(
                CostRecord.organization_id == organization_id,
                CostRecord.ingestion_batch_id == batch_id,
            )
        )
        deleted_cost_records = int(cost_del_res.rowcount or 0)
        await self.session.flush()

        await self.session.execute(
            delete(IngestionBatch).where(
                IngestionBatch.id == batch_id,
                IngestionBatch.organization_id == organization_id,
            )
        )
        await self.session.flush()
        return deleted_cost_records

    async def get_existing_hashes(
        self,
        organization_id: uuid.UUID,
        cloud_account_id: uuid.UUID,
        billing_dates: set[date],
        hashes: set[str],
    ) -> set[tuple[date, str]]:
        """Identify duplicate line items existing in the database for deduplication."""
        if not billing_dates or not hashes:
            return set()

        stmt = select(CostRecord.billing_date, CostRecord.line_identity_hash).where(
            CostRecord.organization_id == organization_id,
            CostRecord.cloud_account_id == cloud_account_id,
            CostRecord.billing_date.in_(list(billing_dates)),
            CostRecord.line_identity_hash.in_(list(hashes)),
        )
        res = await self.session.execute(stmt)
        return {(row[0], row[1]) for row in res.all()}

    async def bulk_insert_cost_records(self, records: list[CostRecord]) -> None:
        """Bulk insert normalized cost records."""
        if not records:
            return
        self.session.add_all(records)
        await self.session.flush()

    async def get_cost_records_paginated(
        self,
        organization_id: uuid.UUID,
        start_date: date | None = None,
        end_date: date | None = None,
        cloud_account_id: uuid.UUID | None = None,
        service_name: str | None = None,
        resource_id: str | None = None,
        search: str | None = None,
        team_id: uuid.UUID | None = None,
        project_id: uuid.UUID | None = None,
        page: int = 1,
        page_size: int = 50,
        sort_by: str = "billing_date",
        sort_order: str = "desc",
    ) -> tuple[list[CostRecord], int]:
        """Retrieve paginated cost records filtered by multi-dimensional dimensions."""
        filters = [CostRecord.organization_id == organization_id]

        if start_date:
            filters.append(CostRecord.billing_date >= start_date)
        if end_date:
            filters.append(CostRecord.billing_date <= end_date)
        if cloud_account_id:
            filters.append(CostRecord.cloud_account_id == cloud_account_id)
        if service_name:
            filters.append(CostRecord.service_name.ilike(f"%{service_name}%"))
        if resource_id:
            filters.append(CostRecord.resource_id.ilike(f"%{resource_id}%"))
        if search:
            search_pattern = f"%{search}%"
            filters.append(
                or_(
                    CostRecord.service_name.ilike(search_pattern),
                    CostRecord.resource_id.ilike(search_pattern),
                    CostRecord.resource_name.ilike(search_pattern),
                    CostRecord.region.ilike(search_pattern),
                )
            )

        # Team / Project filtering via CostAllocation joins
        if team_id or project_id:
            subquery = (
                select(CostAllocation.cost_record_id)
                .join(Project, CostAllocation.project_id == Project.id)
                .where(CostAllocation.organization_id == organization_id)
            )
            if project_id:
                subquery = subquery.where(CostAllocation.project_id == project_id)
            if team_id:
                subquery = subquery.where(Project.team_id == team_id)
            filters.append(CostRecord.id.in_(subquery))

        # Total count query
        count_stmt = select(func.count(CostRecord.id)).where(and_(*filters))
        count_res = await self.session.execute(count_stmt)
        total_count = count_res.scalar() or 0

        # Sort order
        sort_col = getattr(CostRecord, sort_by, CostRecord.billing_date)
        order_clause = desc(sort_col) if sort_order.lower() == "desc" else sort_col.asc()

        offset = max(0, (page - 1) * page_size)
        data_stmt = (
            select(CostRecord)
            .where(and_(*filters))
            .order_by(order_clause, desc(CostRecord.id))
            .offset(offset)
            .limit(page_size)
        )
        data_res = await self.session.execute(data_stmt)
        records = list(data_res.scalars().all())

        return records, total_count

    async def get_cost_kpis(
        self,
        organization_id: uuid.UUID,
        default_currency: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> dict[str, Any]:
        """Compute executive KPI cards strictly isolated to tenant."""
        base_filters = [CostRecord.organization_id == organization_id]
        if start_date:
            base_filters.append(CostRecord.billing_date >= start_date)
        if end_date:
            base_filters.append(CostRecord.billing_date <= end_date)

        # 1. Total expenditure in range
        tot_stmt = select(func.coalesce(func.sum(CostRecord.converted_cost_amount), Decimal("0.0000"))).where(
            and_(*base_filters)
        )
        tot_res = await self.session.execute(tot_stmt)
        total_expenditure = tot_res.scalar() or Decimal("0.0000")

        # 2. Total cost records count
        cnt_stmt = select(func.count(CostRecord.id)).where(CostRecord.organization_id == organization_id)
        cnt_res = await self.session.execute(cnt_stmt)
        total_records = cnt_res.scalar() or 0

        # 3. Active cloud accounts count
        acc_stmt = select(func.count(CloudAccount.id)).where(
            CloudAccount.organization_id == organization_id,
            CloudAccount.is_active == True,  # noqa: E712
        )
        acc_res = await self.session.execute(acc_stmt)
        active_accounts = acc_res.scalar() or 0

        # 4. Ingestion batches count
        bat_stmt = select(func.count(IngestionBatch.id)).where(
            IngestionBatch.organization_id == organization_id
        )
        bat_res = await self.session.execute(bat_stmt)
        total_batches = bat_res.scalar() or 0

        # 5. Month-over-Month calculation:
        # Check spending grouped by month to identify the latest month and preceding month
        monthly_stmt = (
            select(
                func.date_trunc("month", CostRecord.billing_date).label("month"),
                func.sum(CostRecord.converted_cost_amount).label("month_spend"),
            )
            .where(CostRecord.organization_id == organization_id)
            .group_by("month")
            .order_by(desc("month"))
            .limit(2)
        )
        monthly_res = await self.session.execute(monthly_stmt)
        monthly_rows = monthly_res.all()

        current_month_expenditure = Decimal("0.0000")
        previous_month_expenditure = Decimal("0.0000")
        mom_percentage_change: float | None = None

        if len(monthly_rows) >= 1:
            current_month_expenditure = monthly_rows[0][1] or Decimal("0.0000")
        if len(monthly_rows) >= 2:
            previous_month_expenditure = monthly_rows[1][1] or Decimal("0.0000")

        # Zero-division safety matching specification
        if previous_month_expenditure > Decimal("0.0000"):
            change = (
                (current_month_expenditure - previous_month_expenditure)
                / previous_month_expenditure
            ) * Decimal("100.0")
            mom_percentage_change = round(float(change), 2)
        elif previous_month_expenditure == Decimal("0.0000") and current_month_expenditure > Decimal("0.0000"):
            mom_percentage_change = 100.0
        elif previous_month_expenditure == Decimal("0.0000") and current_month_expenditure == Decimal("0.0000"):
            mom_percentage_change = 0.0

        return {
            "total_expenditure": total_expenditure,
            "current_month_expenditure": current_month_expenditure,
            "previous_month_expenditure": previous_month_expenditure,
            "mom_percentage_change": mom_percentage_change,
            "total_cost_records": total_records,
            "active_cloud_accounts": active_accounts,
            "total_ingestion_batches": total_batches,
            "currency": default_currency,
        }

    async def get_monthly_spending_trends(
        self,
        organization_id: uuid.UUID,
        default_currency: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve aggregated monthly spending time series."""
        filters = [CostRecord.organization_id == organization_id]
        if start_date:
            filters.append(CostRecord.billing_date >= start_date)
        if end_date:
            filters.append(CostRecord.billing_date <= end_date)

        month_col = func.to_char(CostRecord.billing_date, "YYYY-MM").label("billing_month")
        stmt = (
            select(
                month_col,
                func.sum(CostRecord.converted_cost_amount).label("total_spend"),
            )
            .where(and_(*filters))
            .group_by("billing_month")
            .order_by("billing_month")
        )
        res = await self.session.execute(stmt)
        return [
            {
                "billing_month": row.billing_month,
                "total_spend": row.total_spend or Decimal("0.0000"),
                "currency": default_currency,
            }
            for row in res.all()
        ]

    async def get_spending_by_service(
        self,
        organization_id: uuid.UUID,
        default_currency: str,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 10,
    ) -> list[dict[str, Any]]:
        """Retrieve categorical spending breakdown by cloud service."""
        filters = [CostRecord.organization_id == organization_id]
        if start_date:
            filters.append(CostRecord.billing_date >= start_date)
        if end_date:
            filters.append(CostRecord.billing_date <= end_date)

        # Total spend for percentage calculation
        tot_stmt = select(func.coalesce(func.sum(CostRecord.converted_cost_amount), Decimal("0.0000"))).where(
            and_(*filters)
        )
        tot_res = await self.session.execute(tot_stmt)
        total_spend = tot_res.scalar() or Decimal("0.0000")

        stmt = (
            select(
                CostRecord.service_name,
                func.sum(CostRecord.converted_cost_amount).label("service_spend"),
            )
            .where(and_(*filters))
            .group_by(CostRecord.service_name)
            .order_by(desc("service_spend"))
            .limit(limit)
        )
        res = await self.session.execute(stmt)
        items = []
        for row in res.all():
            spend = row.service_spend or Decimal("0.0000")
            pct = round(float((spend / total_spend) * 100), 2) if total_spend > 0 else 0.0
            items.append(
                {
                    "key": row.service_name,
                    "label": row.service_name,
                    "spend": spend,
                    "percentage": pct,
                    "currency": default_currency,
                }
            )
        return items

    async def get_spending_by_team(
        self,
        organization_id: uuid.UUID,
        default_currency: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve spending breakdown by organizational team with unallocated support."""
        filters = [CostRecord.organization_id == organization_id]
        if start_date:
            filters.append(CostRecord.billing_date >= start_date)
        if end_date:
            filters.append(CostRecord.billing_date <= end_date)

        # Total spend across tenant
        tot_stmt = select(func.coalesce(func.sum(CostRecord.converted_cost_amount), Decimal("0.0000"))).where(
            and_(*filters)
        )
        tot_res = await self.session.execute(tot_stmt)
        total_spend = tot_res.scalar() or Decimal("0.0000")

        # Allocated spend by team
        alloc_stmt = (
            select(
                Team.name.label("team_name"),
                Team.cost_center_code.label("cost_center_code"),
                func.sum(CostAllocation.allocated_converted_amount).label("team_spend"),
            )
            .join(CostRecord, CostAllocation.cost_record_id == CostRecord.id)
            .join(Project, CostAllocation.project_id == Project.id)
            .join(Team, Project.team_id == Team.id)
            .where(
                CostAllocation.organization_id == organization_id,
                and_(*filters),
            )
            .group_by(Team.name, Team.cost_center_code)
            .order_by(desc("team_spend"))
        )
        alloc_res = await self.session.execute(alloc_stmt)
        items = []
        allocated_total = Decimal("0.0000")
        for row in alloc_res.all():
            spend = row.team_spend or Decimal("0.0000")
            allocated_total += spend
            pct = round(float((spend / total_spend) * 100), 2) if total_spend > 0 else 0.0
            items.append(
                {
                    "key": row.team_name,
                    "label": row.team_name,
                    "spend": spend,
                    "percentage": pct,
                    "currency": default_currency,
                    "secondary_label": row.cost_center_code,
                }
            )

        # Unallocated residual spend
        unallocated_spend = max(Decimal("0.0000"), total_spend - allocated_total)
        if unallocated_spend > Decimal("0.0000") or not items:
            pct = round(float((unallocated_spend / total_spend) * 100), 2) if total_spend > 0 else 0.0
            items.append(
                {
                    "key": "unallocated",
                    "label": "Unallocated Spend",
                    "spend": unallocated_spend,
                    "percentage": pct,
                    "currency": default_currency,
                    "secondary_label": "No Team Assigned",
                }
            )

        return items

    async def get_spending_by_project(
        self,
        organization_id: uuid.UUID,
        default_currency: str,
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, Any]]:
        """Retrieve spending breakdown by project."""
        filters = [CostRecord.organization_id == organization_id]
        if start_date:
            filters.append(CostRecord.billing_date >= start_date)
        if end_date:
            filters.append(CostRecord.billing_date <= end_date)

        tot_stmt = select(func.coalesce(func.sum(CostRecord.converted_cost_amount), Decimal("0.0000"))).where(
            and_(*filters)
        )
        tot_res = await self.session.execute(tot_stmt)
        total_spend = tot_res.scalar() or Decimal("0.0000")

        proj_stmt = (
            select(
                Project.name.label("project_name"),
                Team.name.label("team_name"),
                func.sum(CostAllocation.allocated_converted_amount).label("project_spend"),
            )
            .join(CostRecord, CostAllocation.cost_record_id == CostRecord.id)
            .join(Project, CostAllocation.project_id == Project.id)
            .join(Team, Project.team_id == Team.id)
            .where(
                CostAllocation.organization_id == organization_id,
                and_(*filters),
            )
            .group_by(Project.name, Team.name)
            .order_by(desc("project_spend"))
        )
        proj_res = await self.session.execute(proj_stmt)
        items = []
        for row in proj_res.all():
            spend = row.project_spend or Decimal("0.0000")
            pct = round(float((spend / total_spend) * 100), 2) if total_spend > 0 else 0.0
            items.append(
                {
                    "key": row.project_name,
                    "label": row.project_name,
                    "spend": spend,
                    "percentage": pct,
                    "currency": default_currency,
                    "secondary_label": row.team_name,
                }
            )
        return items
