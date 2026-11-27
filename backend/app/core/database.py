"""Async SQLAlchemy 2.x engine, session management, and DB connectivity checks."""

import logging
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

logger = logging.getLogger("app.core.database")


class Base(DeclarativeBase):
    """Base class for all SQLAlchemy ORM models."""

    pass


def _build_engine() -> AsyncEngine | None:
    """Create the async SQLAlchemy engine when database configuration is present."""
    settings = get_settings()
    if not settings.effective_database_url:
        logger.warning("No effective database URL configured. Database engine disabled.")
        return None

    return create_async_engine(
        settings.effective_database_url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        echo=settings.db_echo,
    )


engine: AsyncEngine | None = _build_engine()

async_session_factory: async_sessionmaker[AsyncSession] | None = (
    async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    if engine is not None
    else None
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield an async SQLAlchemy session with strict transaction boundary management."""
    if async_session_factory is None:
        raise RuntimeError("Database connection is not configured.")

    async with async_session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def check_db_connection() -> bool:
    """Execute a lightweight SELECT 1 query to verify live PostgreSQL connectivity."""
    if engine is None:
        return False
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return True
    except Exception as exc:
        logger.warning("Database connectivity check failed: %s", exc)
        return False


async def dispose_engine() -> None:
    """Cleanly close database connection pool on application shutdown."""
    global engine
    if engine is not None:
        await engine.dispose()
        logger.info("Database engine disposed cleanly.")
