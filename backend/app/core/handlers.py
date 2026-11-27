"""Centralized FastAPI exception handlers matching System Design §23.2."""

import logging
import sys
import uuid
from typing import Any

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError, TimeoutError as SQLAlchemyTimeoutError
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.exceptions import AppException
from app.core.schemas import ErrorBody, ErrorDetail, ErrorEnvelope, utc_now_iso

logger = logging.getLogger("app.core.handlers")


def _get_request_id(request: Request) -> str:
    """Extract correlation request ID from request state or generate a fallback."""
    if hasattr(request.state, "request_id") and request.state.request_id:
        return str(request.state.request_id)
    header_id = request.headers.get("x-request-id", "").strip()
    return header_id if header_id else str(uuid.uuid4())


def _build_error_response(
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: list[ErrorDetail] | None = None,
) -> JSONResponse:
    """Construct a standardized ErrorEnvelope JSONResponse."""
    envelope = ErrorEnvelope(
        error=ErrorBody(
            code=code,
            message=message,
            details=details or [],
            request_id=request_id,
            timestamp=utc_now_iso(),
        )
    )
    return JSONResponse(
        status_code=status_code,
        content=envelope.model_dump(),
        headers={"X-Request-ID": request_id},
    )


async def app_exception_handler(request: Request, exc: AppException) -> JSONResponse:
    """Handle custom application exceptions with domain error codes."""
    req_id = _get_request_id(request)
    logger.warning("AppException [%s] (%s): %s", exc.code, req_id, exc.message)
    return _build_error_response(
        status_code=exc.status_code,
        code=exc.code,
        message=exc.message,
        request_id=req_id,
        details=exc.details,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle FastAPI and Pydantic request payload validation errors."""
    req_id = _get_request_id(request)
    details: list[ErrorDetail] = []
    for err in exc.errors():
        loc = err.get("loc", [])
        field_path = ".".join(str(p) for p in loc if p != "body") or "payload"
        issue = err.get("msg", "Invalid value")
        details.append(ErrorDetail(field=field_path, issue=issue))

    logger.info("Validation error (%s): %d issue(s) detected", req_id, len(details))
    return _build_error_response(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        code="VALIDATION_ERROR",
        message="Request payload validation failed.",
        request_id=req_id,
        details=details,
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    """Handle standard HTTP exceptions with structured envelope."""
    req_id = _get_request_id(request)
    code_mapping: dict[int, str] = {
        status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
        status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
        status.HTTP_403_FORBIDDEN: "FORBIDDEN",
        status.HTTP_404_NOT_FOUND: "NOT_FOUND",
        status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
        status.HTTP_409_CONFLICT: "CONFLICT",
        status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMITED",
        status.HTTP_500_INTERNAL_SERVER_ERROR: "INTERNAL_SERVER_ERROR",
        status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
    }
    code = code_mapping.get(exc.status_code, "HTTP_ERROR")
    logger.warning("HTTPException %s [%s] (%s): %s", exc.status_code, code, req_id, exc.detail)

    return _build_error_response(
        status_code=exc.status_code,
        code=code,
        message=str(exc.detail),
        request_id=req_id,
    )


async def sqlalchemy_exception_handler(
    request: Request, exc: SQLAlchemyError
) -> JSONResponse:
    """Handle database errors by stripping sensitive query text and logging full trace to stderr."""
    req_id = _get_request_id(request)
    # Log full error with stack trace strictly to server stderr
    logger.error("Database error occurred (req_id: %s): %s", req_id, str(exc), exc_info=True)

    if isinstance(exc, IntegrityError):
        return _build_error_response(
            status_code=status.HTTP_409_CONFLICT,
            code="INTEGRITY_VIOLATION",
            message="Database constraint violation occurred.",
            request_id=req_id,
        )

    if isinstance(exc, (OperationalError, SQLAlchemyTimeoutError)):
        return _build_error_response(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            code="DATABASE_UNAVAILABLE",
            message="Database service is unavailable. Check PostgreSQL connectivity and retry.",
            request_id=req_id,
        )

    return _build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="DATABASE_ERROR",
        message="An internal database error occurred. Details have been logged securely.",
        request_id=req_id,
    )


async def generic_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all handler for unhandled exceptions to prevent stack trace leakage."""
    req_id = _get_request_id(request)
    # Print traceback to stderr strictly for server diagnostics
    logger.critical("Unhandled exception (req_id: %s): %s", req_id, str(exc), exc_info=True)

    return _build_error_response(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        code="INTERNAL_SERVER_ERROR",
        message="An unexpected internal server error occurred.",
        request_id=req_id,
    )


def register_exception_handlers(app: FastAPI) -> None:
    """Register all centralized exception handlers with the FastAPI application."""
    app.add_exception_handler(AppException, app_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(RequestValidationError, validation_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(SQLAlchemyError, sqlalchemy_exception_handler)  # type: ignore[arg-type]
    app.add_exception_handler(Exception, generic_exception_handler)
