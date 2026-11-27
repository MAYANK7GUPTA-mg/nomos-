"""Structured application logging configuration and context management."""

import logging
import sys
from contextvars import ContextVar

# Request ID context variable propagated to all log records
request_id_ctx_var: ContextVar[str | None] = ContextVar("request_id", default=None)


class RequestIDFilter(logging.Filter):
    """Log filter that injects the current request_id from contextvars into log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx_var.get() or "system"
        return True


class StructuredFormatter(logging.Formatter):
    """Standardized log formatter including UTC timestamp, level, request_id, and message."""

    def format(self, record: logging.LogRecord) -> str:
        if not hasattr(record, "request_id"):
            record.request_id = request_id_ctx_var.get() or "system"
        return super().format(record)


def setup_logging(log_level: str = "INFO") -> None:
    """Configure root and application loggers with structured output."""
    level = getattr(logging, log_level.upper(), logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(level)

    # Attach RequestIDFilter to root logger so all handlers (including test caplog) get record.request_id
    id_filter = RequestIDFilter()
    root_logger.addFilter(id_filter)

    # Remove default handlers to prevent duplicate lines
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(level)

    formatter = StructuredFormatter(
        fmt="%(asctime)s [%(levelname)s] [req:%(request_id)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )
    console_handler.setFormatter(formatter)
    console_handler.addFilter(id_filter)

    root_logger.addHandler(console_handler)

    # Set appropriate levels on external loggers
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.error").setLevel(level)
    logging.getLogger("sqlalchemy.engine").setLevel(logging.WARNING)
