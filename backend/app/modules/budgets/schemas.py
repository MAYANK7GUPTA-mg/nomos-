"""Pydantic schemas for budgets, stored procedure evaluation, and alert center.

Authoritative specification: docs/system-design.md v2.0.0 (§5.3, §12.4, §14.3, §16 #29–35).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class BudgetCreate(BaseModel):
    """Payload for creating a monthly budget at Org, Team, or Project scope."""

    name: str = Field(..., min_length=1, max_length=100)
    scope: str = Field(..., description="ORGANIZATION, TEAM, or PROJECT")
    team_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    amount: Decimal = Field(..., gt=Decimal("0.00"), description="Monthly limit in org currency")
    period: str = Field(default="MONTHLY")
    alert_threshold_percent: int = Field(default=80, ge=1, le=200)

    @field_validator("scope")
    @classmethod
    def validate_scope(cls, v: str) -> str:
        upper = v.upper()
        if upper not in ("ORGANIZATION", "TEAM", "PROJECT"):
            raise ValueError("scope must be 'ORGANIZATION', 'TEAM', or 'PROJECT'")
        return upper

    @field_validator("period")
    @classmethod
    def validate_period(cls, v: str) -> str:
        upper = v.upper()
        if upper != "MONTHLY":
            raise ValueError("Initial release exclusively supports 'MONTHLY' budget periods")
        return upper


class BudgetUpdate(BaseModel):
    """Payload for updating an existing budget. Triggers revision increment when limits change."""

    name: str | None = Field(default=None, min_length=1, max_length=100)
    amount: Decimal | None = Field(default=None, gt=Decimal("0.00"))
    alert_threshold_percent: int | None = Field(default=None, ge=1, le=200)
    is_active: bool | None = None


class BudgetResponse(BaseModel):
    """Standard budget response."""

    id: uuid.UUID
    organization_id: uuid.UUID
    scope: str
    team_id: uuid.UUID | None = None
    team_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    name: str
    amount: Decimal
    period: str
    alert_threshold_percent: int
    revision: int
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BudgetResponseWithSpend(BudgetResponse):
    """Enhanced budget model including live calculated current-month spend and utilization."""

    current_spend: Decimal
    remaining_amount: Decimal
    utilization_percent: Decimal
    status: str = "OK"  # "OK", "WARNING", "CRITICAL"
    currency: str = "USD"


class EvaluateBudgetsResponse(BaseModel):
    """Response returned upon explicit invocation of proc_evaluate_budgets."""

    status: str = "SUCCESS"
    message: str = "Budget evaluation completed successfully"
    budgets_evaluated: int
    alerts_generated: int


class AlertResponse(BaseModel):
    """Public representation of an in-app threshold or anomaly alert."""

    id: uuid.UUID
    organization_id: uuid.UUID
    scope: str
    budget_id: uuid.UUID | None = None
    budget_name: str | None = None
    team_id: uuid.UUID | None = None
    team_name: str | None = None
    project_id: uuid.UUID | None = None
    project_name: str | None = None
    period_start_date: date
    severity: str
    alert_type: str
    threshold_percent_triggered: int | None = None
    idempotency_key: str | None = None
    title: str
    message: str
    rationale_json: dict[str, Any] | None = None
    is_acknowledged: bool
    acknowledged_by: uuid.UUID | None = None
    acknowledged_by_name: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AlertUnreadCountResponse(BaseModel):
    """Count of unacknowledged alerts for badges in UI header."""

    unread_count: int
