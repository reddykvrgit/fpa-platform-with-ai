"""Reporting endpoints (Reports module)."""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import ChartOfAccount, SilverGLEntry, User

router = APIRouter()


@router.get("/pl")
async def pl_report(
    fiscal_year: int = Query(..., ge=1900, le=2100),
    start_period: int = Query(1, ge=1, le=12),
    end_period: int = Query(12, ge=1, le=12),
    entity_id: Optional[str] = None,
    department_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """P&L report aggregated by fiscal period (monthly)."""
    if end_period < start_period:
        raise HTTPException(status_code=400, detail="end_period must be >= start_period")

    stmt = (
        select(
            SilverGLEntry.fiscal_period.label("period"),
            ChartOfAccount.account_type.label("account_type"),
            func.coalesce(func.sum(SilverGLEntry.amount_functional), 0).label("amount"),
        )
        .select_from(SilverGLEntry)
        .join(ChartOfAccount, ChartOfAccount.id == SilverGLEntry.account_id)
        .where(
            SilverGLEntry.tenant_id == current_user.tenant_id,
            SilverGLEntry.fiscal_year == fiscal_year,
            SilverGLEntry.fiscal_period >= start_period,
            SilverGLEntry.fiscal_period <= end_period,
        )
    )
    if entity_id:
        stmt = stmt.where(SilverGLEntry.entity_id == entity_id)
    if department_id:
        stmt = stmt.where(SilverGLEntry.department_id == department_id)

    stmt = stmt.group_by(SilverGLEntry.fiscal_period, ChartOfAccount.account_type).order_by(
        SilverGLEntry.fiscal_period
    )

    rows = (await db.execute(stmt)).all()

    # If no GL data yet, return deterministic mock monthly P&L so the UI has something meaningful.
    if not rows:
        mock_periods = []
        totals = {"revenue": 0.0, "cogs": 0.0, "opex": 0.0, "gross_profit": 0.0, "ebitda": 0.0}
        base_revenue = 380_000.0
        for idx, p in enumerate(range(start_period, end_period + 1)):
            # Simple upward trend with some variation
            revenue = base_revenue + idx * 18_000.0
            cogs = revenue * 0.5
            opex = 150_000.0 + idx * 5_000.0
            gross_profit = revenue - cogs
            ebitda = gross_profit - opex

            totals["revenue"] += revenue
            totals["cogs"] += cogs
            totals["opex"] += opex
            totals["gross_profit"] += gross_profit
            totals["ebitda"] += ebitda

            mock_periods.append(
                {
                    "period": p,
                    "revenue": revenue,
                    "cogs": cogs,
                    "gross_profit": gross_profit,
                    "opex": opex,
                    "ebitda": ebitda,
                }
            )

        return {
            "report": "pl",
            "grain": "monthly",
            "fiscal_year": fiscal_year,
            "start_period": start_period,
            "end_period": end_period,
            "filters": {"entity_id": entity_id, "department_id": department_id},
            "periods": mock_periods,
            "totals": totals,
            "data_note": "Mock P&L data (no GL entries found yet).",
        }

    by_period: dict[int, dict[str, float]] = {
        p: {"revenue": 0.0, "cogs": 0.0, "opex": 0.0} for p in range(start_period, end_period + 1)
    }
    for period, account_type, amount in rows:
        if account_type in ("revenue", "cogs", "opex"):
            by_period[int(period)][str(account_type)] += float(amount)

    periods = []
    totals = {"revenue": 0.0, "cogs": 0.0, "opex": 0.0, "gross_profit": 0.0, "ebitda": 0.0}
    for p in range(start_period, end_period + 1):
        revenue = by_period[p]["revenue"]
        cogs = by_period[p]["cogs"]
        opex = by_period[p]["opex"]
        gross_profit = revenue - cogs
        ebitda = gross_profit - opex

        totals["revenue"] += revenue
        totals["cogs"] += cogs
        totals["opex"] += opex
        totals["gross_profit"] += gross_profit
        totals["ebitda"] += ebitda

        periods.append(
            {
                "period": p,
                "revenue": revenue,
                "cogs": cogs,
                "gross_profit": gross_profit,
                "opex": opex,
                "ebitda": ebitda,
            }
        )

    return {
        "report": "pl",
        "grain": "monthly",
        "fiscal_year": fiscal_year,
        "start_period": start_period,
        "end_period": end_period,
        "filters": {"entity_id": entity_id, "department_id": department_id},
        "periods": periods,
        "totals": totals,
        "data_note": None,
    }

