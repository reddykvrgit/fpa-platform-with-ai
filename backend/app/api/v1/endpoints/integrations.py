"""Data Integration endpoints - connectors, sync, COA mapping."""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import BaseModel
from datetime import datetime, timezone

from app.core.database import get_db
from app.core.security import get_current_user, require_roles
from app.models import User, Integration, SyncLog, ConnectorType, SyncStatus

router = APIRouter()


class CreateIntegrationRequest(BaseModel):
    connector_type: ConnectorType
    name: str
    entity_id: Optional[str] = None
    config: Optional[dict] = None


class SyncRequest(BaseModel):
    sync_type: str = "incremental"  # full, incremental


@router.get("/")
async def list_integrations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Integration).where(
            Integration.tenant_id == current_user.tenant_id,
            Integration.is_active == True,
        )
    )
    integrations = result.scalars().all()
    return [
        {
            "id": i.id,
            "connector_type": i.connector_type,
            "name": i.name,
            "entity_id": i.entity_id,
            "sync_frequency": i.sync_frequency,
            "last_sync_at": i.last_sync_at,
            "last_sync_status": i.last_sync_status,
            "data_quality_score": i.data_quality_score,
        }
        for i in integrations
    ]


@router.post("/", status_code=201)
async def create_integration(
    payload: CreateIntegrationRequest,
    current_user: User = Depends(require_roles("admin", "fpa_analyst")),
    db: AsyncSession = Depends(get_db),
):
    integration = Integration(
        tenant_id=current_user.tenant_id,
        connector_type=payload.connector_type,
        name=payload.name,
        entity_id=payload.entity_id,
        config=payload.config or {},
    )
    db.add(integration)
    await db.flush()
    return {"id": integration.id, "connector_type": integration.connector_type, "name": integration.name}


@router.post("/{integration_id}/sync")
async def trigger_sync(
    integration_id: str,
    payload: SyncRequest,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(require_roles("admin", "fpa_analyst")),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Integration).where(
            Integration.id == integration_id,
            Integration.tenant_id == current_user.tenant_id,
        )
    )
    integration = result.scalar_one_or_none()
    if not integration:
        raise HTTPException(404, "Integration not found")

    # Create sync log entry
    sync_log = SyncLog(
        integration_id=integration_id,
        tenant_id=current_user.tenant_id,
        status=SyncStatus.PENDING,
        sync_type=payload.sync_type,
        started_at=datetime.now(timezone.utc),
    )
    db.add(sync_log)
    await db.flush()

    # In production: background_tasks.add_task(run_sync_pipeline, integration_id, sync_log.id)

    return {"sync_log_id": sync_log.id, "status": "triggered"}


@router.get("/{integration_id}/sync-logs")
async def get_sync_logs(
    integration_id: str,
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(SyncLog)
        .where(
            SyncLog.integration_id == integration_id,
            SyncLog.tenant_id == current_user.tenant_id,
        )
        .order_by(SyncLog.started_at.desc())
        .limit(limit)
    )
    logs = result.scalars().all()
    return [
        {
            "id": l.id,
            "status": l.status,
            "records_processed": l.records_processed,
            "records_failed": l.records_failed,
            "started_at": l.started_at,
            "completed_at": l.completed_at,
            "sync_type": l.sync_type,
        }
        for l in logs
    ]


@router.get("/quickbooks/auth-url")
async def quickbooks_auth_url(current_user: User = Depends(require_roles("admin"))):
    """Generate QuickBooks OAuth2 authorization URL."""
    from app.core.config import settings
    params = {
        "client_id": settings.QUICKBOOKS_CLIENT_ID,
        "scope": "com.intuit.quickbooks.accounting",
        "redirect_uri": settings.QUICKBOOKS_REDIRECT_URI,
        "response_type": "code",
        "state": current_user.tenant_id,
    }
    import urllib.parse
    auth_url = "https://appcenter.intuit.com/connect/oauth2?" + urllib.parse.urlencode(params)
    return {"auth_url": auth_url}
