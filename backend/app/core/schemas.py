"""Standardized Pydantic schemas for API envelopes and common payloads."""

from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class ErrorDetail(BaseModel):
    """Specific field-level or attribute-level issue description."""

    field: str | None = Field(default=None, description="Path or name of the invalid field")
    issue: str = Field(description="Descriptive explanation of the validation or business failure")


class ErrorBody(BaseModel):
    """Structured error payload matching System Design §23.2."""

    code: str = Field(description="Machine-readable error classification code")
    message: str = Field(description="Human-readable summary of the error")
    details: list[ErrorDetail] = Field(
        default_factory=list, description="Array of granular error details"
    )
    request_id: str = Field(description="Unique correlation identifier for the request")
    timestamp: str = Field(
        default_factory=utc_now_iso, description="ISO 8601 UTC timestamp of occurrence"
    )


class ErrorEnvelope(BaseModel):
    """Standard top-level error response envelope wrapping error body."""

    error: ErrorBody


class HealthResponse(BaseModel):
    """Health check payload matching System Design §16 (#44)."""

    status: str = Field(description="Overall service operational status ('ok' or 'error')")
    database: str = Field(
        description="PostgreSQL connectivity ping status ('connected' or 'disconnected')"
    )


class DataEnvelope(BaseModel):
    """Standard generic data response envelope for successful operations."""

    data: Any
