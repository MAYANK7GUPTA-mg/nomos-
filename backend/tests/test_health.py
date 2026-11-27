"""Health-check endpoint tests for M-01 scaffolding."""

from unittest.mock import AsyncMock, patch

import httpx
from httpx import ASGITransport

from app.main import app


async def test_health_check_returns_200_when_db_connected() -> None:
    """Verify GET /api/v1/health returns HTTP 200 when database ping succeeds."""
    with patch("app.api.v1.health.check_db_connection", new=AsyncMock(return_value=True)):
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


async def test_health_check_returns_503_when_db_disconnected() -> None:
    """Verify GET /api/v1/health returns HTTP 503 when database ping fails."""
    with patch("app.api.v1.health.check_db_connection", new=AsyncMock(return_value=False)):
        transport = ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.get("/api/v1/health")
    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "disconnected"}
