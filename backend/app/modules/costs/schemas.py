"""Pydantic schemas for cost ingestion, cost records, and analytics.

Authoritative specification: docs/system-design.md v2.0.0 (§16).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreateCloudAccountRequest(BaseModel):
    """Payload for registering a workspace-scoped CSV_ONLY or SYNTHETIC cloud account."""

    provider: Literal["AWS", "AZURE"]
    connection_mode: Literal["CSV_ONLY", "SYNTHETIC"] = "CSV_ONLY"
    account_name: str = Field(min_length=2, max_length=100)
    account_identifier: str = Field(min_length=2, max_length=100)

    model_config = ConfigDict(extra="forbid")

    @field_validator("provider", "connection_mode", mode="before")
    @classmethod
    def normalize_enum_fields(cls, value: str) -> str:
        """Normalize provider and connection_mode to uppercase."""
        if isinstance(value, str):
            return value.strip().upper()
        return value

    @field_validator("account_name", "account_identifier")
    @classmethod
    def strip_required_text(cls, value: str) -> str:
        """Trim surrounding whitespace and reject blank values."""
        cleaned = value.strip()
        if len(cleaned) < 2:
            raise ValueError("Value must be at least 2 non-whitespace characters.")
        return cleaned


class CloudAccountResponse(BaseModel):
    """Cloud provider account representation."""

    id: uuid.UUID
    organization_id: uuid.UUID
    provider: str
    connection_mode: str
    account_name: str
    account_identifier: str
    is_active: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IngestionRowErrorResponse(BaseModel):
    """Row-level validation error detail."""

    id: int
    row_number: int
    raw_snippet: str | None = None
    error_message: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class IngestionBatchResponse(BaseModel):
    """Ingestion batch summary status."""

    id: uuid.UUID
    organization_id: uuid.UUID
    cloud_account_id: uuid.UUID | None = None
    source_type: str
    dedup_confidence: str
    restatement_mode: str
    file_name: str | None = None
    status: str
    total_rows: int
    ingested_rows: int
    revised_rows: int
    duplicate_rows: int
    conflict_skipped_rows: int
    unallocated_rows: int
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CostRecordResponse(BaseModel):
    """Normalized cost line item record."""

    id: int
    organization_id: uuid.UUID
    cloud_account_id: uuid.UUID
    billing_date: date
    provider_line_item_id: str | None = None
    service_name: str
    resource_id: str
    resource_name: str | None = None
    region: str
    sku_id: str | None = None
    meter_name: str | None = None
    usage_type: str | None = None
    charge_type: str | None = None
    pricing_unit: str | None = None
    usage_quantity: Decimal
    original_cost_amount: Decimal
    original_currency: str
    converted_cost_amount: Decimal
    converted_currency: str
    exchange_rate: Decimal
    tags_json: dict | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class CostRecordsPaginatedResponse(BaseModel):
    """Paginated collection of cost records."""

    items: list[CostRecordResponse]
    total: int
    page: int
    page_size: int
    total_pages: int


class CostSummaryResponse(BaseModel):
    """Executive KPI summary metrics (§16)."""

    total_expenditure: Decimal
    current_month_expenditure: Decimal
    previous_month_expenditure: Decimal
    mom_percentage_change: float | None = None
    total_cost_records: int
    active_cloud_accounts: int
    total_ingestion_batches: int
    currency: str


class MonthlySpendingTrendItem(BaseModel):
    """Single month aggregate spending data point."""

    billing_month: str
    total_spend: Decimal
    currency: str


class SpendingBreakdownItem(BaseModel):
    """Categorical spending breakdown slice."""

    key: str
    label: str
    spend: Decimal
    percentage: float
    currency: str
    secondary_label: str | None = None


class CsvIngestResponse(BaseModel):
    """Result of CSV ingestion processing."""

    batch_id: uuid.UUID
    status: str
    total_rows: int
    ingested_rows: int
    duplicate_rows: int
    error_rows: int
    message: str
    errors: list[IngestionRowErrorResponse] = Field(default_factory=list)


class DeleteIngestionBatchResponse(BaseModel):
    """Result of removing an uploaded ingestion batch and its cost records."""

    batch_id: uuid.UUID
    file_name: str | None = None
    deleted_cost_records: int
    message: str
