"""Pydantic schemas for cost allocation rules, targets, executions, and reconciliation.

Authoritative specification: docs/system-design.md v2.0.0 (§5.2, §12.2, §14.5, §16 #24–28).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AllocationRuleTargetCreate(BaseModel):
    """Target project split percentage."""

    project_id: uuid.UUID
    allocation_percentage: Decimal = Field(..., gt=Decimal("0.00"), le=Decimal("100.00"))


class AllocationRuleTargetResponse(BaseModel):
    """Public target split representation."""

    id: uuid.UUID
    project_id: uuid.UUID
    project_name: str | None = None
    allocation_percentage: Decimal

    model_config = ConfigDict(from_attributes=True)


class AllocationRuleCreate(BaseModel):
    """Payload for creating a priority allocation rule with targets."""

    rule_name: str = Field(..., min_length=1, max_length=100)
    priority: int = Field(default=100, gt=0)
    rule_type: str = Field(default="DIRECT")
    match_provider: str | None = Field(default=None)
    match_cloud_account_id: uuid.UUID | None = None
    match_tag_key: str | None = Field(default=None, max_length=50)
    match_tag_value: str | None = Field(default=None, max_length=100)
    match_service_pattern: str | None = Field(default=None, max_length=100)
    match_resource_pattern: str | None = Field(default=None, max_length=150)
    is_active: bool = True
    targets: list[AllocationRuleTargetCreate] = Field(..., min_length=1)

    @field_validator("rule_type")
    @classmethod
    def validate_rule_type(cls, v: str) -> str:
        upper = v.upper()
        if upper not in ("DIRECT", "SHARED_SPLIT"):
            raise ValueError("rule_type must be either 'DIRECT' or 'SHARED_SPLIT'")
        return upper

    @field_validator("match_provider")
    @classmethod
    def validate_provider(cls, v: str | None) -> str | None:
        if v is None:
            return None
        upper = v.upper()
        if upper not in ("AWS", "AZURE", "ALL"):
            raise ValueError("match_provider must be 'AWS', 'AZURE', 'ALL', or null")
        return upper


class AllocationRuleUpdate(BaseModel):
    """Payload for updating an allocation rule."""

    rule_name: str | None = Field(default=None, min_length=1, max_length=100)
    priority: int | None = Field(default=None, gt=0)
    rule_type: str | None = None
    match_provider: str | None = None
    match_cloud_account_id: uuid.UUID | None = None
    match_tag_key: str | None = None
    match_tag_value: str | None = None
    match_service_pattern: str | None = None
    match_resource_pattern: str | None = None
    is_active: bool | None = None
    targets: list[AllocationRuleTargetCreate] | None = None

    @field_validator("rule_type")
    @classmethod
    def validate_rule_type(cls, v: str | None) -> str | None:
        if v is None:
            return None
        upper = v.upper()
        if upper not in ("DIRECT", "SHARED_SPLIT"):
            raise ValueError("rule_type must be either 'DIRECT' or 'SHARED_SPLIT'")
        return upper

    @field_validator("match_provider")
    @classmethod
    def validate_provider(cls, v: str | None) -> str | None:
        if v is None:
            return None
        upper = v.upper()
        if upper not in ("AWS", "AZURE", "ALL"):
            raise ValueError("match_provider must be 'AWS', 'AZURE', 'ALL', or null")
        return upper


class AllocationRuleResponse(BaseModel):
    """Full allocation rule response including target project splits."""

    id: uuid.UUID
    organization_id: uuid.UUID
    priority: int
    rule_name: str
    rule_type: str
    match_provider: str | None = None
    match_cloud_account_id: uuid.UUID | None = None
    match_tag_key: str | None = None
    match_tag_value: str | None = None
    match_service_pattern: str | None = None
    match_resource_pattern: str | None = None
    is_active: bool
    created_at: datetime
    targets: list[AllocationRuleTargetResponse] = []

    model_config = ConfigDict(from_attributes=True)


class ApplyAllocationsRequest(BaseModel):
    """Date-bounded automated allocation execution request."""

    start_date: date | None = None
    end_date: date | None = None


class ApplyAllocationsResponse(BaseModel):
    """Execution summary of automated allocation run."""

    status: str = "COMPLETED"
    allocated_count: int
    remaining_unallocated: int
    total_processed: int
    direct_tag_matched_count: int = 0
    rule_matched_count: int = 0


class ManualSplitItem(BaseModel):
    """Single project target split in manual allocation."""

    project_id: uuid.UUID
    allocation_percentage: Decimal = Field(..., gt=Decimal("0.00"), le=Decimal("100.00"))


class ManualSplitRequest(BaseModel):
    """Payload for manual allocation split across projects (§16 #28)."""

    splits: list[ManualSplitItem] = Field(..., min_length=1)


class CostAllocationResponse(BaseModel):
    """Public allocated cost line item."""

    id: int
    organization_id: uuid.UUID
    cost_record_id: int
    project_id: uuid.UUID
    project_name: str | None = None
    team_name: str | None = None
    allocation_rule_id: uuid.UUID | None = None
    allocation_percentage: Decimal
    allocated_converted_amount: Decimal
    allocation_method: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class UnallocatedCostRecordItem(BaseModel):
    """Single unallocated or partially allocated billing line item (§16 #24)."""

    cost_record_id: int
    billing_date: date
    service_name: str
    resource_id: str
    resource_name: str | None = None
    original_cost_amount: Decimal
    original_currency: str
    converted_cost_amount: Decimal
    converted_currency: str
    allocated_amount: Decimal
    residual_amount: Decimal
    tags_json: dict[str, Any] | None = None

    model_config = ConfigDict(from_attributes=True)


class UnallocatedCostRecordsResponse(BaseModel):
    """Paginated list of unallocated billing lines."""

    items: list[UnallocatedCostRecordItem]
    total: int
    page: int
    page_size: int


class AllocationBreakdownItem(BaseModel):
    """Spending breakdown by dimension in allocation summary."""

    id: uuid.UUID
    name: str
    allocated_amount: Decimal
    percentage_of_total: Decimal


class AllocationSummaryResponse(BaseModel):
    """Reconciliation and KPI summary of allocated vs unallocated expenditure."""

    total_cost_records: int
    allocated_cost_records: int
    unallocated_cost_records: int
    total_converted_amount: Decimal
    total_allocated_amount: Decimal
    total_unallocated_amount: Decimal
    allocation_percentage: Decimal
    currency: str
    by_team: list[AllocationBreakdownItem] = []
    by_project: list[AllocationBreakdownItem] = []
