"""Database repository for allocation rules, targets, executions, and reconciliation.

Authoritative specification: docs/system-design.md v2.0.0 (§5.2, §12.2, §14.4, §14.5, §16 #24–28).
Strictly enforces:
- Multi-tenant parameterized isolation (organization_id)
- Deadlock prevention via ascending parent locks (ORDER BY id ASC FOR UPDATE)
- Accurate decimal calculation and residual tracking
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.auth.models import Team
from app.modules.base import BaseRepository
from app.modules.costs.models import (
    AllocationRule,
    AllocationRuleTarget,
    CloudAccount,
    CostAllocation,
    CostRecord,
    Project,
)


class AllocationRepository(BaseRepository[AllocationRule]):
    """Tenant-scoped data access for cost allocations and priority rules."""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_rules(
        self, organization_id: uuid.UUID, is_active: bool | None = None
    ) -> list[AllocationRule]:
        """List allocation rules with targets strictly scoped to tenant organization."""
        query = (
            select(AllocationRule)
            .where(AllocationRule.organization_id == organization_id)
            .options(
                selectinload(AllocationRule.targets).selectinload(AllocationRuleTarget.project)
            )
            .order_by(AllocationRule.priority.asc(), AllocationRule.created_at.asc())
        )
        if is_active is not None:
            query = query.where(AllocationRule.is_active == is_active)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_rule_by_id(
        self, organization_id: uuid.UUID, rule_id: uuid.UUID
    ) -> AllocationRule | None:
        """Fetch single rule by ID ensuring strict tenant ownership."""
        query = (
            select(AllocationRule)
            .where(
                AllocationRule.organization_id == organization_id,
                AllocationRule.id == rule_id,
            )
            .options(
                selectinload(AllocationRule.targets).selectinload(AllocationRuleTarget.project)
            )
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def create_rule_with_targets(
        self,
        organization_id: uuid.UUID,
        rule_data: dict[str, Any],
        targets_data: list[dict[str, Any]],
    ) -> AllocationRule:
        """Atomically create an allocation rule and its targets in a single transaction."""
        rule_id = rule_data.get("id") or uuid.uuid4()
        rule = AllocationRule(
            id=rule_id,
            organization_id=organization_id,
            priority=rule_data["priority"],
            rule_name=rule_data["rule_name"],
            rule_type=rule_data["rule_type"],
            match_provider=rule_data.get("match_provider"),
            match_cloud_account_id=rule_data.get("match_cloud_account_id"),
            match_tag_key=rule_data.get("match_tag_key"),
            match_tag_value=rule_data.get("match_tag_value"),
            match_service_pattern=rule_data.get("match_service_pattern"),
            match_resource_pattern=rule_data.get("match_resource_pattern"),
            is_active=rule_data.get("is_active", True),
        )
        self.session.add(rule)

        for target in targets_data:
            target_obj = AllocationRuleTarget(
                id=uuid.uuid4(),
                organization_id=organization_id,
                allocation_rule_id=rule_id,
                project_id=target["project_id"],
                allocation_percentage=target["allocation_percentage"],
            )
            self.session.add(target_obj)

        await self.session.flush()
        return await self.get_rule_by_id(organization_id, rule_id)  # type: ignore

    async def update_rule_with_targets(
        self,
        organization_id: uuid.UUID,
        rule: AllocationRule,
        update_data: dict[str, Any],
        targets_data: list[dict[str, Any]] | None = None,
    ) -> AllocationRule:
        """Update rule metadata and conditionally replace targets atomically."""
        for field, value in update_data.items():
            if hasattr(rule, field) and value is not None:
                setattr(rule, field, value)

        if targets_data is not None:
            # Delete old targets
            await self.session.execute(
                delete(AllocationRuleTarget).where(
                    AllocationRuleTarget.organization_id == organization_id,
                    AllocationRuleTarget.allocation_rule_id == rule.id,
                )
            )
            # Add new targets
            for target in targets_data:
                target_obj = AllocationRuleTarget(
                    id=uuid.uuid4(),
                    organization_id=organization_id,
                    allocation_rule_id=rule.id,
                    project_id=target["project_id"],
                    allocation_percentage=target["allocation_percentage"],
                )
                self.session.add(target_obj)

        await self.session.flush()
        return await self.get_rule_by_id(organization_id, rule.id)  # type: ignore

    async def delete_rule(self, organization_id: uuid.UUID, rule: AllocationRule) -> None:
        """Delete an allocation rule and cascade delete its targets."""
        await self.session.delete(rule)
        await self.session.flush()

    async def lock_unallocated_cost_records(
        self,
        organization_id: uuid.UUID,
        start_date: date | None = None,
        end_date: date | None = None,
        limit: int = 2000,
    ) -> list[CostRecord]:
        """Lock unallocated cost records in strictly ascending ID order for deadlock-free execution.
        
        A cost record is eligible for automated allocation if it has zero existing allocations.
        """
        # Find cost record IDs that already have allocations
        allocated_subq = (
            select(CostAllocation.cost_record_id)
            .where(CostAllocation.organization_id == organization_id)
            .distinct()
        )

        query = (
            select(CostRecord)
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.id.not_in(allocated_subq),
            )
            .order_by(CostRecord.id.asc())
            .with_for_update()
            .limit(limit)
        )
        if start_date is not None:
            query = query.where(CostRecord.billing_date >= start_date)
        if end_date is not None:
            query = query.where(CostRecord.billing_date <= end_date)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def lock_cost_record_for_update(
        self, organization_id: uuid.UUID, cost_record_id: int
    ) -> CostRecord | None:
        """Lock a single cost record for manual split execution."""
        query = (
            select(CostRecord)
            .where(
                CostRecord.organization_id == organization_id,
                CostRecord.id == cost_record_id,
            )
            .with_for_update()
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def clear_cost_record_allocations(
        self, organization_id: uuid.UUID, cost_record_id: int
    ) -> None:
        """Clear existing allocations for a cost record prior to reallocation."""
        await self.session.execute(
            delete(CostAllocation).where(
                CostAllocation.organization_id == organization_id,
                CostAllocation.cost_record_id == cost_record_id,
            )
        )
        await self.session.flush()

    async def insert_allocations(self, allocations: list[CostAllocation]) -> None:
        """Persist a batch of cost allocations."""
        for alloc in allocations:
            self.session.add(alloc)
        await self.session.flush()

    async def get_unallocated_cost_records(
        self,
        organization_id: uuid.UUID,
        start_date: date | None = None,
        end_date: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Query cost records with non-zero unallocated residuals (HAVING residual <> 0)."""
        offset = (page - 1) * page_size

        # CTE aggregating existing allocations per cost record
        alloc_agg = (
            select(
                CostAllocation.cost_record_id,
                func.coalesce(func.sum(CostAllocation.allocated_converted_amount), Decimal("0.0000")).label(
                    "allocated_amount"
                ),
            )
            .where(CostAllocation.organization_id == organization_id)
            .group_by(CostAllocation.cost_record_id)
            .subquery()
        )

        base_query = (
            select(
                CostRecord.id.label("cost_record_id"),
                CostRecord.billing_date,
                CostRecord.service_name,
                CostRecord.resource_id,
                CostRecord.resource_name,
                CostRecord.original_cost_amount,
                CostRecord.original_currency,
                CostRecord.converted_cost_amount,
                CostRecord.converted_currency,
                func.coalesce(alloc_agg.c.allocated_amount, Decimal("0.0000")).label("allocated_amount"),
                (
                    CostRecord.converted_cost_amount
                    - func.coalesce(alloc_agg.c.allocated_amount, Decimal("0.0000"))
                ).label("residual_amount"),
                CostRecord.tags_json,
            )
            .outerjoin(alloc_agg, CostRecord.id == alloc_agg.c.cost_record_id)
            .where(
                CostRecord.organization_id == organization_id,
                (
                    CostRecord.converted_cost_amount
                    - func.coalesce(alloc_agg.c.allocated_amount, Decimal("0.0000"))
                )
                != Decimal("0.0000"),
            )
        )

        if start_date is not None:
            base_query = base_query.where(CostRecord.billing_date >= start_date)
        if end_date is not None:
            base_query = base_query.where(CostRecord.billing_date <= end_date)

        # Count total
        count_stmt = select(func.count()).select_from(base_query.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        # Paginated items
        paginated_query = base_query.order_by(CostRecord.billing_date.desc(), CostRecord.id.desc()).offset(offset).limit(page_size)
        rows = (await self.session.execute(paginated_query)).mappings().all()

        return [dict(r) for r in rows], total

    async def get_allocation_summary(
        self, organization_id: uuid.UUID
    ) -> dict[str, Any]:
        """Aggregate allocated vs unallocated totals, plus breakdowns by team and project."""
        # 1. Total records and converted spend
        cost_totals_res = await self.session.execute(
            select(
                func.count(CostRecord.id).label("total_records"),
                func.coalesce(func.sum(CostRecord.converted_cost_amount), Decimal("0.0000")).label("total_spend"),
                func.min(CostRecord.converted_currency).label("currency"),
            ).where(CostRecord.organization_id == organization_id)
        )
        cost_totals = cost_totals_res.mappings().one()
        total_records = cost_totals["total_records"]
        total_spend = Decimal(str(cost_totals["total_spend"]))
        currency = cost_totals["currency"] or "USD"

        # 2. Total allocated spend and distinct allocated records
        alloc_totals_res = await self.session.execute(
            select(
                func.count(func.distinct(CostAllocation.cost_record_id)).label("allocated_records"),
                func.coalesce(func.sum(CostAllocation.allocated_converted_amount), Decimal("0.0000")).label(
                    "allocated_spend"
                ),
            ).where(CostAllocation.organization_id == organization_id)
        )
        alloc_totals = alloc_totals_res.mappings().one()
        allocated_records = alloc_totals["allocated_records"]
        allocated_spend = Decimal(str(alloc_totals["allocated_spend"]))

        unallocated_records = max(0, total_records - allocated_records)
        unallocated_spend = total_spend - allocated_spend
        allocation_percentage = (
            round((allocated_spend / total_spend) * Decimal("100.00"), 2)
            if total_spend > 0
            else Decimal("0.00")
        )

        # 3. Breakdown by Project
        proj_res = await self.session.execute(
            select(
                Project.id,
                Project.name,
                func.coalesce(func.sum(CostAllocation.allocated_converted_amount), Decimal("0.0000")).label("spend"),
            )
            .join(CostAllocation, CostAllocation.project_id == Project.id)
            .where(CostAllocation.organization_id == organization_id)
            .group_by(Project.id, Project.name)
            .order_by(func.sum(CostAllocation.allocated_converted_amount).desc())
        )
        by_project = []
        for r in proj_res.all():
            p_spend = Decimal(str(r[2]))
            p_pct = round((p_spend / total_spend) * Decimal("100.00"), 2) if total_spend > 0 else Decimal("0.00")
            by_project.append({
                "id": r[0],
                "name": r[1],
                "allocated_amount": p_spend,
                "percentage_of_total": p_pct,
            })

        # 4. Breakdown by Team
        team_res = await self.session.execute(
            select(
                Team.id,
                Team.name,
                func.coalesce(func.sum(CostAllocation.allocated_converted_amount), Decimal("0.0000")).label("spend"),
            )
            .join(Project, Project.team_id == Team.id)
            .join(CostAllocation, CostAllocation.project_id == Project.id)
            .where(CostAllocation.organization_id == organization_id)
            .group_by(Team.id, Team.name)
            .order_by(func.sum(CostAllocation.allocated_converted_amount).desc())
        )
        by_team = []
        for r in team_res.all():
            t_spend = Decimal(str(r[2]))
            t_pct = round((t_spend / total_spend) * Decimal("100.00"), 2) if total_spend > 0 else Decimal("0.00")
            by_team.append({
                "id": r[0],
                "name": r[1],
                "allocated_amount": t_spend,
                "percentage_of_total": t_pct,
            })

        return {
            "total_cost_records": total_records,
            "allocated_cost_records": allocated_records,
            "unallocated_cost_records": unallocated_records,
            "total_converted_amount": total_spend,
            "total_allocated_amount": allocated_spend,
            "total_unallocated_amount": unallocated_spend,
            "allocation_percentage": allocation_percentage,
            "currency": currency,
            "by_team": by_team,
            "by_project": by_project,
        }

    async def list_allocations(
        self,
        organization_id: uuid.UUID,
        team_id: uuid.UUID | None = None,
        project_id: uuid.UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
        page: int = 1,
        page_size: int = 50,
    ) -> tuple[list[dict[str, Any]], int]:
        """Paginated list of individual cost allocations with joined Project and Team info."""
        offset = (page - 1) * page_size
        query = (
            select(
                CostAllocation.id,
                CostAllocation.organization_id,
                CostAllocation.cost_record_id,
                CostAllocation.project_id,
                Project.name.label("project_name"),
                Team.name.label("team_name"),
                CostAllocation.allocation_rule_id,
                CostAllocation.allocation_percentage,
                CostAllocation.allocated_converted_amount,
                CostAllocation.allocation_method,
                CostAllocation.created_at,
            )
            .join(Project, CostAllocation.project_id == Project.id)
            .join(Team, Project.team_id == Team.id)
            .join(CostRecord, CostAllocation.cost_record_id == CostRecord.id)
            .where(CostAllocation.organization_id == organization_id)
        )

        if team_id is not None:
            query = query.where(Project.team_id == team_id)
        if project_id is not None:
            query = query.where(CostAllocation.project_id == project_id)
        if start_date is not None:
            query = query.where(CostRecord.billing_date >= start_date)
        if end_date is not None:
            query = query.where(CostRecord.billing_date <= end_date)

        count_stmt = select(func.count()).select_from(query.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        paginated = query.order_by(CostAllocation.id.desc()).offset(offset).limit(page_size)
        rows = (await self.session.execute(paginated)).mappings().all()

        return [dict(r) for r in rows], total
