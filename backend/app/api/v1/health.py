"""System health-check endpoint (`GET /api/v1/health`)."""

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse

from app.core.database import check_db_connection
from app.core.schemas import HealthResponse

router = APIRouter(tags=["system"])


@router.get(
    "/health",
    response_model=HealthResponse,
    responses={
        200: {"description": "Service is operational and database is connected", "model": HealthResponse},
        503: {"description": "Service is operational but database is disconnected", "model": HealthResponse},
    },
    summary="Liveness check and database connectivity ping",
)
async def health_check() -> HealthResponse | JSONResponse:
    """Verify service health and live PostgreSQL database connectivity."""
    is_connected = await check_db_connection()
    if is_connected:
        return HealthResponse(status="ok", database="connected")

    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"status": "error", "database": "disconnected"},
    )
