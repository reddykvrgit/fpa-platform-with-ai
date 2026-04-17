"""Planning & Budgeting endpoints."""
from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_
from pydantic import BaseModel
from datetime import datetime, timezone

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models import (
    User, PlanVersion, PlanCell, ApprovalRequest,
    PlanVersionType, PlanStatus
)

router = APIRouter()


class CreatePlanVersionRequest(BaseModel):
    name: str
    version_type: PlanVersionType
    fiscal_year: int
    description: Optional[str] = None
    seed_from_version_id: Optional[str] = None
    seed_rule: Optional[str] = "prior_year_actuals"


class UpdateCellRequest(BaseModel):
    account_id: str
    department_id: Optional[str] = None
    entity_id: Optional[str] = None
    fiscal_period: int
    value: float
    comment: Optional[str] = None


class BulkUpdateCellsRequest(BaseModel):
    cells: List[UpdateCellRequest]


class SubmitApprovalRequest(BaseModel):
    department_id: Optional[str] = None
    notes: Optional[str] = None


@router.get("/versions")
async def list_plan_versions(
    fiscal_year: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    query = select(PlanVersion).where(PlanVersion.tenant_id == current_user.tenant_id)
    if fiscal_year:
        query = query.where(PlanVersion.fiscal_year == fiscal_year)
    result = await db.execute(query.order_by(PlanVersion.created_at.desc()))
    versions = result.scalars().all()
    return [
        {
            "id": v.id,
            "name": v.name,
            "version_type": v.version_type,
            "fiscal_year": v.fiscal_year,
            "status": v.status,
            "is_locked": v.is_locked,
            "ai_generated": v.ai_generated,
            "created_at": v.created_at,
        }
        for v in versions
    ]


@router.post("/versions", status_code=201)
async def create_plan_version(
    payload: CreatePlanVersionRequest,
    current_user: User = Depends(require_roles("admin", "fpa_analyst", "finance_manager")),
    db: AsyncSession = Depends(get_db),
):
    version = PlanVersion(
        tenant_id=current_user.tenant_id,
        name=payload.name,
        version_type=payload.version_type,
        fiscal_year=payload.fiscal_year,
        description=payload.description,
        parent_version_id=payload.seed_from_version_id,
    )
    db.add(version)
    await db.flush()

    # In production: kick off seeding background task if seed_from_version_id provided

    return {"id": version.id, "name": version.name, "status": version.status}


@router.get("/versions/{version_id}/cells")
async def get_plan_cells(
    version_id: str,
    department_id: Optional[str] = None,
    entity_id: Optional[str] = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Fetch all cells for a plan version (planning grid data)."""
    # Verify version belongs to tenant
    version_result = await db.execute(
        select(PlanVersion).where(
            PlanVersion.id == version_id,
            PlanVersion.tenant_id == current_user.tenant_id,
        )
    )
    if not version_result.scalar_one_or_none():
        raise HTTPException(404, "Plan version not found")

    query = select(PlanCell).where(PlanCell.plan_version_id == version_id)
    if department_id:
        query = query.where(PlanCell.department_id == department_id)
    if entity_id:
        query = query.where(PlanCell.entity_id == entity_id)

    result = await db.execute(query)
    cells = result.scalars().all()

    return [
        {
            "id": c.id,
            "account_id": c.account_id,
            "department_id": c.department_id,
            "entity_id": c.entity_id,
            "fiscal_period": c.fiscal_period,
            "value": float(c.value),
            "formula": c.formula,
            "comment": c.comment,
            "ai_suggested_value": float(c.ai_suggested_value) if c.ai_suggested_value else None,
            "ai_suggestion_basis": c.ai_suggestion_basis,
        }
        for c in cells
    ]


@router.patch("/versions/{version_id}/cells")
async def update_cells(
    version_id: str,
    payload: BulkUpdateCellsRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Bulk update plan cells (spreadsheet grid saves)."""
    # Verify version and lock status
    version_result = await db.execute(
        select(PlanVersion).where(
            PlanVersion.id == version_id,
            PlanVersion.tenant_id == current_user.tenant_id,
        )
    )
    version = version_result.scalar_one_or_none()
    if not version:
        raise HTTPException(404, "Plan version not found")
    if version.is_locked:
        raise HTTPException(400, "Plan version is locked")

    updated = 0
    for cell_data in payload.cells:
        # Upsert cell
        result = await db.execute(
            select(PlanCell).where(
                and_(
                    PlanCell.plan_version_id == version_id,
                    PlanCell.account_id == cell_data.account_id,
                    PlanCell.department_id == cell_data.department_id,
                    PlanCell.entity_id == cell_data.entity_id,
                    PlanCell.fiscal_period == cell_data.fiscal_period,
                )
            )
        )
        cell = result.scalar_one_or_none()
        if cell:
            cell.value = cell_data.value
            cell.comment = cell_data.comment
            cell.last_modified_by_id = current_user.id
            cell.modified_at = datetime.now(timezone.utc)
        else:
            cell = PlanCell(
                tenant_id=current_user.tenant_id,
                plan_version_id=version_id,
                account_id=cell_data.account_id,
                department_id=cell_data.department_id,
                entity_id=cell_data.entity_id,
                fiscal_period=cell_data.fiscal_period,
                value=cell_data.value,
                comment=cell_data.comment,
                last_modified_by_id=current_user.id,
                modified_at=datetime.now(timezone.utc),
            )
            db.add(cell)
        updated += 1

    return {"updated_cells": updated}


@router.post("/versions/{version_id}/submit")
async def submit_for_approval(
    version_id: str,
    payload: SubmitApprovalRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """Submit a plan version (or department) for approval."""
    version_result = await db.execute(
        select(PlanVersion).where(
            PlanVersion.id == version_id,
            PlanVersion.tenant_id == current_user.tenant_id,
        )
    )
    version = version_result.scalar_one_or_none()
    if not version:
        raise HTTPException(404, "Plan version not found")

    approval = ApprovalRequest(
        tenant_id=current_user.tenant_id,
        plan_version_id=version_id,
        department_id=payload.department_id,
        submitted_by_id=current_user.id,
        status=PlanStatus.SUBMITTED,
        notes=payload.notes,
    )
    db.add(approval)
    version.status = PlanStatus.SUBMITTED
    await db.flush()

    # In production: send email notification to reviewer

    return {"approval_id": approval.id, "status": "submitted"}


@router.post("/versions/{version_id}/approve")
async def approve_version(
    version_id: str,
    current_user: User = Depends(require_roles("admin", "finance_manager")),
    db: AsyncSession = Depends(get_db),
):
    version_result = await db.execute(
        select(PlanVersion).where(
            PlanVersion.id == version_id,
            PlanVersion.tenant_id == current_user.tenant_id,
        )
    )
    version = version_result.scalar_one_or_none()
    if not version:
        raise HTTPException(404, "Plan version not found")

    version.status = PlanStatus.APPROVED
    version.approved_by_id = current_user.id
    version.approved_at = datetime.now(timezone.utc)

    return {"status": "approved"}


@router.post("/versions/{version_id}/lock")
async def lock_version(
    version_id: str,
    current_user: User = Depends(require_roles("admin", "finance_manager")),
    db: AsyncSession = Depends(get_db),
):
    version_result = await db.execute(
        select(PlanVersion).where(
            PlanVersion.id == version_id,
            PlanVersion.tenant_id == current_user.tenant_id,
        )
    )
    version = version_result.scalar_one_or_none()
    if not version:
        raise HTTPException(404, "Plan version not found")

    version.is_locked = True
    version.status = PlanStatus.LOCKED

    return {"status": "locked"}
