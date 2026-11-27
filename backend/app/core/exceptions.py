"""Centralized application exception hierarchy for structured error handling."""

from typing import Any

from app.core.schemas import ErrorDetail


class AppException(Exception):
    """Base application exception with standardized code and status attributes."""

    def __init__(
        self,
        message: str,
        code: str = "INTERNAL_ERROR",
        status_code: int = 500,
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details: list[ErrorDetail] = []
        if details:
            for item in details:
                if isinstance(item, ErrorDetail):
                    self.details.append(item)
                elif isinstance(item, dict):
                    self.details.append(
                        ErrorDetail(field=item.get("field"), issue=item.get("issue", ""))
                    )


class NotFoundError(AppException):
    """Raised when a requested resource is not found."""

    def __init__(
        self,
        message: str = "Requested resource not found.",
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="NOT_FOUND",
            status_code=404,
            details=details,
        )


class ValidationError(AppException):
    """Raised when request payload or business rule validation fails."""

    def __init__(
        self,
        message: str = "Validation failed.",
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="VALIDATION_ERROR",
            status_code=422,
            details=details,
        )


class ConflictError(AppException):
    """Raised when an operation conflicts with existing entity state (e.g. duplicate keys)."""

    def __init__(
        self,
        message: str = "Resource state conflict.",
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="CONFLICT",
            status_code=409,
            details=details,
        )


class UnauthorizedError(AppException):
    """Raised when authentication credentials are missing or invalid."""

    def __init__(
        self,
        message: str = "Authentication required.",
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="UNAUTHORIZED",
            status_code=401,
            details=details,
        )


class ForbiddenError(AppException):
    """Raised when authenticated user lacks required privileges."""

    def __init__(
        self,
        message: str = "Operation forbidden by access control policy.",
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="FORBIDDEN",
            status_code=403,
            details=details,
        )


class DatabaseError(AppException):
    """Raised when an unrecoverable database or persistence failure occurs."""

    def __init__(
        self,
        message: str = "A database error occurred.",
        details: list[ErrorDetail] | list[dict[str, Any]] | None = None,
    ) -> None:
        super().__init__(
            message=message,
            code="DATABASE_ERROR",
            status_code=500,
            details=details,
        )
