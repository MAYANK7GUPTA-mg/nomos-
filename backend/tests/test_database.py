"""Unit tests for async database session lifecycle and connectivity ping."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import check_db_connection, get_db


async def test_get_db_commits_on_success() -> None:
    """Verify get_db commits transaction on normal completion."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_factory = MagicMock()
    mock_factory.return_value.__aenter__.return_value = mock_session

    with patch("app.core.database.async_session_factory", mock_factory):
        generator = get_db()
        session = await anext(generator)
        assert session is mock_session

        # Finish iteration
        with pytest.raises(StopAsyncIteration):
            await anext(generator)

    mock_session.commit.assert_awaited_once()
    mock_session.rollback.assert_not_awaited()
    mock_session.close.assert_awaited_once()


async def test_get_db_rolls_back_on_exception() -> None:
    """Verify get_db rolls back transaction when an exception is raised."""
    mock_session = AsyncMock(spec=AsyncSession)
    mock_factory = MagicMock()
    mock_factory.return_value.__aenter__.return_value = mock_session

    with patch("app.core.database.async_session_factory", mock_factory):
        generator = get_db()
        session = await anext(generator)
        assert session is mock_session

        # Throw exception into generator
        with pytest.raises(ValueError, match="Database operational failure"):
            await generator.athrow(ValueError("Database operational failure"))

    mock_session.commit.assert_not_awaited()
    mock_session.rollback.assert_awaited_once()
    mock_session.close.assert_awaited_once()


async def test_get_db_raises_when_no_factory() -> None:
    """Verify get_db raises RuntimeError when async_session_factory is None."""
    with patch("app.core.database.async_session_factory", None):
        with pytest.raises(RuntimeError, match="Database connection is not configured"):
            await anext(get_db())


async def test_check_db_connection_success() -> None:
    """Verify check_db_connection returns True when SELECT 1 executes cleanly."""
    mock_conn = AsyncMock()
    mock_conn.execute.return_value = None
    mock_engine = MagicMock()
    mock_engine.connect.return_value.__aenter__.return_value = mock_conn

    with patch("app.core.database.engine", mock_engine):
        result = await check_db_connection()
        assert result is True


async def test_check_db_connection_handles_failure() -> None:
    """Verify check_db_connection returns False when engine connection fails."""
    mock_engine = MagicMock()
    mock_engine.connect.side_effect = SQLAlchemyError("Connection refused")

    with patch("app.core.database.engine", mock_engine):
        result = await check_db_connection()
        assert result is False


async def test_check_db_connection_when_engine_none() -> None:
    """Verify check_db_connection returns False when engine is None."""
    with patch("app.core.database.engine", None):
        result = await check_db_connection()
        assert result is False
