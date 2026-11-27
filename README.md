# Nomos — Cloud Cost Allocation Auditor

Open, auditable FinOps web platform (**Nomos — Cloud Governance Engine**) for multi-cloud billing normalization, deterministic cost allocation, monthly budget enforcement, and explainable cost intelligence.

> **Authoritative System Design:** [`docs/system-design.md`](docs/system-design.md) (**v2.1.0**)  
> **Preserved Design Archive:** [`docs/system-design-v2.0.0.md`](docs/system-design-v2.0.0.md) (`v2.0.0`) · [`docs/system-design-v1.9.0.md`](docs/system-design-v1.9.0.md) (`v1.9.0`)

---

## Key Capabilities

- **Multi-Workspace Tenancy & Invitations:** Supports both private `INDIVIDUAL` workspaces and shared `ORGANIZATION` workspaces with instant workspace switching, member role management (`OWNER`, `ADMIN`, `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`), and SHA-256 tokenized email invitations.
- **Authentication & Enterprise SSO:** Local `Argon2id` authentication with JWT access + rotating refresh tokens alongside optional Google and Microsoft Entra OAuth 2.0 SSO.
- **Multi-Cloud CSV Ingestion & Normalization:** Streaming UTF-8 CSV ingestion (up to 50 MB) across AWS/Azure billing exports with FX conversion snapshots (`USD`, `INR`), two-tier deduplication (`PROVIDER_ID_EXACT` + `DIMENSION_AGGREGATED`), row-level validation diagnostics, and clean ingestion batch removal (`DELETE /api/v1/costs/ingest/batches/{batch_id}`).
- **Deterministic Cost Allocation Engine:** Direct tag attribution (`Project` / `CostCenter`), priority-ordered `DIRECT` and `SHARED_SPLIT` rules, manual splits using sign-aware 4-decimal `TRUNC` largest-remainder math, dynamic unallocated residuals, and interactive Project management (`POST`/`PATCH /api/v1/projects`).
- **Monthly Budgets & Live Alert Notifications:** Organization, Team, and Project monthly budgets evaluated atomically via PostgreSQL stored procedure `proc_evaluate_budgets`, paired with an in-app Alert Center, an inline header **Notifications** dropdown, a dismissible alert banner, and Web Audio chime/vibration release feedback.
- **Explainable Cost Intelligence (`INTEL-01`–`INTEL-04`):** Pure SQL + Python analyzers for statistical spend spikes (`INTEL-01`), non-production off-hours patterns (`INTEL-02`), tag hygiene (`INTEL-03`), and steady-state commitment candidates (`INTEL-04`) without external LLM dependencies.
- **Database Integrity & Audit Trail:** Normalized PostgreSQL 16 3NF schema enforced by composite tenant foreign keys, constraint triggers (`trg_validate_cost_allocations_sum`, `trg_validate_cost_record_fx_snapshot`, `trg_audit_logs_immutable`), and least-privilege roles (`finops_admin`, `app_user`, `pbi_reader`).

---

## Repository Structure

```text
cloud-cost-allocation-auditor/
├── backend/
│   ├── app/
│   │   ├── api/v1/             # API v1 router assembly, health, org/teams/projects CRUD
│   │   ├── core/               # Settings, async SQLAlchemy engine, JWT/RBAC, rate limits, middleware
│   │   ├── modules/
│   │   │   ├── auth/           # Login, refresh/logout, OAuth 2.0 SSO, workspaces & invitations
│   │   │   ├── costs/          # CSV ingestion, FX conversion, batch delete, explorer & KPIs
│   │   │   ├── allocations/    # Rules engine, TAG_DIRECT, TRUNC splits, residual queries
│   │   │   ├── budgets/        # Monthly budgets, proc_evaluate_budgets, alert acknowledgement
│   │   │   └── intelligence/   # INTEL-01..04 analyzers, recommendations lifecycle, analytics
│   │   └── main.py             # FastAPI entry point
│   ├── migrations/             # Incremental SQL migrations (workspaces & invitations)
│   ├── scripts/                # Local dev utilities (interactive password setup)
│   ├── tests/                  # Pytest suite (auth, OAuth, workspaces, ingestion, RBAC, SQL)
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/         # Layout shell, header notification bell, NomosLogo, RoleGuard
│   │   ├── context/            # Auth & active workspace context
│   │   ├── design-system/      # Aurora light tokens and reusable accessible UI primitives
│   │   ├── pages/              # Dashboard, Cost Records, Import, Allocations, Budgets, Insights, Workspace, Profile
│   │   ├── services/           # Typed API clients
│   │   └── test/               # Vitest & axe-core accessibility test suite
│   ├── package.json
│   └── vite.config.ts
├── database/
│   ├── bootstrap/              # Least-privilege role provisioning (001_roles_and_database.sql)
│   ├── migrations/             # Core 3NF schema, triggers & stored procedures (001_initial_schema.sql)
│   ├── seeds/                  # Demo organization, FX rates & sample ledger fixtures
│   ├── queries/                # Reporting views, ACID transaction & procedure verification SQL
│   └── tests/                  # SQL constraint, tenant isolation & allocation integrity suites
├── data/
│   ├── sample_billing.csv              # Baseline multi-cloud sample CSV
│   └── comprehensive_test_billing.csv  # End-to-end test CSV covering all modules & INTEL-01..04
├── docs/
│   ├── system-design.md                # Authoritative System Design (v2.1.0)
│   ├── system-design-v2.0.0.md         # Archived v2.0.0 baseline
│   ├── cloudflare-deployment.md        # Cloudflare Pages + Tunnel deployment guide
│   └── local-demo-login.md             # Interactive demo password setup instructions
├── .env.example                        # Environment variable template (no real secrets)
├── .gitignore
├── docker-compose.yml                  # PostgreSQL 16 local container
└── README.md
```

---

## Prerequisites

- **Python** `3.11+`
- **Node.js** `18+` and **npm**
- **PostgreSQL 16** (via Docker Compose or native local PostgreSQL 16 installation)

---

## Local Setup & Run Guide

### 1. Configure Environment Variables

Copy `.env.example` to `.env` in the repository root and replace every `REPLACE_WITH_*` placeholder with your own local credentials:

```powershell
Copy-Item .env.example .env
```

Generate a 64-character hex `SECRET_KEY`:

```powershell
python -c "import secrets; print(secrets.token_hex(32))"
```

> **Security Note:** `.env` is ignored by `.gitignore`. Never commit `.env`, real database passwords, OAuth client secrets, or JWT signing keys to Git.

### 2. Start PostgreSQL 16 & Apply Schema

```powershell
docker compose up -d postgres
```

Provision database roles, schema, workspace migration, and demo seed data using your chosen role passwords:

```powershell
psql -U postgres -v finops_admin_pw="YOUR_ADMIN_PW" -v app_user_pw="YOUR_APP_PW" -v pbi_reader_pw="YOUR_PBI_PW" -f database/bootstrap/001_roles_and_database.sql
psql -U finops_admin -d finops_db -f database/migrations/001_initial_schema.sql
psql -U finops_admin -d finops_db -f backend/migrations/001_workspaces_and_invitations.sql
psql -U finops_admin -d finops_db -f database/seeds/001_demo_data.sql
```

See [`docs/local-demo-login.md`](docs/local-demo-login.md) to set an interactive local password for seeded demo accounts.

### 3. Run the Backend (FastAPI)

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Verify API & database health:

```powershell
curl.exe -i http://127.0.0.1:8000/api/v1/health
```

### 4. Run the Frontend (React + Vite)

```powershell
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173` in your browser.

---

## Running Tests

### Backend (`pytest`)

```powershell
cd backend
pytest
```

### Frontend (`tsc`, production build, & `vitest`)

```powershell
cd frontend
npx tsc --noEmit
npm run build
npm test -- --run
```

---

## Deployment Guides

- **Azure Architecture & Cost Protection:** See [`docs/system-design.md`](docs/system-design.md) (§20, §25).
- **Cloudflare Pages + Tunnel Option:** See [`docs/cloudflare-deployment.md`](docs/cloudflare-deployment.md).
