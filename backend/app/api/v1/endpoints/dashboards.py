"""Dashboards & Analytics endpoints."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import User, GoldMetric, Anomaly, AnomalyStatus

router = APIRouter()


@router.get("/cfo-summary")
async def cfo_dashboard(
    fiscal_year: int = Query(...),
    fiscal_period: int = Query(...),
    plan_version_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """CFO Executive Dashboard data."""
    # In production: query gold_metrics with pre-aggregated KPIs
    # Mock response for illustration
    return {
        "fiscal_year": fiscal_year,
        "fiscal_period": fiscal_period,
        "kpis": {
            "revenue": {"actuals": 0, "budget": 0, "variance": 0, "variance_pct": 0},
            "gross_profit": {"actuals": 0, "budget": 0, "variance": 0, "variance_pct": 0},
            "ebitda": {"actuals": 0, "budget": 0, "variance": 0, "variance_pct": 0},
            "cash": {"balance": 0, "runway_months": 0},
            "headcount": {"actuals": 0, "budget": 0},
        },
        "pl_summary": [],
        "top_variances": [],
        "department_spend_heatmap": [],
        "revenue_trend": [],
        "open_anomalies": 0,
        "sync_status": {"last_sync": None, "status": "unknown"},
        "data_note": "Connect an ERP integration to populate live data",
    }


@router.get("/pl")
async def pl_dashboard(
    fiscal_year: int = Query(...),
    fiscal_period: int = Query(...),
    plan_version_id: Optional[str] = None,
    compare_version_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """P&L Dashboard - full income statement with variance."""
    return {
        "fiscal_year": fiscal_year,
        "fiscal_period": fiscal_period,
        "income_statement": [],
        "waterfall_data": [],
        "scenario_toggle": {
            "available_versions": [],
            "active_version_id": plan_version_id,
        },
    }


@router.get("/department/{department_id}")
async def department_dashboard(
    department_id: str,
    fiscal_year: int = Query(...),
    plan_version_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Department cost center dashboard."""
    return {
        "department_id": department_id,
        "fiscal_year": fiscal_year,
        "spend_vs_budget": [],
        "headcount": {"actual": 0, "budget": 0, "open_reqs": 0},
        "top_vendors": [],
        "budget_consumption_rate": 0,
        "projected_year_end": 0,
    }


@router.get("/revenue")
async def revenue_dashboard(
    fiscal_year: int = Query(...),
    plan_version_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Revenue analytics dashboard."""
    return {
        "fiscal_year": fiscal_year,
        "revenue_by_segment": [],
        "mrr_waterfall": [],
        "revenue_vs_target": [],
        "saas_metrics": {
            "mrr": 0, "arr": 0, "churn_rate": 0, "net_revenue_retention": 0
        },
    }


@router.get("/metrics/trend")
async def metric_trend(
    metric_name: str = Query(...),
    fiscal_year: int = Query(...),
    entity_id: Optional[str] = None,
    department_id: Optional[str] = None,
    plan_version_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Get a single metric trend over 12 months."""
    query = select(GoldMetric).where(
        GoldMetric.tenant_id == current_user.tenant_id,
        GoldMetric.metric_name == metric_name,
        GoldMetric.fiscal_year == fiscal_year,
    )
    if entity_id:
        query = query.where(GoldMetric.entity_id == entity_id)
    if department_id:
        query = query.where(GoldMetric.department_id == department_id)

    result = await db.execute(query.order_by(GoldMetric.fiscal_period))
    metrics = result.scalars().all()

    return {
        "metric_name": metric_name,
        "fiscal_year": fiscal_year,
        "data": [{"period": m.fiscal_period, "value": float(m.value)} for m in metrics],
    }
