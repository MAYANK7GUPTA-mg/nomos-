"""Business service orchestrating monthly budgets, stored procedure evaluation, and alerts.

Authoritative specification: docs/system-design.md v2.0.0 (§5.3, §10.3, §12.4, §14.3, §16 #29–35).
Features:
- Live multi-scope UTC monthly spend calculations (ORGANIZATION, TEAM, PROJECT)
- Execution of database stored procedure proc_evaluate_budgets
- Deterministic idempotency key deduplication
- Trigger-enforced alert acknowledgement
- Tenant isolation and append-only audit logging
"""

import uuid
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.modules.auth.models import AuditLog, Organization, Team
from app.modules.budgets.repository import BudgetRepository
from app.modules.budgets.schemas import (
    AlertResponse,
    AlertUnreadCountResponse,
    BudgetCreate,
    BudgetResponse,
    BudgetResponseWithSpend,
    BudgetUpdate,
    EvaluateBudgetsResponse,
)
from app.modules.costs.models import Budget, Project


class BudgetService:
    """Service layer for budget lifecycle, evaluation, and alert management."""

    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = BudgetRepository(session)

    async def _log_audit(
        self,
        org_id: uuid.UUID,
        user_id: uuid.UUID | None,
        action: str,
        resource_id: str | None,
        details: dict[str, Any] | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Persist append-only audit record."""
        log = AuditLog(
            organization_id=org_id,
            user_id=user_id,
            action=action,
            resource_type="BUDGET",
            resource_id=resource_id,
            details_json=details,
            ip_address=ip_address,
        )
        self.session.add(log)

    async def _get_org_currency(self, org_id: uuid.UUID) -> str:
        """Fetch tenant reporting currency."""
        org = await self.session.get(Organization, org_id)
        if not org:
            raise NotFoundError("Tenant organization not found")
        return org.default_currency

    async def _validate_budget_scope(
        self,
        org_id: uuid.UUID,
        scope: str,
        team_id: uuid.UUID | None,
        project_id: uuid.UUID | None,
    ) -> None:
        """Enforce database CHECK constraint `chk_budgets_scope` and verify tenant ownership."""
        if scope == "ORGANIZATION":
            if team_id is not None or project_id is not None:
                raise ValidationError("ORGANIZATION scope requires team_id and project_id to be null")

        elif scope == "TEAM":
            if team_id is None or project_id is not None:
                raise ValidationError("TEAM scope requires team_id to be specified and project_id to be null")
            # Verify team exists in caller's organization
            team = await self.session.execute(
                select(Team).where(Team.organization_id == org_id, Team.id == team_id)
            )
            if team.scalar_one_or_none() is None:
                raise ValidationError(f"Team {team_id} not found in caller's organization")

        elif scope == "PROJECT":
            if project_id is None or team_id is not None:
                raise ValidationError("PROJECT scope requires project_id to be specified and team_id to be null")
            # Verify project exists in caller's organization
            proj = await self.session.execute(
                select(Project).where(Project.organization_id == org_id, Project.id == project_id)
            )
            if proj.scalar_one_or_none() is None:
                raise ValidationError(f"Project {project_id} not found in caller's organization")

    def _determine_budget_status(
        self, utilization_percent: Decimal, alert_threshold_percent: int
    ) -> str:
        """Classify budget health tier."""
        if utilization_percent >= Decimal("100.00"):
            return "CRITICAL"
        elif utilization_percent >= Decimal(str(alert_threshold_percent)):
            return "WARNING"
        return "OK"

    async def list_budgets(
        self,
        organization_id: uuid.UUID,
        scope: str | None = None,
        is_active: bool | None = None,
    ) -> list[BudgetResponseWithSpend]:
        """List budgets decorated with current UTC month live spend and utilization."""
        org_currency = await self._get_org_currency(organization_id)
        budgets = await self.repository.list_budgets(organization_id, scope=scope, is_active=is_active)

        # Pre-fetch teams map for friendly display
        teams_res = await self.session.execute(
            select(Team).where(Team.organization_id == organization_id)
        )
        teams_map = {t.id: t.name for t in teams_res.scalars().all()}

        results: list[BudgetResponseWithSpend] = []
        for b in budgets:
            spend = await self.repository.calculate_current_month_spend(
                organization_id, b, org_currency
            )
            remaining = b.amount - spend
            utilization = (
                round((spend / b.amount) * Decimal("100.00"), 2)
                if b.amount > Decimal("0.00")
                else Decimal("0.00")
            )
            status_val = self._determine_budget_status(utilization, b.alert_threshold_percent)

            team_name = teams_map.get(b.team_id) if b.team_id else None
            project_name = b.project.name if b.project else None

            results.append(
                BudgetResponseWithSpend(
                    id=b.id,
                    organization_id=b.organization_id,
                    scope=b.scope,
                    team_id=b.team_id,
                    team_name=team_name,
                    project_id=b.project_id,
                    project_name=project_name,
                    name=b.name,
                    amount=b.amount,
                    period=b.period,
                    alert_threshold_percent=b.alert_threshold_percent,
                    revision=b.revision,
                    is_active=b.is_active,
                    created_at=b.created_at,
                    current_spend=spend,
                    remaining_amount=remaining,
                    utilization_percent=utilization,
                    status=status_val,
                    currency=org_currency,
                )
            )
        return results

    async def get_budget(
        self, organization_id: uuid.UUID, budget_id: uuid.UUID
    ) -> BudgetResponseWithSpend:
        """Fetch single budget with current spend and utilization."""
        org_currency = await self._get_org_currency(organization_id)
        b = await self.repository.get_budget_by_id(organization_id, budget_id)
        if not b:
            raise NotFoundError("Budget not found.")

        team_name = None
        if b.team_id:
            team = await self.session.get(Team, b.team_id)
            if team:
                team_name = team.name

        spend = await self.repository.calculate_current_month_spend(
            organization_id, b, org_currency
        )
        remaining = b.amount - spend
        utilization = (
            round((spend / b.amount) * Decimal("100.00"), 2)
            if b.amount > Decimal("0.00")
            else Decimal("0.00")
        )
        status_val = self._determine_budget_status(utilization, b.alert_threshold_percent)

        return BudgetResponseWithSpend(
            id=b.id,
            organization_id=b.organization_id,
            scope=b.scope,
            team_id=b.team_id,
            team_name=team_name,
            project_id=b.project_id,
            project_name=b.project.name if b.project else None,
            name=b.name,
            amount=b.amount,
            period=b.period,
            alert_threshold_percent=b.alert_threshold_percent,
            revision=b.revision,
            is_active=b.is_active,
            created_at=b.created_at,
            current_spend=spend,
            remaining_amount=remaining,
            utilization_percent=utilization,
            status=status_val,
            currency=org_currency,
        )

    async def create_budget(
        self,
        organization_id: uuid.UUID,
        payload: BudgetCreate,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> BudgetResponseWithSpend:
        """Create new monthly budget and validate scope rules."""
        await self._validate_budget_scope(
            organization_id, payload.scope, payload.team_id, payload.project_id
        )

        # Check unique budget name per organization
        existing = await self.session.execute(
            select(Budget).where(
                Budget.organization_id == organization_id,
                Budget.name == payload.name.strip(),
            )
        )
        if existing.scalar_one_or_none() is not None:
            raise ConflictError(f"A budget named '{payload.name}' already exists in this organization")

        budget_data = payload.model_dump()
        budget_data["name"] = payload.name.strip()
        budget = await self.repository.create_budget(organization_id, budget_data)

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="BUDGET_CREATE",
            resource_id=str(budget.id),
            details={"name": budget.name, "amount": str(budget.amount), "scope": budget.scope},
            ip_address=ip_address,
        )

        return await self.get_budget(organization_id, budget.id)

    async def update_budget(
        self,
        organization_id: uuid.UUID,
        budget_id: uuid.UUID,
        payload: BudgetUpdate,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> BudgetResponseWithSpend:
        """Update budget attributes and increment revision upon limit adjustments."""
        budget = await self.repository.get_budget_by_id(organization_id, budget_id)
        if not budget:
            raise NotFoundError("Budget not found.")

        if payload.name and payload.name.strip() != budget.name:
            existing = await self.session.execute(
                select(Budget).where(
                    Budget.organization_id == organization_id,
                    Budget.name == payload.name.strip(),
                    Budget.id != budget_id,
                )
            )
            if existing.scalar_one_or_none() is not None:
                raise ConflictError(f"A budget named '{payload.name}' already exists in this organization")

        update_data = payload.model_dump(exclude_unset=True)
        if "name" in update_data and update_data["name"]:
            update_data["name"] = update_data["name"].strip()

        old_amount = budget.amount
        updated = await self.repository.update_budget(organization_id, budget, update_data)

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="BUDGET_UPDATE",
            resource_id=str(budget.id),
            details={
                "name": updated.name,
                "amount": str(updated.amount),
                "revision": updated.revision,
                "old_amount": str(old_amount),
            },
            ip_address=ip_address,
        )

        return await self.get_budget(organization_id, updated.id)

    async def delete_budget(
        self,
        organization_id: uuid.UUID,
        budget_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> None:
        """Delete budget."""
        budget = await self.repository.get_budget_by_id(organization_id, budget_id)
        if not budget:
            raise NotFoundError("Budget not found.")

        name = budget.name
        await self.repository.delete_budget(organization_id, budget)

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="BUDGET_DELETE",
            resource_id=str(budget_id),
            details={"name": name},
            ip_address=ip_address,
        )

    async def evaluate_budgets(
        self,
        organization_id: uuid.UUID,
        user_id: uuid.UUID | None = None,
        ip_address: str | None = None,
    ) -> EvaluateBudgetsResponse:
        """Trigger database stored procedure `proc_evaluate_budgets(p_org_id UUID)`."""
        budgets_evaluated, alerts_generated = await self.repository.execute_proc_evaluate_budgets(
            organization_id
        )

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="BUDGET_EVALUATION",
            resource_id=None,
            details={
                "budgets_evaluated": budgets_evaluated,
                "alerts_generated": alerts_generated,
            },
            ip_address=ip_address,
        )

        return EvaluateBudgetsResponse(
            status="SUCCESS",
            message="Budget evaluation completed via stored procedure proc_evaluate_budgets",
            budgets_evaluated=budgets_evaluated,
            alerts_generated=alerts_generated,
        )

    async def list_alerts(
        self,
        organization_id: uuid.UUID,
        is_acknowledged: bool | None = None,
        severity: str | None = None,
        scope: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[AlertResponse], int]:
        """List alerts with detailed metadata."""
        rows, total = await self.repository.list_alerts(
            organization_id=organization_id,
            is_acknowledged=is_acknowledged,
            severity=severity,
            scope=scope,
            page=page,
            page_size=page_size,
        )
        return [AlertResponse(**r) for r in rows], total

    async def get_unread_count(self, organization_id: uuid.UUID) -> AlertUnreadCountResponse:
        """Count unacknowledged alerts for active tenant."""
        count = await self.repository.get_unread_alerts_count(organization_id)
        return AlertUnreadCountResponse(unread_count=count)

    async def acknowledge_alert(
        self,
        organization_id: uuid.UUID,
        alert_id: uuid.UUID,
        user_id: uuid.UUID,
        ip_address: str | None = None,
    ) -> AlertResponse:
        """Acknowledge active alert. Trigger `trg_validate_alert_acknowledger_membership` enforces role."""
        alert = await self.repository.acknowledge_alert(organization_id, alert_id, user_id)
        if not alert:
            raise NotFoundError("Alert not found in caller's organization.")

        await self._log_audit(
            org_id=organization_id,
            user_id=user_id,
            action="ALERT_ACKNOWLEDGE",
            resource_id=str(alert_id),
            details={"title": alert.title, "severity": alert.severity},
            ip_address=ip_address,
        )

        rows, _ = await self.repository.list_alerts(organization_id, page=1, page_size=1)
        # Fetch detailed row for this alert
        for r in rows:
            if r["id"] == alert_id:
                return AlertResponse(**r)

        return AlertResponse.model_validate(alert)
