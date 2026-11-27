"""Pydantic schemas for Cost Intelligence, Anomaly Detection, Recommendations, and Analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AnomalyResponse(BaseModel):
    """Spend spike anomaly alert representation (INTEL-01, Endpoint #36)."""

    id: uuid.UUID
    organization_id: uuid.UUID
    scope: str
    service_name: str | None = None
    period_start_date: date
    severity: str
    alert_type: str = "ANOMALY_SPIKE"
    title: str
    message: str
    rationale_json: dict[str, Any] | None = None
    is_acknowledged: bool = False
    acknowledged_by: uuid.UUID | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class AnomalyListResponse(BaseModel):
    """Paginated or listed anomalies response."""

    items: list[AnomalyResponse]
    total: int


class CostRecommendationResponse(BaseModel):
    """Advisory cost recommendation model (INTEL-02–04, Endpoint #37)."""

    id: uuid.UUID
    organization_id: uuid.UUID
    scope: str
    team_id: uuid.UUID | None = None
    project_id: uuid.UUID | None = None
    team_name: str | None = None
    project_name: str | None = None
    rule_code: str
    title: str
    description: str
    estimated_monthly_savings: Decimal
    rationale: str
    rationale_json: dict[str, Any] | None = None
    analysis_window_days: int
    is_advisory_only: bool = True
    status: str = "OPEN"
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CostRecommendationListResponse(BaseModel):
    """List of advisory cost recommendations."""

    items: list[CostRecommendationResponse]
    total: int


class AnalyzeIntelligenceRequest(BaseModel):
    """Payload to trigger deterministic INTEL-01 to 04 evaluation (Endpoint #38)."""

    lookback_days: int = Field(default=30, ge=7, le=90, description="Trailing analysis window in days")


class AnalyzeIntelligenceResponse(BaseModel):
    """Results summary of intelligence analysis run."""

    status: str = "SUCCESS"
    anomalies_detected: int
    recommendations_generated: int
    details: dict[str, Any]


class UpdateRecommendationStatusRequest(BaseModel):
    """Payload for updating recommendation lifecycle state."""

    status: str = Field(..., description="Target lifecycle state: REVIEWED, DISMISSED, or IMPLEMENTED")
    reason: str | None = Field(default=None, description="Optional justification or operational context")
    notes: str | None = Field(default=None, description="Optional implementation notes")

    @field_validator("status")
    @classmethod
    def validate_status(cls, v: str) -> str:
        upper = v.upper()
        if upper not in ("REVIEWED", "DISMISSED", "IMPLEMENTED", "OPEN"):
            raise ValueError("status must be 'REVIEWED', 'DISMISSED', 'IMPLEMENTED', or 'OPEN'")
        return upper


class HistoricalComparisonItem(BaseModel):
    """Period-over-period cost comparison line."""

    key: str
    label: str
    current_spend: Decimal
    previous_spend: Decimal
    absolute_change: Decimal
    percentage_change: float | None = None
    currency: str


class CostGrowthContributorItem(BaseModel):
    """Top contributor to overall cost growth between periods."""

    dimension: str
    entity_id: str
    entity_name: str
    current_period_spend: Decimal
    previous_period_spend: Decimal
    growth_amount: Decimal
    growth_rate_pct: float | None = None
    contribution_to_total_growth_pct: float | None = None
    currency: str


class SavingsSummaryResponse(BaseModel):
    """Summary of potential savings across advisory recommendations."""

    total_potential_monthly_savings: Decimal
    total_illustrative_monthly_savings: Decimal = Decimal("0.00")
    total_realized_monthly_savings: Decimal = Decimal("0.00")
    open_recommendations_count: int
    reviewed_recommendations_count: int
    implemented_recommendations_count: int
    dismissed_recommendations_count: int
    savings_by_category: dict[str, Decimal] = {}
    illustrative_savings_by_category: dict[str, Decimal] = {}
    currency: str


class AnalyticsSummaryResponse(BaseModel):
    """Dashboard KPI analytics summary (Endpoint #39)."""

    total_spend: Decimal
    allocated_spend: Decimal
    unallocated_spend: Decimal
    avg_budget_utilization: float
    currency: str


class AnalyticsTrendSeriesItem(BaseModel):
    """Time-series spend trend item (Endpoint #40)."""

    period: str
    spend: Decimal
    currency: str


class AnalyticsTrendsResponse(BaseModel):
    """Time-series spend trend series (Endpoint #40)."""

    series: list[AnalyticsTrendSeriesItem]


class AnalyticsBreakdownItem(BaseModel):
    """Categorical spend breakdown item (Endpoint #41)."""

    key: str
    label: str
    spend: Decimal
    percentage: float
    currency: str


class AnalyticsBreakdownResponse(BaseModel):
    """Categorical spend breakdown response (Endpoint #41)."""

    items: list[AnalyticsBreakdownItem]
