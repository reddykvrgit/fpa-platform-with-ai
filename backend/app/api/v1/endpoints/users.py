"""Users endpoint."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from pydantic import BaseModel
from typing import Optional

from app.core.database import get_db
from app.core.security import get_current_user, require_roles, hash_password
from app.models import User, UserRole

router = APIRouter()


class CreateUserRequest(BaseModel):
    email: str
    full_name: str
    role: UserRole
    department_id: Optional[str] = None
    password: Optional[str] = None


@router.get("/")
async def list_users(
    current_user: User = Depends(require_roles("admin", "finance_manager")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User).where(
            User.tenant_id == current_user.tenant_id,
            User.is_active == True,
        )
    )
    users = result.scalars().all()
    return [
        {
            "id": u.id,
            "email": u.email,
            "full_name": u.full_name,
            "role": u.role,
            "department_id": u.department_id,
            "last_login": u.last_login,
        }
        for u in users
    ]


@router.post("/", status_code=201)
async def create_user(
    payload: CreateUserRequest,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    user = User(
        tenant_id=current_user.tenant_id,
        email=payload.email,
        full_name=payload.full_name,
        role=payload.role,
        department_id=payload.department_id,
        hashed_password=hash_password(payload.password) if payload.password else None,
    )
    db.add(user)
    await db.flush()
    return {"id": user.id, "email": user.email, "role": user.role}


@router.delete("/{user_id}")
async def deactivate_user(
    user_id: str,
    current_user: User = Depends(require_roles("admin")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(User).where(User.id == user_id, User.tenant_id == current_user.tenant_id)
    )
    user = result.scalar_one_or_none()
    if not user:
        raise HTTPException(404, "User not found")
    user.is_active = False
    return {"status": "deactivated"}
