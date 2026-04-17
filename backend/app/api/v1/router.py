"""Main API router aggregating all v1 endpoints."""
from fastapi import APIRouter
from app.api.v1.endpoints import (
    auth,
    users,
    integrations,
    planning,
    dashboards,
    ai_assistant,
    anomalies,
    reports,
)

api_router = APIRouter()

api_router.include_router(auth.router, prefix="/auth", tags=["Authentication"])
api_router.include_router(users.router, prefix="/users", tags=["Users"])
api_router.include_router(integrations.router, prefix="/integrations", tags=["Data Integration"])
api_router.include_router(planning.router, prefix="/planning", tags=["Planning & Budgeting"])
api_router.include_router(dashboards.router, prefix="/dashboards", tags=["Dashboards & Analytics"])
api_router.include_router(ai_assistant.router, prefix="/ai", tags=["Agentic AI"])
api_router.include_router(anomalies.router, prefix="/anomalies", tags=["Anomaly Detection"])
api_router.include_router(reports.router, prefix="/reports", tags=["Reports"])
