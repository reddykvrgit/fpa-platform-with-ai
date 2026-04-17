# FP&A Platform — AI-Native Financial Planning

Production-ready MVP built from the PRD specification.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| **Backend** | Python 3.12, FastAPI, SQLAlchemy (async) |
| **Database** | PostgreSQL 16 + pgvector extension |
| **AI / Agents** | LangGraph, LangChain, LangSmith, OpenAI GPT-4o |
| **Frontend** | React 18, Vite, Tailwind CSS, Recharts |
| **Task Queue** | Celery + Redis |
| **Auth** | JWT (HS256), bcrypt, Google/Microsoft OAuth |
| **Infra** | Docker Compose, Nginx |

## Architecture

```
┌─────────────────────────────────────────────────────┐
│                   React Frontend                      │
│   Dashboard · Planning Grid · AI Chat · Anomalies    │
└─────────────────┬───────────────────────────────────┘
                  │ REST API + SSE
┌─────────────────▼───────────────────────────────────┐
│              FastAPI Backend (async)                  │
│  Auth · Planning · Dashboards · Integrations · AI    │
└─────────────────┬───────────────────────────────────┘
        ┌─────────┼──────────┬───────────┐
        ▼         ▼          ▼           ▼
   PostgreSQL  pgvector   Redis/     LangGraph
   + pgvector  (embeddings) Celery    AI Agent
                           (tasks)    + LangSmith
```

### Data Pipeline (Medallion Architecture)
```
ERP Sources → Bronze (raw) → Silver (validated/normalized) → Gold (pre-aggregated metrics)
```

### AI Agent Architecture (LangGraph)
```
User Query → Intent Classifier → Router
                                    ├── Financial Q&A (RAG + pgvector)
                                    ├── Variance Commentary Generator
                                    ├── Anomaly Analysis
                                    ├── Scenario Generation
                                    └── Agentic Action (propose→preview→confirm→execute)
```

## Quick Start

### Prerequisites
- Docker & Docker Compose
- OpenAI API key
- (Optional) LangSmith API key for tracing

### 1. Clone & Configure

```bash
git clone <repo>
cd fpa-platform
cp backend/.env.example backend/.env
```

Edit `backend/.env`:
```
OPENAI_API_KEY=sk-...
LANGCHAIN_API_KEY=ls-...  # optional
```

### 2. Start the stack

```bash
docker-compose up -d
```

Services start at:
- Frontend: http://localhost:3000
- Backend API: http://localhost:8000
- API Docs: http://localhost:8000/api/docs (debug mode)

### 3. Local Development

**Backend:**
```bash
cd backend
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

**Database:**
```bash
docker-compose up db redis -d
```

## Key API Endpoints

### Authentication
```
POST /api/v1/auth/register    # Create tenant + admin user
POST /api/v1/auth/login       # Get JWT token
GET  /api/v1/auth/me          # Current user
```

### AI Assistant (LangGraph Agent)
```
POST /api/v1/ai/chat                     # Q&A, streaming
POST /api/v1/ai/variance-commentary      # Auto-generate narrative
POST /api/v1/ai/actions/{id}/confirm     # Confirm agentic action
GET  /api/v1/ai/conversations            # History
```

### Planning
```
GET  /api/v1/planning/versions           # List plan versions
POST /api/v1/planning/versions           # Create new version
GET  /api/v1/planning/versions/{id}/cells # Grid data
PATCH /api/v1/planning/versions/{id}/cells # Bulk save
POST /api/v1/planning/versions/{id}/submit # Submit for approval
POST /api/v1/planning/versions/{id}/approve
POST /api/v1/planning/versions/{id}/lock
```

### Dashboards
```
GET /api/v1/dashboards/cfo-summary       # CFO KPIs
GET /api/v1/dashboards/pl                # P&L with variance
GET /api/v1/dashboards/department/{id}   # Dept dashboard
GET /api/v1/dashboards/revenue           # Revenue analytics
GET /api/v1/dashboards/metrics/trend     # Single metric trend
```

### Data Integration
```
GET  /api/v1/integrations/               # List connections
POST /api/v1/integrations/               # Add connection
POST /api/v1/integrations/{id}/sync      # Trigger sync
GET  /api/v1/integrations/{id}/sync-logs # Sync history
GET  /api/v1/integrations/quickbooks/auth-url
```

### Anomalies
```
GET  /api/v1/anomalies/                  # List anomalies
POST /api/v1/anomalies/{id}/review       # Mark reviewed
```

## RBAC Roles

| Role | Access |
|------|--------|
| `admin` | Full platform, user management, integrations |
| `fpa_analyst` | Full planning & dashboards read/write |
| `finance_manager` | Full access + approval workflow |
| `budget_owner` | Own department planning input + read-only dashboards |
| `executive_viewer` | Read-only dashboards |

## Database Schema

Core tables:
- `tenants` — Multi-tenant root
- `users` — Users with RBAC roles
- `entities` / `departments` — Org structure
- `chart_of_accounts` — COA with pgvector embeddings for AI mapping
- `integrations` + `sync_logs` — Connector management
- `bronze_transactions` — Raw ERP data
- `silver_gl_entries` — Validated, normalized GL
- `gold_metrics` — Pre-aggregated for dashboards
- `plan_versions` + `plan_cells` — Planning engine
- `approval_requests` — Workflow
- `anomalies` — Detected outliers
- `ai_conversations` + `ai_messages` — Chat history
- `ai_actions` — Agentic action audit log
- `financial_embeddings` — RAG vectors (pgvector)
- `variance_narratives` — AI-generated commentary

## LangSmith Integration

All AI agent runs are automatically traced in LangSmith when configured:

```env
LANGCHAIN_TRACING_V2=true
LANGCHAIN_API_KEY=ls-...
LANGCHAIN_PROJECT=fpa-platform-mvp
```

View traces at https://smith.langchain.com

## Production Deployment Checklist

- [ ] Set `DEBUG=false`
- [ ] Generate strong `SECRET_KEY` (32+ chars)
- [ ] Use AWS Secrets Manager for credentials
- [ ] Configure TLS/SSL on load balancer
- [ ] Set up CloudWatch / Datadog monitoring
- [ ] Configure PostgreSQL connection pooling (PgBouncer)
- [ ] Enable Redis persistence
- [ ] Set up S3 for export storage
- [ ] Configure SES for email notifications
- [ ] Run Alembic migrations instead of auto-create
- [ ] Enable SOC 2 audit logging

## Roadmap (Post-MVP)

**Phase 2:**
- SAP ECC, Oracle EBS connectors
- Close management & reconciliation
- Intercompany eliminations
- Custom report builder
- Row-level security
- SSO / SAML

**Phase 3:**
- AI fine-tuning on customer data
- Multi-language support
- Mobile native app
- Consolidation 5+ entities
