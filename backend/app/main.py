"""FastAPI application entry point and dependency wiring."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1 import api_v1_router
from app.core.config import get_settings
from app.core.database import dispose_engine
from app.core.handlers import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import RequestIDMiddleware

logger = logging.getLogger("app.main")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage application startup, logging initialization, and clean pool shutdown."""
    settings = get_settings()
    setup_logging(settings.log_level)
    logger.info("Initializing %s in %s environment", settings.app_name, settings.environment)
    yield
    logger.info("Shutting down %s and releasing database connection pool", settings.app_name)
    await dispose_engine()


def create_app() -> FastAPI:
    """Construct, configure, and assemble the FastAPI application instance."""
    settings = get_settings()
    setup_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version="2.0.0",
        description="Cloud Cost Allocation Auditor API (FastAPI + SQLAlchemy 2.0 Async + PostgreSQL 16)",
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        lifespan=lifespan,
    )

    # 1. Request ID and correlation middleware
    application.add_middleware(RequestIDMiddleware)

    # 2. CORS middleware
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 3. Centralized global exception handlers matching System Design §23.2
    register_exception_handlers(application)

    # 4. API v1 Router Assembly
    application.include_router(api_v1_router, prefix=settings.api_v1_prefix)

    return application


app = create_app()
