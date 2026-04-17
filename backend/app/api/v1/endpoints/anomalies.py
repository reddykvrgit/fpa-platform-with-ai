"""Anomaly detection endpoints."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from datetime import datetime, timezone

from app.core.database import get_db
from app.core.security import get_current_user
from app.models import User, Anomaly, AnomalyStatus

router = APIRouter()


class ReviewAnomalyRequest(BaseModel):
    status: AnomalyStatus
    review_note: Optional[str] = None


@router.get("/")
async def list_anomalies(
    fiscal_year: Optional[int] = None,
    fiscal_period: Optional[int] = None,
    severity: Optional[str] = None,
    status: Optional[AnomalyStatus] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(Anomaly).where(Anomaly.tenant_id == current_user.tenant_id)
    if fiscal_year:
        query = query.where(Anomaly.fiscal_year == fiscal_year)
    if fiscal_period:
        query = query.where(Anomaly.fiscal_period == fiscal_period)
    if severity:
        query = query.where(Anomaly.severity == severity)
    if status:
        query = query.where(Anomaly.status == status)

    result = await db.execute(query.order_by(Anomaly.created_at.desc()))
    anomalies = result.scalars().all()

    return [
        {
            "id": a.id,
            "account_id": a.account_id,
            "department_id": a.department_id,
            "fiscal_year": a.fiscal_year,
            "fiscal_period": a.fiscal_period,
            "anomaly_type": a.anomaly_type,
            "severity": a.severity,
            "description": a.description,
            "actual_value": float(a.actual_value) if a.actual_value else None,
            "expected_value": float(a.expected_value) if a.expected_value else None,
            "z_score": a.z_score,
            "status": a.status,
            "created_at": a.created_at,
        }
        for a in anomalies
    ]


@router.post("/{anomaly_id}/review")
async def review_anomaly(
    anomaly_id: str,
    payload: ReviewAnomalyRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Anomaly).where(
            Anomaly.id == anomaly_id,
            Anomaly.tenant_id == current_user.tenant_id,
        )
    )
    anomaly = result.scalar_one_or_none()
    if not anomaly:
        raise HTTPException(404, "Anomaly not found")

    anomaly.status = payload.status
    anomaly.reviewed_by_id = current_user.id
    anomaly.reviewed_at = datetime.now(timezone.utc)
    anomaly.review_note = payload.review_note

    return {"status": payload.status, "reviewed_at": anomaly.reviewed_at}
