"""API v1 router assembly for Cloud Cost Allocation Auditor."""

from fastapi import APIRouter

from app.api.v1.health import router as health_router
from app.api.v1.organization import router as org_router
from app.modules.allocations.router import router as allocations_router
from app.modules.auth.router import router as auth_router
from app.modules.auth.oauth import router as oauth_router
from app.modules.auth.workspaces import router as workspaces_router
from app.modules.budgets.router import alerts_router, budgets_router
from app.modules.costs.router import router as cost_router
from app.modules.intelligence.router import analytics_router, intelligence_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_v1_router.include_router(oauth_router, prefix="/auth", tags=["auth-oauth"])
api_v1_router.include_router(workspaces_router)
api_v1_router.include_router(org_router)
api_v1_router.include_router(cost_router, prefix="/costs")
api_v1_router.include_router(allocations_router, prefix="/allocations")
api_v1_router.include_router(budgets_router, prefix="/budgets")
api_v1_router.include_router(alerts_router, prefix="/alerts")
api_v1_router.include_router(intelligence_router, prefix="/intelligence")
api_v1_router.include_router(analytics_router, prefix="/analytics")
