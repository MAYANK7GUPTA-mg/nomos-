"""Database repository for budgets, stored procedure evaluation, and alert center.

Authoritative specification: docs/system-design.md v2.0.0 (§5.3, §12.4, §14.3, §16 #29–35).
Strictly enforces:
- Scoped tenant isolation (organization_id)
- Multi-scope monthly spend computation strictly in UTC bounds
- Execution of stored procedure `proc_evaluate_budgets`
- Trigger-enforced alert acknowledgement
"""

import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import delete, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.auth.models import Team, User
from app.modules.base import BaseRepository
from app.modules.costs.models import (
    Alert,
    Budget,
    CostAllocation,
    CostRecord,
    Project,
)


class BudgetRepository(BaseRepository[Budget]):
    """Tenant-scoped data access for budgets and alerts."""

    def __init__(self, session: AsyncSession):
        super().__init__(session)

    async def list_budgets(
        self,
        organization_id: uuid.UUID,
        scope: str | None = None,
        is_active: bool | None = None,
    ) -> list[Budget]:
        """List budgets scoped strictly by tenant organization."""
        query = (
            select(Budget)
            .where(Budget.organization_id == organization_id)
            .options(
                selectinload(Budget.project),
            )
            .order_by(Budget.created_at.asc())
        )
        if scope is not None:
            query = query.where(Budget.scope == scope)
        if is_active is not None:
            query = query.where(Budget.is_active == is_active)

        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_budget_by_id(
        self, organization_id: uuid.UUID, budget_id: uuid.UUID
    ) -> Budget | None:
        """Fetch single budget by ID with tenant verification."""
        query = (
            select(Budget)
            .where(Budget.organization_id == organization_id, Budget.id == budget_id)
            .options(
                selectinload(Budget.project),
                selectinload(Budget.alerts),
            )
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def create_budget(
        self, organization_id: uuid.UUID, budget_data: dict[str, Any]
    ) -> Budget:
        """Create and persist a new budget."""
        budget = Budget(
            id=budget_data.get("id") or uuid.uuid4(),
            organization_id=organization_id,
            scope=budget_data["scope"],
            team_id=budget_data.get("team_id"),
            project_id=budget_data.get("project_id"),
            name=budget_data["name"],
            amount=budget_data["amount"],
            period=budget_data.get("period", "MONTHLY"),
            alert_threshold_percent=budget_data.get("alert_threshold_percent", 80),
            revision=1,
            is_active=budget_data.get("is_active", True),
        )
        self.session.add(budget)
        await self.session.flush()
        return await self.get_budget_by_id(organization_id, budget.id)  # type: ignore

    async def update_budget(
        self, organization_id: uuid.UUID, budget: Budget, update_data: dict[str, Any]
    ) -> Budget:
        """Update budget attributes and increment revision if limits change."""
        revision_increment_needed = False
        if "amount" in update_data and update_data["amount"] is not None and update_data["amount"] != budget.amount:
            revision_increment_needed = True
        if (
            "alert_threshold_percent" in update_data
            and update_data["alert_threshold_percent"] is not None
            and update_data["alert_threshold_percent"] != budget.alert_threshold_percent
        ):
            revision_increment_needed = True

        for field, value in update_data.items():
            if hasattr(budget, field) and value is not None:
                setattr(budget, field, value)

        if revision_increment_needed:
            budget.revision += 1

        await self.session.flush()
        return await self.get_budget_by_id(organization_id, budget.id)  # type: ignore

    async def delete_budget(self, organization_id: uuid.UUID, budget: Budget) -> None:
        """Delete a budget and cascade delete its alerts."""
        await self.session.delete(budget)
        await self.session.flush()

    async def calculate_current_month_spend(
        self,
        organization_id: uuid.UUID,
        budget: Budget,
        org_currency: str,
    ) -> Decimal:
        """Calculate live current-month spend matching the stored procedure logic strictly in UTC.
        
        Specification: docs/system-design.md §14.3
        - Bounds: [v_period_start, v_period_end) where start is beginning of current UTC month.
        - ORGANIZATION: SUM(cr.converted_cost_amount)
        - TEAM: SUM(ca.allocated_converted_amount) for projects under budget.team_id
        - PROJECT: SUM(ca.allocated_converted_amount) for budget.project_id
        """
        utc_now = datetime.now(timezone.utc).date()
        month_start = date(utc_now.year, utc_now.month, 1)
        next_month = date(utc_now.year + 1, 1, 1) if utc_now.month == 12 else date(utc_now.year, utc_now.month + 1, 1)

        if budget.scope == "ORGANIZATION":
            query = select(
                func.coalesce(func.sum(CostRecord.converted_cost_amount), Decimal("0.0000"))
            ).where(
                CostRecord.organization_id == organization_id,
                CostRecord.converted_currency == org_currency,
                CostRecord.billing_date >= month_start,
                CostRecord.billing_date < next_month,
            )
            res = await self.session.execute(query)
            return Decimal(str(res.scalar() or "0.0000"))

        elif budget.scope == "TEAM":
            query = (
                select(
                    func.coalesce(func.sum(CostAllocation.allocated_converted_amount), Decimal("0.0000"))
                )
                .join(CostRecord, CostAllocation.cost_record_id == CostRecord.id)
                .join(Project, CostAllocation.project_id == Project.id)
                .where(
                    CostAllocation.organization_id == organization_id,
                    Project.team_id == budget.team_id,
                    CostRecord.converted_currency == org_currency,
                    CostRecord.billing_date >= month_start,
                    CostRecord.billing_date < next_month,
                )
            )
            res = await self.session.execute(query)
            return Decimal(str(res.scalar() or "0.0000"))

        elif budget.scope == "PROJECT":
            query = (
                select(
                    func.coalesce(func.sum(CostAllocation.allocated_converted_amount), Decimal("0.0000"))
                )
                .join(CostRecord, CostAllocation.cost_record_id == CostRecord.id)
                .where(
                    CostAllocation.organization_id == organization_id,
                    CostAllocation.project_id == budget.project_id,
                    CostRecord.converted_currency == org_currency,
                    CostRecord.billing_date >= month_start,
                    CostRecord.billing_date < next_month,
                )
            )
            res = await self.session.execute(query)
            return Decimal(str(res.scalar() or "0.0000"))

        return Decimal("0.0000")

    async def execute_proc_evaluate_budgets(self, organization_id: uuid.UUID) -> tuple[int, int]:
        """Invoke stored procedure `proc_evaluate_budgets(p_org_id UUID)` and return stats."""
        # 1. Pre-execution alert count for current month
        utc_now = datetime.now(timezone.utc).date()
        month_start = date(utc_now.year, utc_now.month, 1)

        pre_alerts_res = await self.session.execute(
            select(func.count(Alert.id)).where(
                Alert.organization_id == organization_id,
                Alert.period_start_date == month_start,
            )
        )
        pre_count = pre_alerts_res.scalar() or 0

        # 2. Call stored procedure
        await self.session.execute(
            text("CALL proc_evaluate_budgets(:org_id)"),
            {"org_id": organization_id},
        )
        await self.session.flush()

        # 3. Post-execution count & active budgets count
        post_alerts_res = await self.session.execute(
            select(func.count(Alert.id)).where(
                Alert.organization_id == organization_id,
                Alert.period_start_date == month_start,
            )
        )
        post_count = post_alerts_res.scalar() or 0
        new_alerts = max(0, post_count - pre_count)

        budgets_cnt_res = await self.session.execute(
            select(func.count(Budget.id)).where(
                Budget.organization_id == organization_id,
                Budget.is_active.is_(True),
                Budget.period == "MONTHLY",
            )
        )
        budgets_evaluated = budgets_cnt_res.scalar() or 0

        return budgets_evaluated, new_alerts

    async def list_alerts(
        self,
        organization_id: uuid.UUID,
        is_acknowledged: bool | None = None,
        severity: str | None = None,
        scope: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        """Retrieve paginated alerts strictly scoped to caller's organization."""
        offset = (page - 1) * page_size

        query = (
            select(
                Alert.id,
                Alert.organization_id,
                Alert.scope,
                Alert.budget_id,
                Budget.name.label("budget_name"),
                Alert.team_id,
                Team.name.label("team_name"),
                Alert.project_id,
                Project.name.label("project_name"),
                Alert.period_start_date,
                Alert.severity,
                Alert.alert_type,
                Alert.threshold_percent_triggered,
                Alert.idempotency_key,
                Alert.title,
                Alert.message,
                Alert.rationale_json,
                Alert.is_acknowledged,
                Alert.acknowledged_by,
                User.full_name.label("acknowledged_by_name"),
                Alert.created_at,
            )
            .outerjoin(Budget, Alert.budget_id == Budget.id)
            .outerjoin(Team, Alert.team_id == Team.id)
            .outerjoin(Project, Alert.project_id == Project.id)
            .outerjoin(User, Alert.acknowledged_by == User.id)
            .where(Alert.organization_id == organization_id)
        )

        if is_acknowledged is not None:
            query = query.where(Alert.is_acknowledged == is_acknowledged)
        if severity is not None:
            query = query.where(Alert.severity == severity.upper())
        if scope is not None:
            query = query.where(Alert.scope == scope.upper())

        count_stmt = select(func.count()).select_from(query.subquery())
        total = (await self.session.execute(count_stmt)).scalar() or 0

        paginated = query.order_by(Alert.created_at.desc()).offset(offset).limit(page_size)
        rows = (await self.session.execute(paginated)).mappings().all()

        return [dict(r) for r in rows], total

    async def get_unread_alerts_count(self, organization_id: uuid.UUID) -> int:
        """Count unacknowledged alerts for active tenant."""
        res = await self.session.execute(
            select(func.count(Alert.id)).where(
                Alert.organization_id == organization_id,
                Alert.is_acknowledged.is_(False),
            )
        )
        return res.scalar() or 0

    async def acknowledge_alert(
        self,
        organization_id: uuid.UUID,
        alert_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Alert | None:
        """Acknowledge alert. Enforces trigger `trg_validate_alert_acknowledger_membership`."""
        alert = await self.session.get(Alert, alert_id)
        if not alert or alert.organization_id != organization_id:
            return None

        alert.is_acknowledged = True
        alert.acknowledged_by = user_id
        await self.session.flush()
        return alert
