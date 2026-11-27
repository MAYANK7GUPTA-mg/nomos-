"""Tests for FastAPI OpenAPI specification, Swagger UI, and route registry."""

import httpx
from httpx import ASGITransport

from app.main import app


async def test_openapi_json_is_accessible() -> None:
    """Verify /openapi.json returns HTTP 200 and valid OpenAPI schema."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert schema["openapi"].startswith("3.")
    assert schema["info"]["title"] == "Cloud Cost Allocation Auditor"
    assert schema["info"]["version"] == "2.0.0"
    assert "/api/v1/health" in schema["paths"]


async def test_swagger_docs_accessible() -> None:
    """Verify /docs Swagger UI endpoint returns HTTP 200."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/docs")
    assert response.status_code == 200
    assert "swagger-ui" in response.text.lower()


async def test_redoc_accessible() -> None:
    """Verify /redoc ReDoc endpoint returns HTTP 200."""
    transport = ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.get("/redoc")
    assert response.status_code == 200
    assert "redoc" in response.text.lower()
