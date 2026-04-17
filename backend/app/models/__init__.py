"""
FP&A Platform - All SQLAlchemy ORM Models
Covers: Multi-tenancy, Users, Integrations, Financial Data, Planning, AI
"""
import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import (
    String, Text, Boolean, Float, Integer, DateTime, ForeignKey,
    JSON, Enum as SAEnum, UniqueConstraint, Index, Numeric, func
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from pgvector.sqlalchemy import Vector

from app.core.database import Base

# ─────────────────────────────────────────────
# ENUMERATIONS
# ─────────────────────────────────────────────
import enum

class UserRole(str, enum.Enum):
    ADMIN = "admin"
    FPA_ANALYST = "fpa_analyst"
    FINANCE_MANAGER = "finance_manager"
    BUDGET_OWNER = "budget_owner"
    EXECUTIVE_VIEWER = "executive_viewer"

class ConnectorType(str, enum.Enum):
    QUICKBOOKS = "quickbooks"
    XERO = "xero"
    NETSUITE = "netsuite"
    SAGE_INTACCT = "sage_intacct"
    CSV_IMPORT = "csv_import"
    GOOGLE_SHEETS = "google_sheets"
    BAMBOOHR = "bamboohr"
    STRIPE = "stripe"

class SyncStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"

class PlanVersionType(str, enum.Enum):
    BUDGET = "budget"
    FORECAST = "forecast"
    ACTUALS = "actuals"
    AI_BASE = "ai_base"
    AI_UPSIDE = "ai_upside"
    AI_DOWNSIDE = "ai_downside"
    MANUAL_SCENARIO = "manual_scenario"

class PlanStatus(str, enum.Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    UNDER_REVIEW = "under_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    LOCKED = "locked"

class AnomalyStatus(str, enum.Enum):
    OPEN = "open"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"

class AIActionStatus(str, enum.Enum):
    PROPOSED = "proposed"
    CONFIRMED = "confirmed"
    EXECUTED = "executed"
    UNDONE = "undone"
    REJECTED = "rejected"


# ─────────────────────────────────────────────
# BASE MIXIN
# ─────────────────────────────────────────────
class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )


# ─────────────────────────────────────────────
# TENANT (Multi-tenancy root)
# ─────────────────────────────────────────────
class Tenant(TimestampMixin, Base):
    __tablename__ = "tenants"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    plan_tier: Mapped[str] = mapped_column(String(50), default="starter")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    settings: Mapped[Optional[dict]] = mapped_column(JSONB, default=dict)
    fiscal_year_start_month: Mapped[int] = mapped_column(Integer, default=1)  # 1=Jan
    reporting_currency: Mapped[str] = mapped_column(String(3), default="USD")

    # Relationships
    users: Mapped[list["User"]] = relationship("User", back_populates="tenant")
    integrations: Mapped[list["Integration"]] = relationship("Integration", back_populates="tenant")
    plan_versions: Mapped[list["PlanVersion"]] = relationship("PlanVersion", back_populates="tenant")
    accounts: Mapped[list["ChartOfAccount"]] = relationship("ChartOfAccount", back_populates="tenant")
    departments: Mapped[list["Department"]] = relationship("Department", back_populates="tenant")
    entities: Mapped[list["Entity"]] = relationship("Entity", back_populates="tenant")


# ─────────────────────────────────────────────
# USER
# ─────────────────────────────────────────────
class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    hashed_password: Mapped[Optional[str]] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(SAEnum(UserRole), default=UserRole.FPA_ANALYST)
    department_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    mfa_secret: Mapped[Optional[str]] = mapped_column(String(64))
    last_login: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    oauth_provider: Mapped[Optional[str]] = mapped_column(String(50))
    oauth_subject: Mapped[Optional[str]] = mapped_column(String(255))
    preferences: Mapped[Optional[dict]] = mapped_column(JSONB, default=dict)

    __table_args__ = (UniqueConstraint("tenant_id", "email"),)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="users")
    department: Mapped[Optional["Department"]] = relationship("Department", foreign_keys=[department_id])
    ai_conversations: Mapped[list["AIConversation"]] = relationship("AIConversation", back_populates="user")


# ─────────────────────────────────────────────
# ORGANIZATIONAL STRUCTURE
# ─────────────────────────────────────────────
class Entity(TimestampMixin, Base):
    """Legal entity / subsidiary."""
    __tablename__ = "entities"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    parent_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("entities.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="entities")


class Department(TimestampMixin, Base):
    __tablename__ = "departments"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    parent_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    cost_center: Mapped[Optional[str]] = mapped_column(String(100))
    entity_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("entities.id"))
    budget_owner_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="departments")


# ─────────────────────────────────────────────
# CHART OF ACCOUNTS
# ─────────────────────────────────────────────
class ChartOfAccount(TimestampMixin, Base):
    __tablename__ = "chart_of_accounts"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    code: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    account_type: Mapped[str] = mapped_column(String(50), nullable=False)  # revenue, cogs, opex, asset, liability, equity
    parent_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("chart_of_accounts.id"))
    is_plannable: Mapped[bool] = mapped_column(Boolean, default=True)
    is_calculated: Mapped[bool] = mapped_column(Boolean, default=False)
    calculation_formula: Mapped[Optional[str]] = mapped_column(Text)
    source_account_code: Mapped[Optional[str]] = mapped_column(String(100))  # original ERP code
    integration_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("integrations.id"))
    is_mapped: Mapped[bool] = mapped_column(Boolean, default=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, default=dict)
    # PgVector embedding for AI-assisted COA mapping
    name_embedding: Mapped[Optional[list]] = mapped_column(Vector(1536))

    __table_args__ = (
        UniqueConstraint("tenant_id", "code"),
        Index("ix_coa_embedding", "name_embedding", postgresql_using="ivfflat"),
    )

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="accounts")


# ─────────────────────────────────────────────
# INTEGRATIONS & DATA PIPELINE
# ─────────────────────────────────────────────
class Integration(TimestampMixin, Base):
    __tablename__ = "integrations"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    connector_type: Mapped[ConnectorType] = mapped_column(SAEnum(ConnectorType), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("entities.id"))
    credentials: Mapped[Optional[dict]] = mapped_column(JSONB, default=dict)  # encrypted in prod
    config: Mapped[Optional[dict]] = mapped_column(JSONB, default=dict)
    sync_frequency: Mapped[str] = mapped_column(String(50), default="daily")  # hourly, daily, manual
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_sync_status: Mapped[Optional[SyncStatus]] = mapped_column(SAEnum(SyncStatus))
    data_quality_score: Mapped[Optional[float]] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="integrations")
    sync_logs: Mapped[list["SyncLog"]] = relationship("SyncLog", back_populates="integration")


class SyncLog(TimestampMixin, Base):
    __tablename__ = "sync_logs"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    integration_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("integrations.id"), nullable=False)
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    status: Mapped[SyncStatus] = mapped_column(SAEnum(SyncStatus), nullable=False)
    records_processed: Mapped[int] = mapped_column(Integer, default=0)
    records_failed: Mapped[int] = mapped_column(Integer, default=0)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    error_details: Mapped[Optional[dict]] = mapped_column(JSONB)
    sync_type: Mapped[str] = mapped_column(String(50), default="incremental")  # full, incremental

    integration: Mapped["Integration"] = relationship("Integration", back_populates="sync_logs")


# ─────────────────────────────────────────────
# FINANCIAL DATA (Bronze → Silver → Gold / Medallion)
# ─────────────────────────────────────────────
class BronzeTransaction(TimestampMixin, Base):
    """Raw transactions from source systems."""
    __tablename__ = "bronze_transactions"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    integration_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("integrations.id"), nullable=False)
    source_id: Mapped[str] = mapped_column(String(255), nullable=False)  # ID in source system
    source_type: Mapped[str] = mapped_column(String(100))  # journal_entry, invoice, bill, etc.
    transaction_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    amount: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    description: Mapped[Optional[str]] = mapped_column(Text)
    raw_data: Mapped[dict] = mapped_column(JSONB, nullable=False)
    is_processed: Mapped[bool] = mapped_column(Boolean, default=False)
    dedup_hash: Mapped[str] = mapped_column(String(64), nullable=False)

    __table_args__ = (
        UniqueConstraint("tenant_id", "integration_id", "dedup_hash"),
        Index("ix_bronze_tenant_date", "tenant_id", "transaction_date"),
    )


class SilverGLEntry(TimestampMixin, Base):
    """Validated and normalized GL entries."""
    __tablename__ = "silver_gl_entries"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    bronze_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("bronze_transactions.id"), nullable=False)
    account_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("chart_of_accounts.id"), nullable=False)
    entity_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("entities.id"))
    department_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    transaction_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_period: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-12
    amount_local: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    currency_local: Mapped[str] = mapped_column(String(3), nullable=False)
    amount_functional: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)  # converted to reporting currency
    fx_rate: Mapped[float] = mapped_column(Numeric(12, 6), default=1.0)
    description: Mapped[Optional[str]] = mapped_column(Text)
    vendor_name: Mapped[Optional[str]] = mapped_column(String(255))
    dimensions: Mapped[Optional[dict]] = mapped_column(JSONB, default=dict)  # project, product, geo, custom

    __table_args__ = (
        Index("ix_silver_tenant_period", "tenant_id", "fiscal_year", "fiscal_period"),
        Index("ix_silver_account_period", "account_id", "fiscal_year", "fiscal_period"),
    )


class GoldMetric(TimestampMixin, Base):
    """Pre-aggregated metrics for fast dashboard rendering."""
    __tablename__ = "gold_metrics"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    metric_name: Mapped[str] = mapped_column(String(255), nullable=False)
    account_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("chart_of_accounts.id"))
    entity_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("entities.id"))
    department_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_period: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_version_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("plan_versions.id"))
    value: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False)
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_gold_tenant_metric_period", "tenant_id", "metric_name", "fiscal_year", "fiscal_period"),
    )


# ─────────────────────────────────────────────
# FINANCIAL PLANNING
# ─────────────────────────────────────────────
class PlanVersion(TimestampMixin, Base):
    __tablename__ = "plan_versions"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    version_type: Mapped[PlanVersionType] = mapped_column(SAEnum(PlanVersionType), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[PlanStatus] = mapped_column(SAEnum(PlanStatus), default=PlanStatus.DRAFT)
    description: Mapped[Optional[str]] = mapped_column(Text)
    is_locked: Mapped[bool] = mapped_column(Boolean, default=False)
    approved_by_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    parent_version_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("plan_versions.id"))
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_parameters: Mapped[Optional[dict]] = mapped_column(JSONB)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, default=dict)

    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="plan_versions")
    cells: Mapped[list["PlanCell"]] = relationship("PlanCell", back_populates="version")
    approval_requests: Mapped[list["ApprovalRequest"]] = relationship("ApprovalRequest", back_populates="plan_version")


class PlanCell(Base):
    """Individual cells in the planning grid: Account × Dept × Entity × Period × Version."""
    __tablename__ = "plan_cells"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    plan_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("plan_versions.id"), nullable=False)
    account_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("chart_of_accounts.id"), nullable=False)
    department_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    entity_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("entities.id"))
    fiscal_period: Mapped[int] = mapped_column(Integer, nullable=False)  # 1-12
    value: Mapped[float] = mapped_column(Numeric(18, 4), nullable=False, default=0)
    formula: Mapped[Optional[str]] = mapped_column(Text)
    comment: Mapped[Optional[str]] = mapped_column(Text)
    ai_suggested_value: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    ai_suggestion_basis: Mapped[Optional[str]] = mapped_column(Text)
    last_modified_by_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"))
    modified_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("plan_version_id", "account_id", "department_id", "entity_id", "fiscal_period"),
        Index("ix_plan_cells_version_account", "plan_version_id", "account_id"),
    )

    version: Mapped["PlanVersion"] = relationship("PlanVersion", back_populates="cells")


class ApprovalRequest(TimestampMixin, Base):
    __tablename__ = "approval_requests"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    plan_version_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("plan_versions.id"), nullable=False)
    department_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    submitted_by_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    reviewer_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"))
    status: Mapped[PlanStatus] = mapped_column(SAEnum(PlanStatus), default=PlanStatus.SUBMITTED)
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    notes: Mapped[Optional[str]] = mapped_column(Text)

    plan_version: Mapped["PlanVersion"] = relationship("PlanVersion", back_populates="approval_requests")


# ─────────────────────────────────────────────
# ANOMALY DETECTION
# ─────────────────────────────────────────────
class Anomaly(TimestampMixin, Base):
    __tablename__ = "anomalies"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    account_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("chart_of_accounts.id"))
    department_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("departments.id"))
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_period: Mapped[int] = mapped_column(Integer, nullable=False)
    anomaly_type: Mapped[str] = mapped_column(String(100), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), default="warning")  # critical, warning, info
    description: Mapped[str] = mapped_column(Text, nullable=False)
    actual_value: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    expected_value: Mapped[Optional[float]] = mapped_column(Numeric(18, 4))
    z_score: Mapped[Optional[float]] = mapped_column(Float)
    status: Mapped[AnomalyStatus] = mapped_column(SAEnum(AnomalyStatus), default=AnomalyStatus.OPEN)
    reviewed_by_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[Optional[str]] = mapped_column(Text)


# ─────────────────────────────────────────────
# AI LAYER
# ─────────────────────────────────────────────
class AIConversation(TimestampMixin, Base):
    __tablename__ = "ai_conversations"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    title: Mapped[Optional[str]] = mapped_column(String(255))
    context_page: Mapped[Optional[str]] = mapped_column(String(100))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)

    user: Mapped["User"] = relationship("User", back_populates="ai_conversations")
    messages: Mapped[list["AIMessage"]] = relationship("AIMessage", back_populates="conversation")


class AIMessage(Base):
    __tablename__ = "ai_messages"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    conversation_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("ai_conversations.id"), nullable=False)
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    role: Mapped[str] = mapped_column(String(20), nullable=False)  # user, assistant, system
    content: Mapped[str] = mapped_column(Text, nullable=False)
    data_sources: Mapped[Optional[dict]] = mapped_column(JSONB)  # citations
    chart_data: Mapped[Optional[dict]] = mapped_column(JSONB)
    tokens_used: Mapped[Optional[int]] = mapped_column(Integer)
    latency_ms: Mapped[Optional[int]] = mapped_column(Integer)
    thumbs_up: Mapped[Optional[bool]] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    conversation: Mapped["AIConversation"] = relationship("AIConversation", back_populates="messages")


class AIAction(TimestampMixin, Base):
    """Audit log for agentic write actions (propose → confirm → execute)."""
    __tablename__ = "ai_actions"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    user_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"), nullable=False)
    conversation_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("ai_conversations.id"))
    action_type: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    plan_version_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("plan_versions.id"))
    preview_data: Mapped[Optional[dict]] = mapped_column(JSONB)  # before/after values
    status: Mapped[AIActionStatus] = mapped_column(SAEnum(AIActionStatus), default=AIActionStatus.PROPOSED)
    executed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    undo_deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    prompt_used: Mapped[Optional[str]] = mapped_column(Text)
    cells_modified: Mapped[int] = mapped_column(Integer, default=0)


class FinancialEmbedding(Base):
    """PgVector embeddings for RAG over financial data."""
    __tablename__ = "financial_embeddings"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    document_type: Mapped[str] = mapped_column(String(100), nullable=False)  # metric_summary, narrative, anomaly
    document_id: Mapped[Optional[str]] = mapped_column(String(255))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list] = mapped_column(Vector(1536), nullable=False)
    metadata_: Mapped[Optional[dict]] = mapped_column("metadata", JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

    __table_args__ = (
        Index("ix_fin_embedding_tenant", "tenant_id"),
    )


class VarianceNarrative(TimestampMixin, Base):
    __tablename__ = "variance_narratives"

    id: Mapped[str] = mapped_column(UUID(as_uuid=False), primary_key=True, default=lambda: str(uuid.uuid4()))
    tenant_id: Mapped[str] = mapped_column(UUID(as_uuid=False), ForeignKey("tenants.id"), nullable=False)
    fiscal_year: Mapped[int] = mapped_column(Integer, nullable=False)
    fiscal_period: Mapped[int] = mapped_column(Integer, nullable=False)
    plan_version_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("plan_versions.id"))
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tone: Mapped[str] = mapped_column(String(50), default="executive_summary")
    ai_generated: Mapped[bool] = mapped_column(Boolean, default=True)
    edited_by_id: Mapped[Optional[str]] = mapped_column(UUID(as_uuid=False), ForeignKey("users.id"))
    edit_history: Mapped[Optional[dict]] = mapped_column(JSONB, default=list)
