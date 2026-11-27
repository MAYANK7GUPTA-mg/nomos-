"""HTTP middleware for request correlation, timing, and security headers."""

import logging
import re
import time
import uuid
from collections.abc import Awaitable, Callable

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from app.core.logging import request_id_ctx_var
from app.core.schemas import ErrorBody, ErrorEnvelope, utc_now_iso

logger = logging.getLogger("app.middleware.request_id")

# Safe request ID character set: alphanumeric, hyphens, underscores, dots; max 128 chars.
# Rejects control characters, newlines, spaces, and excessive lengths to prevent log injection.
SAFE_REQUEST_ID_REGEX = re.compile(r"^[a-zA-Z0-9_\-\.]{1,128}$")


def sanitize_or_generate_request_id(raw_id: str | None) -> str:
    """Validate incoming request ID format; return it if safe or generate a fresh UUID4."""
    if not raw_id:
        return str(uuid.uuid4())
    cleaned = raw_id.strip()
    if not cleaned or not SAFE_REQUEST_ID_REGEX.match(cleaned):
        return str(uuid.uuid4())
    return cleaned


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Validate, sanitize, or assign a unique correlation X-Request-ID for every incoming request."""

    async def dispatch(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Validate incoming X-Request-ID or generate a clean UUID4
        incoming_id = request.headers.get("x-request-id")
        request_id = sanitize_or_generate_request_id(incoming_id)

        # Bind validated request ID to request state and logging context
        request.state.request_id = request_id
        token = request_id_ctx_var.set(request_id)

        start_time = time.perf_counter()
        logger.debug("Request started: %s %s", request.method, request.url.path)

        try:
            try:
                response = await call_next(request)
            except (ConnectionRefusedError, TimeoutError):
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.error(
                    "Database connection unavailable for request %s %s (%.2fms)",
                    request.method,
                    request.url.path,
                    duration_ms,
                    exc_info=True,
                )
                envelope = ErrorEnvelope(
                    error=ErrorBody(
                        code="DATABASE_UNAVAILABLE",
                        message="Database service is unavailable. Check PostgreSQL connectivity and retry.",
                        details=[],
                        request_id=request_id,
                        timestamp=utc_now_iso(),
                    )
                )
                response = JSONResponse(
                    status_code=503,
                    content=envelope.model_dump(),
                    headers={"X-Request-ID": request_id},
                )
            except Exception as exc:
                duration_ms = (time.perf_counter() - start_time) * 1000.0
                logger.critical(
                    "Unhandled exception in request %s %s (%.2fms): %s",
                    request.method,
                    request.url.path,
                    duration_ms,
                    str(exc),
                    exc_info=True,
                )
                # Guarantee that unhandled exceptions never leak stack traces (§23.2)
                envelope = ErrorEnvelope(
                    error=ErrorBody(
                        code="INTERNAL_SERVER_ERROR",
                        message="An unexpected internal server error occurred.",
                        details=[],
                        request_id=request_id,
                        timestamp=utc_now_iso(),
                    )
                )
                response = JSONResponse(
                    status_code=500,
                    content=envelope.model_dump(),
                    headers={"X-Request-ID": request_id},
                )

            duration_ms = (time.perf_counter() - start_time) * 1000.0
            response.headers["X-Request-ID"] = request_id
            # Completion logging executes while request_id_ctx_var is actively set
            logger.debug(
                "Request finished: %s %s -> %s (%.2fms)",
                request.method,
                request.url.path,
                response.status_code,
                duration_ms,
            )
            return response
        finally:
            # ContextVar is cleanly reset strictly after completion logging finishes
            request_id_ctx_var.reset(token)
