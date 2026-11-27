"""Comprehensive tests for centralized exception handlers, standardized error envelopes, and request correlation security."""

import logging
from typing import Any

import httpx
from fastapi import APIRouter
from httpx import ASGITransport
from pydantic import BaseModel, Field
from sqlalchemy.exc import IntegrityError, OperationalError

from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
    ValidationError,
)
from app.core.middleware import sanitize_or_generate_request_id
from app.main import app

# Test router to trigger various exception conditions (named error_test_router to avoid pytest collection)
error_test_router = APIRouter(prefix="/api/v1/test-errors", tags=["test-errors"])


class DummyPayload(BaseModel):
    name: str = Field(min_length=3)
    allocation_percentage: float = Field(ge=0.0, le=100.0)


@error_test_router.post("/validation")
async def trigger_validation(payload: DummyPayload) -> dict[str, Any]:
    return {"status": "ok", "name": payload.name}


@error_test_router.get("/not-found")
async def trigger_not_found() -> None:
    raise NotFoundError("Entity with specified ID does not exist.")


@error_test_router.get("/conflict")
async def trigger_conflict() -> None:
    raise ConflictError("Duplicate rule target detected.")


@error_test_router.get("/forbidden")
async def trigger_forbidden() -> None:
    raise ForbiddenError("User is not authorized for tenant.")


@error_test_router.get("/unauthorized")
async def trigger_unauthorized() -> None:
    raise UnauthorizedError("JWT signature has expired.")


@error_test_router.get("/custom-validation")
async def trigger_custom_validation() -> None:
    raise ValidationError(
        "Total target percentages must equal 100.00%.",
        details=[{"field": "targets", "issue": "Sum is 105.00%."}],
    )


@error_test_router.get("/db-integrity")
async def trigger_db_integrity() -> None:
    raise IntegrityError("INSERT statement violating unique key", params={}, orig=Exception("uq_rule"))


@error_test_router.get("/db-operational")
async def trigger_db_operational() -> None:
    raise OperationalError("SELECT * FROM secret_table", params={}, orig=Exception("connection drop"))


@error_test_router.get("/db-connection-refused")
async def trigger_db_connection_refused() -> None:
    raise ConnectionRefusedError("private database host details")


@error_test_router.get("/unhandled-500")
async def trigger_unhandled() -> None:
    raise RuntimeError("Unexpected zero division or null pointer in calculation")


# Include the test router into app for verification
app.include_router(error_test_router)


# -----------------------------------------------------------------------------
# Request ID Middleware & Security Validation Tests
# -----------------------------------------------------------------------------


async def test_request_id_valid_incoming_is_preserved() -> None:
    """Verify safe incoming X-Request-ID is preserved and propagated."""
    valid_id = "test-client-req.12345_abc-XYZ"
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/health", headers={"X-Request-ID": valid_id})
    assert response.headers["x-request-id"] == valid_id


async def test_request_id_missing_generates_uuid4() -> None:
    """Verify missing X-Request-ID causes generation of a valid UUID4."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/openapi.json")
    assert response.status_code == 200
    req_id = response.headers.get("x-request-id", "")
    assert len(req_id) == 36
    assert req_id.count("-") == 4


async def test_request_id_excessively_long_replaced_with_uuid4() -> None:
    """Verify excessively long X-Request-ID (>128 chars) is safely replaced with a UUID4."""
    excessive_id = "a" * 150
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/openapi.json", headers={"X-Request-ID": excessive_id})
    req_id = response.headers.get("x-request-id", "")
    assert req_id != excessive_id
    assert len(req_id) == 36


async def test_request_id_control_characters_and_newlines_rejected() -> None:
    """Verify request IDs containing newlines or control characters are rejected to prevent log injection."""
    crlf_id = "req-123\r\nInjected-Header: malicious"
    newline_id = "req-123\nEvil-Log-Line"
    null_byte_id = "req-123\x00malicious"

    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        for bad_id in [crlf_id, newline_id, null_byte_id]:
            response = await client.get("/openapi.json", headers={"X-Request-ID": bad_id})
            res_id = response.headers.get("x-request-id", "")
            assert res_id != bad_id
            assert len(res_id) == 36


async def test_request_id_consistent_in_error_envelope_and_header() -> None:
    """Verify the exact same sanitized request ID appears in response header and error body."""
    custom_id = "audit-corr-id-998877"
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get(
            "/api/v1/test-errors/not-found", headers={"X-Request-ID": custom_id}
        )
    assert response.status_code == 404
    header_id = response.headers["x-request-id"]
    body_id = response.json()["error"]["request_id"]
    assert header_id == custom_id
    assert body_id == custom_id


async def test_request_completion_logging_retains_request_id(caplog) -> None:
    """Verify completion logging preserves request_id in log record before resetting ContextVar."""
    custom_id = "log-trace-id-554433"
    transport = ASGITransport(app=app)
    with caplog.at_level(logging.DEBUG, logger="app.middleware.request_id"):
        # Ensure caplog handler also receives the RequestIDFilter
        from app.core.logging import RequestIDFilter
        caplog.handler.addFilter(RequestIDFilter())
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            await client.get("/openapi.json", headers={"X-Request-ID": custom_id})

    # Find the completion log record
    finished_records = [r for r in caplog.records if "Request finished" in r.message]
    assert len(finished_records) >= 1
    record = finished_records[-1]
    assert hasattr(record, "request_id")
    assert record.request_id == custom_id


# -----------------------------------------------------------------------------
# Error Envelope & Sanitization Tests (§23.2)
# -----------------------------------------------------------------------------


async def test_404_not_found_standard_envelope() -> None:
    """Verify 404 Not Found returns structured ErrorEnvelope (§23.2)."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/not-found")
    assert response.status_code == 404
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "NOT_FOUND"
    assert data["error"]["message"] == "Entity with specified ID does not exist."
    assert "request_id" in data["error"]
    assert "timestamp" in data["error"]
    assert response.headers["x-request-id"] == data["error"]["request_id"]


async def test_422_validation_error_standard_envelope() -> None:
    """Verify 422 payload validation error returns ErrorEnvelope with structured details (§23.2)."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/api/v1/test-errors/validation",
            json={"name": "x", "allocation_percentage": 150.0},
        )
    assert response.status_code == 422
    data = response.json()
    assert "error" in data
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert data["error"]["message"] == "Request payload validation failed."
    assert len(data["error"]["details"]) == 2
    fields = [d["field"] for d in data["error"]["details"]]
    assert "name" in fields
    assert "allocation_percentage" in fields


async def test_custom_validation_error_envelope() -> None:
    """Verify custom business rule ValidationError maps to 422 with details."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/custom-validation")
    assert response.status_code == 422
    data = response.json()
    assert data["error"]["code"] == "VALIDATION_ERROR"
    assert data["error"]["details"] == [{"field": "targets", "issue": "Sum is 105.00%."}]


async def test_409_conflict_error_envelope() -> None:
    """Verify ConflictError maps to 409 with CONFLICT code."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/conflict")
    assert response.status_code == 409
    data = response.json()
    assert data["error"]["code"] == "CONFLICT"


async def test_403_forbidden_error_envelope() -> None:
    """Verify ForbiddenError maps to 403 with FORBIDDEN code."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/forbidden")
    assert response.status_code == 403
    data = response.json()
    assert data["error"]["code"] == "FORBIDDEN"


async def test_401_unauthorized_error_envelope() -> None:
    """Verify UnauthorizedError maps to 401 with UNAUTHORIZED code."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/unauthorized")
    assert response.status_code == 401
    data = response.json()
    assert data["error"]["code"] == "UNAUTHORIZED"


async def test_db_integrity_error_sanitization() -> None:
    """Verify database IntegrityError returns 409 and strips sensitive query text."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/db-integrity")
    assert response.status_code == 409
    data = response.json()
    assert data["error"]["code"] == "INTEGRITY_VIOLATION"
    # Ensure sensitive query text is not leaked
    assert "INSERT" not in data["error"]["message"]


async def test_db_operational_error_reports_service_unavailable_without_sql_text() -> None:
    """Verify database connectivity errors return 503 without exposing SQL text."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/db-operational")
    assert response.status_code == 503
    data = response.json()
    assert data["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert data["error"]["message"] == "Database service is unavailable. Check PostgreSQL connectivity and retry."
    assert "secret_table" not in data["error"]["message"]
    assert "SELECT" not in data["error"]["message"]


async def test_raw_database_connection_refusal_returns_sanitized_503() -> None:
    """Verify low-level asyncpg connection refusals become safe 503 responses."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/db-connection-refused")

    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "DATABASE_UNAVAILABLE"
    assert body["message"] == "Database service is unavailable. Check PostgreSQL connectivity and retry."
    assert "private database host details" not in response.text


async def test_unhandled_500_exception_strips_stack_trace() -> None:
    """Verify unhandled 500 exceptions do not leak stack traces or exception types."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/api/v1/test-errors/unhandled-500")
    assert response.status_code == 500
    data = response.json()
    assert data["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert data["error"]["message"] == "An unexpected internal server error occurred."
    assert "RuntimeError" not in str(data)
    assert "traceback" not in str(data)
