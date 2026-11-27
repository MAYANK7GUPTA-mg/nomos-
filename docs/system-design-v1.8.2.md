# Cloud Cost Allocation Auditor — System Design Document (Layer 1)

**Status:** Final Layer 1 Technical Specification (v1.8.2) for User Review *(Implementation Status: PLANNED / UNVERIFIED)*  
**Project:** Cloud Cost Allocation Auditor  
**Scope:** University Main Project / Production-Grade FinOps SaaS Architecture  
**Version:** 1.8.2  
**Date:** 2026-11-11  

---

## 1. Project Overview & Problem Statement

### 1.1 Executive Summary
Modern software engineering organizations deploy cloud infrastructure across multi-cloud environments (principally Microsoft Azure and Amazon Web Services). As microservices, serverless components, and ephemeral test environments proliferate, cloud spending fractures across disjointed organizational units. Without automated cost attribution, real-time visibility, and proactive financial governance, engineering teams experience bill shock, untracked shared infrastructure costs, and budget overruns.

**Cloud Cost Allocation Auditor** is an open, secure FinOps and cloud cost governance application. It provides automated ingestion of billing line items from CSV uploads and live cloud APIs, normalizes cost metrics across heterogeneous cloud providers, allocates expenses to granular cost centers (teams, projects, environments, and shared services), detects budget breaches and statistical anomalies, alerts stakeholders across web and native Windows desktop channels, and generates explainable, advisory-only cost optimization recommendations.

### 1.2 Problem Statement
1. **Attribution Deficit & Untagged Infrastructure:** Cloud provider invoices aggregate expenses at the account or subscription level, masking which team, service, or feature drove a cost surge. Shared resources (e.g., shared Kubernetes clusters, virtual networks, NAT gateways) remain unallocated.
2. **Delayed Feedback Loops:** Native cloud billing reporting operates with a 24–48 hour ingestion latency. Disconnected spreadsheets and manual reconciliation fail to catch runaway spend before monthly invoice finalization.
3. **Rigid Tooling & Fragmented Alerting:** Existing enterprise FinOps solutions are prohibitively expensive or locked behind proprietary enterprise contracts. Developers lack lightweight desktop notifications and contextual anomaly explanations.
4. **Safety in Optimization:** Automated infrastructure modification or script-driven instance termination poses severe operational risk. Engineers require actionable, advisory-only insights backed by transparent heuristics and data provenance rather than black-box automated destruction.

---

## 2. Target Users, Roles & Multi-Tenancy Model

### 2.1 Multi-Tenant Logical Hierarchy
The platform implements a logical multi-tenant hierarchy. Every organization is isolated by strict foreign key boundaries and tenant-scoped query filters enforced at both the database and application levels.

```
Organization (e.g., Enterprise or Academic Department)
│
├── Teams (Engineering, Data Science, QA)
│    └── Projects (Service Alpha, Data Pipeline, Demo Env)
│         └── Project Assignments (Project Managers assigned to projects)
│
├── Cost Allocation Rules & Targets (Direct & percentage-split shared rules)
│
├── Cloud Accounts (Azure Subscriptions, AWS Accounts)
│    └── Billing Line Items (cost_records) ──1:N──> Project Cost Splits (cost_allocations)
│
└── Users & Organization Memberships (Scoped RBAC per Organization)
```

- **Multi-Tenant Isolation:** An organization represents a corporate entity, department, or institutional account. A single database serves multiple organizations with strict tenant partitioning (`organization_id` on all organization-owned tables) enforced through verified JWT membership checks in application middleware and database-level Row-Level Security (`ENABLE` + `FORCE ROW LEVEL SECURITY`) bound to application-established transaction context (`SET LOCAL app.organization_id`, alongside explicit `WHERE organization_id` filters, invoker-rights views, and trusted `current_user`-authenticated Power BI views; see Section 8.4 for trust boundaries).
- **Multi-Org User Membership:** A single user identity (email/credentials) can belong to multiple organizations and hold different roles in each organization. All **organization-scoped** authenticated endpoints validate and enforce the active `X-Organization-Id` header against `organization_memberships`. **Pre-organization / global authenticated endpoints** (`GET /auth/organizations`, `POST /organizations/invitations/accept`, `POST /auth/logout`) require a valid `Authorization: Bearer <token>` JWT without requiring `X-Organization-Id`.
- **No Personal Solo Accounts in v1:** Every user must belong to at least one organization.
- **Many-to-Many Account Mapping & Shared-Cost Allocation:** Cloud accounts (e.g., an AWS payer account or Azure subscription) can host resources belonging to multiple projects and teams. A single billing line item in `cost_records`—whether positive usage charges or **negative credits, refunds, discounts, and billing adjustments**—can be split across multiple projects via signed `cost_allocations` (using tag matching, direct assignment rules, or percentage-split rules for shared infrastructure like NAT gateways and Kubernetes clusters).
- **Unallocated Costs:** Any billing line item (or residual unallocated percentage of a line item) without a matching rule or tag has zero or partial rows in `cost_allocations`. The signed remainder (`converted_cost_amount - SUM(allocated_converted_amount)`, nonzero positive or negative) represents **Unallocated Spend**. Organization-wide **aggregate Unallocated Spend totals** appear in financial summary dashboards and exports (including read-only views for `FINANCE_VIEWER`), whereas inspecting individual unallocated billing line items (`/costs/unallocated`) and performing remediation allocations (`/costs/{id}/allocations`) are restricted to `ORGANIZATION_OWNER`, `CLOUD_ADMINISTRATOR`, and `FINOPS_ANALYST`.

### 2.2 Role-Based Access Control (RBAC) Matrix

| Capability / Action | Organization Owner | Cloud Administrator | FinOps Analyst | Project Manager | Finance Viewer |
|---|:---:|:---:|:---:|:---:|:---:|
| **Manage Org Settings & Name** | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Invite / Remove Users & Assign Roles** | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Transfer Org Ownership** | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Connect / Disconnect Cloud Accounts** | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Manage Org FX Rate Overrides** | ✅ | ✅ | ❌ | ❌ | ❌ |
| **Configure Allocation Rules** | ✅ | ✅ | ✅ | ❌ | ❌ |
| **Configure Budgets & Anomaly Thresholds**| ✅ | ✅ | ❌ | ❌ (View assigned) | ❌ |
| **Assign Project Managers to Projects** | ✅ | ✅ | ❌ | ❌ | ❌ |
| **View Org-Wide Cost Dashboards (Incl. Unallocated Aggregate)** | ✅ | ✅ | ✅ | ❌ | ✅ |
| **Inspect Individual Unallocated Lines & Manual Remediation** | ✅ | ✅ | ✅ | ❌ | ❌ |
| **View Project-Scoped Cost Dashboards** | ✅ | ✅ | ✅ | ✅ (Assigned only)| ✅ |
| **Trigger CSV / Synthetic Ingestion** | ✅ | ✅ | ✅ | ❌ | ❌ |
| **View AI Advisory Recommendations** | ✅ | ✅ | ✅ | ✅ (Assigned only)| ✅ |
| **Export Financial Reports (CSV / PDF)** | ✅ | ✅ | ✅ | ✅ (Assigned only)| ✅ |
| **View Security Audit Logs** | ✅ | ❌ | ❌ | ❌ | ❌ |
| **Direct Cloud Resource Modification** | 🚫 *Forbidden* | 🚫 *Forbidden* | 🚫 *Forbidden* | 🚫 *Forbidden* | 🚫 *Forbidden* |

*Note on Project Managers:* A user with the `PROJECT_MANAGER` role has data access strictly limited to projects where an active record exists in `project_assignments` (validated to ensure the user belongs to the organization and holds the `PROJECT_MANAGER` role). Project Managers **never** see `ORGANIZATION`-scoped (`scope = 'ORGANIZATION'`, `project_id IS NULL`), `TEAM`-scoped (`scope = 'TEAM'`, `project_id IS NULL`), or unallocated cost records, budgets, alerts, or AI recommendations. All Project Manager queries enforce:
- Cost queries: `WHERE ca.organization_id = :active_org_id AND ca.project_id IN (SELECT project_id FROM project_assignments WHERE user_id = :current_user_id AND organization_id = :active_org_id)`.
- Budgets, alerts, and AI recommendations: `WHERE organization_id = :active_org_id AND scope = 'PROJECT' AND project_id IN (SELECT project_id FROM project_assignments WHERE user_id = :current_user_id AND organization_id = :active_org_id)`.

*Note on Finance Viewers:* A user with the `FINANCE_VIEWER` role has read-only access to organization-wide cost dashboards, trend charts, project cost summaries, and financial exports—including the **aggregate Unallocated Spend total** shown in organization summaries (`/costs/summary`, `/costs/trends`, `/reports/export`). However, `FINANCE_VIEWER` **cannot** inspect individual unallocated billing line items (`/costs/unallocated`) or execute manual allocations/remediation (`PUT /costs/{id}/allocations`).

---

## 3. System Architecture & Component Responsibilities

The system consists of a centralized backend, an Azure-hosted relational database, object storage for raw imports, a modern responsive web client, and a native Windows desktop client for background status monitoring.

```
                           +----------------------------------------+
                           |       External Cloud Billing APIs      |
                           |  - AWS Cost Explorer API (Planned)     |
                           |  - Azure Cost Management API (Planned) |
                           +-------------------+--------------------+
                                               ^
                                               | Dedicated Worker Polling
                                               v
+-----------------------+          +-----------+------------+          +-------------------------+
|   React Web App       |  HTTPS   |  FastAPI Backend +     |  SQL     | Azure Database for      |
|   (TypeScript / Vite  |<-------->|  Dedicated Worker      |<-------->| PostgreSQL (Flex Server)|
|   Recharts Dashboard) |          |  (SKIP LOCKED Queue)   |          | - 3NF Schema & Integrity|
+-----------------------+          |  - RBAC, RLS & Tenant  |          | - RLS, Procs & Triggers |
                                   |  - Normalization &     |          +-------------------------+
+-----------------------+          |    Allocation Engine   |                      |
|   Windows Desktop App |  HTTPS   |  - Budget & Alerts Svc |                      | Import Mode (SSL
|   (Tauri + React/TS   |<-------->+  - AI Advisory Engine  |                      | + Client IP Rule)
|   System Tray & Toast)|                      |                                   v
+-----------------------+                      | Ingestion /           +-------------------------+
                                               | Storage               | Power BI Desktop        |
                                               v                       | (Analytical Deliverable)|
                                   +-----------+------------+          +-------------------------+
                                   | Azure Blob Storage     |
                                   | - CSV Uploads          |
                                   | - Synthetic Datasets   |
                                   | - Exported Reports     |
                                   +------------------------+
```

### 3.1 Component Breakdown
1. **Web Frontend (React + TypeScript):**
   - High-density FinOps dashboard powered by Recharts.
   - Comprehensive cost drill-downs by provider, service, tag, project, team, and unallocated pool.
   - Asynchronous CSV billing data uploader with drag-and-drop schema verification and real-time job-status polling.
   - Budget configuration, user management, shared-cost allocation rule configuration, and AI advisory inspection panels.
2. **Desktop Application (Tauri + React/TypeScript):**
   - Native Windows lightweight client packaging the same core UI modules via Microsoft Edge WebView2.
   - System tray icon displaying live budget health color indicators (Normal, Warning, Critical).
   - Windows toast notifications triggered when the backend detects threshold breaches or cost spikes.
   - Background polling worker that keeps alert metrics updated while minimized.
   - **Strict Security Rule:** The desktop application communicates exclusively via HTTPS with the secured FastAPI backend. It never stores cloud API keys, secret access tokens, or direct database credentials.
3. **Backend Service & Dedicated Worker (Python + FastAPI + DB-Backed Worker):**
   - Asynchronous RESTful API framework utilizing SQLAlchemy 2.0 (asyncio) and `asyncpg`.
   - Normalization pipeline converting AWS Cost Explorer JSON, Azure Cost Management line items, and generic billing CSVs into a standardized `cost_records` schema (supporting signed positive charges and negative credits/refunds/adjustments).
   - Shared-Cost Allocation Engine evaluating ordered `allocation_rules` and populating `cost_allocations` under parent-row `SELECT ... FOR UPDATE` locking and sign-aware largest-remainder rounding.
   - Anomaly detection engine combining statistical rolling-z-score models with rule-based spending threshold monitors.
   - AI Advisory Service generating human-in-the-loop recommendations using explicitly configured Azure OpenAI (or opt-in fallback / deterministic heuristics).
   - Dedicated single-process Background Worker executing scheduled cloud polling, budget evaluations, and notification dispatches on an APScheduler timer (with `pg_try_advisory_lock`), while dispatching and recovering asynchronous CSV ingestion batches strictly through PostgreSQL (`ingestion_batches` polled via `SELECT ... FOR UPDATE SKIP LOCKED`, heartbeats, and stale-job reclamation).
4. **Relational Database (Azure Database for PostgreSQL - Flexible Server, v15/16+):**
   - Third Normal Form (3NF) compliant relational schema (23 interrelated tables), with explicitly documented, trigger-validated point-in-time FX/converted-amount ledger snapshots in `cost_records`.
   - Enforces referential integrity, cross-table organization composite foreign keys, check constraints, unique deduplication keys, database-level triggers (`trg_validate_cost_record_fx_snapshot`, signed allocations, audit actor, alert ack), immutable audit logging, application-context Row-Level Security (`ENABLE` + `FORCE ROW LEVEL SECURITY` across a full 23-table coverage model), invoker-rights application views (`view_monthly_cost_summary` with `security_invoker = true`), and owner-rights tenant-isolated `SECURITY BARRIER` Power BI reporting views (`view_pbi_*`).
5. **Object Storage (Azure Blob Storage):**
   - Secure repository **strictly** for uploaded CSV billing files, synthetic CSV fixtures, and generated PDF/CSV financial audit reports. Raw AWS/Azure billing API JSON responses are **not** persisted in Blob Storage in v1 (normalized directly in memory into PostgreSQL `cost_records` and `tags_json`).
6. **Analytics Engine (Power BI Desktop - University Deliverable):**
   - Standalone analytical report model (`.pbix`) connecting in **Import Mode** exclusively to four `db_admin`-owned, view-owner-rights (`security_invoker = false, security_barrier = true`) PostgreSQL reporting views (`view_pbi_monthly_cost_summary`, `view_pbi_daily_cost_details`, `view_pbi_budget_status`, `view_pbi_org_dimensions`) via dedicated per-organization login roles (`pbi_org_<slug>` inheriting strictly from `pbi_viewer_group` and mapped 1:1 through `pbi_tenant_principals` via unspoofable `current_user`) over TLS (`sslmode=require`) and narrowly scoped firewall rules (see Section 14.2 for the definitive Power BI security specification).
   - Contains executive cost models, variance decompositions, shared-allocation breakdowns, and tag compliance matrices.

---

## 4. Core User Workflows

### 4.1 Workflow 1: Asynchronous Billing Ingestion (CSV / Synthetic & Live API)
```mermaid
sequenceDiagram
    autonumber
    actor User as FinOps Analyst / Cloud Admin
    participant UI as Web / Desktop App
    participant API as FastAPI Backend
    participant Blob as Azure Blob Storage
    participant Worker as Dedicated Worker
    participant DB as Azure PostgreSQL DB

    alt Asynchronous File Upload Flow (Demo / Synthetic)
        User->>UI: Uploads Billing CSV (AWS / Azure format)
        UI->>API: POST /api/v1/billing/upload (Multipart Form)
        API->>API: Validate MIME, size (<=50MB) & CSV headers
        API->>Blob: Stream raw CSV copy to Azure Blob Storage FIRST (returns blob_uri)
        API->>DB: Acquire per-account guard & INSERT ingestion_batches (status='PENDING', blob_uri)
        Note over API,Blob: If DB INSERT hits 409 Conflict or fails, API deletes orphan Blob object
        API->>DB: Emit NOTIFY ingestion_ready (PostgreSQL row is durable queue)
        API-->>UI: HTTP 202 Accepted { job_id, status: "PENDING" }
        loop Poll until COMPLETED or FAILED
            UI->>API: GET /api/v1/billing/jobs/{job_id}
            API-->>UI: Current batch status & progress counters
        end
        Worker->>DB: Claim PENDING batch (FOR UPDATE SKIP LOCKED) -> PROCESSING, heartbeat_at=NOW()
        Worker->>Blob: Download CSV via blob_uri
        Worker->>DB: Normalize missing resource_id/region & resolve active non-expired FX Rate
        Worker->>DB: Bulk upsert signed cost_records via line_identity_hash & expanded content_hash
        Worker->>DB: Lock parent cost_records (ORDER BY id ASC FOR UPDATE) & compute signed cost_allocations
        Worker->>DB: Update heartbeat_at per chunk; log row errors; UPDATE ingestion_batches (COMPLETED)
        opt If row validation errors exist
            UI->>API: GET /api/v1/billing/jobs/{job_id}/errors
            API-->>UI: Return line-level validation diagnostics
        end
    else Live Cloud Sync Flow (Planned)
        User->>UI: Click "Sync Cloud Accounts" (or triggered by background worker)
        Worker->>API: Retrieve secret from Azure Key Vault / decrypt local demo fallback
        Worker->>Worker: Query Azure Cost Management / AWS Cost Explorer (72h window) in memory
        Note over Worker,DB: Raw cloud API JSON responses are normalized in memory (NOT persisted to Blob Storage)
        Worker->>DB: Upsert signed cost_records via line_identity_hash (revise via content_hash)
        Worker->>DB: Lock revised cost_records (ORDER BY id ASC FOR UPDATE) & recalculate cost_allocations
        API-->>UI: Update sync status and timestamps
    end
```

### 4.2 Workflow 2: Billing Deduplication, Revisions & Concurrent Allocation Integrity
To guarantee billing accuracy and concurrency safety during large CSV imports (up to 50,000 rows), sliding-window API syncs, and concurrent manual allocations:

1. **Normalization of Missing Resource IDs and Regions:**
   - Account-level and global cloud charges (e.g., AWS Support fees, Tax, Savings Plans, Azure Advisor/Bandwidth, Route 53, IAM) frequently omit `resource_id` or `region`.
   - Before hashing or inserting into `cost_records`, empty or missing `resource_id` is normalized to `'__UNSPECIFIED_RESOURCE__'` and missing/cross-region `region` is normalized to `'GLOBAL'`. Both columns remain `NOT NULL`, ensuring deterministic identity hashing and consistent grouping across dashboards and Power BI.
2. **Canonical Billing-Line Identity (`line_identity_hash`, SHA-256):**
   - **Tier 1 — Genuine Provider-Supplied Unique Identifiers (`dedup_confidence = 'PROVIDER_ID_EXACT'`):** Reserved strictly for sources providing a genuine provider-guaranteed unique billing line ID—such as AWS Cost and Usage Report (`identity/LineItemId`), Azure EA/MCA detailed billing exports containing an explicit unique row/line ID, or synthetic test CSVs containing an explicit unique `line_item_id`. `line_identity_hash` is computed from `organization_id | cloud_account_id | billing_date | provider_line_item_id`.
   - **Tier 2 — Composite Dimension Identity (`dedup_confidence = 'DIMENSION_AGGREGATED'`):**
     - *Scope:* Applies to **Azure Cost Management Query API outputs** (`MeterId + ResourceId + ChargeType + UsageDate + BillingPeriod` is a composite dimension tuple, NOT a guaranteed globally unique line ID) as well as generic billing CSVs lacking unique line IDs.
     - *Why row-order occurrence numbering is avoided:* Assigning a synthetic sequence number (`occurrence_seq`) based on row position within a CSV fails whenever rows are re-sorted, filtered, inserted, or edited across re-exported CSV files—causing shifted sequence numbers and false duplicate or mismatch errors.
     - *Deterministic Canonical Dimension Policy:* When `provider_line_item_id` is absent, the ingestion worker builds a deterministic **Canonical Dimension Key** from stable billing attributes: `organization_id | cloud_account_id | billing_date | service_name | normalized_resource_id | normalized_region | sku_id | meter_name | usage_type | charge_type | pricing_unit | original_currency`. Within the same upload batch or complete paginated API query run, the parser accumulates all rows/pages in memory and pre-aggregates (`SUM(usage_quantity)`, `SUM(original_cost_amount)`) identical canonical dimension tuples before computing `line_identity_hash`.
     - *Cross-Batch `DIMENSION_AGGREGATED` Reconciliation Policy (Preventing Partial Overwrites):* Because sources lacking `provider_line_item_id` cannot distinguish two independent same-day line items from a single split extract across separate files, cross-batch collisions follow strict source-specific rules:
       - **Multi-Page Live Cloud API Sync (`LIVE_API`):** All paginated pages (`nextLink` / cursor) for a 72-hour query window are buffered completely in memory before aggregation and upsert; if any page fetch fails, the batch aborts without committing partial aggregates. Once all pages succeed, the `LIVE_API` batch represents the provider's authoritative revised total for each `(billing_date, dimension)` key and updates revised rows where `content_hash IS DISTINCT FROM EXCLUDED.content_hash`.
       - **Separate CSV / Synthetic Uploads (`CSV_UPLOAD` / `SYNTHETIC_DATASET`):** Partial or departmental CSV exports (e.g., uploading a `$30.00` subset CSV after an earlier `$120.00` batch for the same `(billing_date, dimension)` tuple) **must NOT silently overwrite** an existing stored aggregate from a different `ingestion_batch_id`. Under the default **`restatement_mode = 'PRESERVE_EXISTING'`**, when a separate batch (`EXCLUDED.ingestion_batch_id IS DISTINCT FROM cost_records.ingestion_batch_id`) encounters an existing `DIMENSION_AGGREGATED` record whose `content_hash` differs, the upsert skips overwriting the stored record, logs a structured conflict diagnostic in `ingestion_row_errors` (`DIMENSION_AGGREGATED_CROSS_BATCH_CONFLICT`), and notifies the analyst to either supply unique `provider_line_item_id` values or explicitly submit an audited replacement batch flagged `restatement_mode = 'REPLACE_EXISTING_DIMENSIONS'` (intended strictly for complete authoritative full-account exports). Same-batch crash retries (`ingestion_batch_id` matches) remain 100% idempotent.
     - *Explicit Deduplication Limitation:* **The system does not claim line-level uniqueness across sources lacking genuine provider-guaranteed unique line IDs.** Partial non-authoritative CSV re-uploads sharing dimensions with an existing batch are surfaced safely in `ingestion_row_errors` rather than silently corrupting historical aggregates.
3. **Handling Revised Billing Records & Exchange-Rate Validation (`content_hash`, SHA-256):**
   - **Expanded Content Hash:** To capture every mutable attribute affecting financial totals or allocation classification, `content_hash` hashes:
     `original_cost_amount | original_currency | usage_quantity | exchange_rate_id | exchange_rate | exchange_rate_date | exchange_rate_source | converted_cost_amount | converted_currency | service_name | resource_id | resource_name | region | sku_id | meter_name | usage_type | charge_type | pricing_unit | canonical_sorted_tags_json`.
   - Chunked bulk upserts (1,000 rows per transaction) target `ON CONFLICT (organization_id, cloud_account_id, billing_date, line_identity_hash)`, executing unconditional revision updates for `PROVIDER_ID_EXACT` and complete `LIVE_API` syncs (`WHERE cost_records.content_hash IS DISTINCT FROM EXCLUDED.content_hash`), while enforcing the `PRESERVE_EXISTING` guard for conflicting cross-batch `DIMENSION_AGGREGATED` CSV uploads. Every inserted or updated row passes `trg_validate_cost_record_fx_snapshot` validating active FX ownership, currency pair, rate/date/source equality, and `ROUND(original_cost_amount * exchange_rate, 4)` calculation.
   - **Atomic Revision Recalculation & Signed Rounding:** When a billing line's cost (positive charge or negative credit/refund/adjustment) or tags change, the transaction locks the affected `cost_records` rows in deterministic ascending primary-key order (`ORDER BY id ASC FOR UPDATE`) and recalculates `cost_allocations`: automated allocations (`TAG_DIRECT`, `RULE_DIRECT`, `RULE_SHARED_SPLIT`) re-evaluate current rules/tags, while `MANUAL` allocations preserve their configured `allocation_percentage` splits and recompute `allocated_converted_amount` using sign-aware largest-remainder rounding (truncation toward zero `TRUNC(..., 4)` followed by +/- `0.0001` cent distribution across largest fractional remainders so exact sign parity and bounded residual invariants always hold).
   - **Exchange-Rate Correction & Revaluation Workflow:** When an administrator adds or corrects an organization FX rate (affecting historical dates), the backend exposes a controlled revaluation action (`POST /api/v1/billing/revalue-fx` for a bounded date range and currency pair). The worker locks affected `cost_records` rows (`ORDER BY id ASC FOR UPDATE`), updates `exchange_rate_id`, snapshot FX fields, `converted_cost_amount`, `content_hash`, and `updated_at`, recalculates `cost_allocations` in the same transaction, logs `FX_REVALUATION` in `audit_logs`, and triggers budget re-evaluation.
4. **Concurrent Allocation Locking Strategy & Deadlock Prevention:**
   - **Deterministic Multi-Record Lock Ordering:** Whenever an operation locks multiple resources, locks are acquired strictly top-down (`allocation_rules` before `cost_records`) and always in **ascending primary-key order (`ORDER BY id ASC`)**. Transactions remain strictly bounded (chunks `<= 1,000` rows) and never wait on external HTTP requests while holding database row locks.
   - **Cost-Record Parent Lock:** Every write to `cost_allocations` (ingestion, rule re-evaluation, FX revaluation, or manual `PUT /costs/{id}/allocations`) first executes `SELECT id, converted_cost_amount, converted_currency FROM cost_records WHERE id = :cost_record_id AND organization_id = :org_id FOR UPDATE` (or `WHERE id = ANY(:ids) ORDER BY id ASC FOR UPDATE` for batches).
   - **Allocation-Rule Parent Lock:** Every mutation to `allocation_rule_targets` first locks `SELECT id, rule_type FROM allocation_rules WHERE id = :rule_id AND organization_id = :org_id FOR UPDATE` before validating `SUM(allocation_percentage) <= 100.00`.
   - **Concurrent-Import Protection:** A PostgreSQL partial unique index on `ingestion_batches` (`uq_active_ingestion_per_account ON ingestion_batches (organization_id, cloud_account_id) WHERE status IN ('PENDING', 'PROCESSING') AND cloud_account_id IS NOT NULL`) ensures at most one active import executes per cloud account at any moment. Concurrent import attempts receive `HTTP 409 Conflict`.

### 4.3 Workflow 3: Budget Evaluation, UTC Timezone & Deduplicated Alert Triggering
1. **Standardized UTC Evaluation Window:** All budget periods (`MONTHLY`, `QUARTERLY`), billing dates (`cost_records.billing_date`), and scheduler triggers operate strictly in **UTC (`TIMEZONE 'UTC'`)**—matching AWS and Azure UTC billing day boundaries.
2. The dedicated background worker triggers budget evaluation hourly (or after ingestion/FX revaluation), acquiring a session-level PostgreSQL advisory lock (`pg_try_advisory_lock`) for the organization's evaluation task.
3. The evaluation executes stored procedure `proc_evaluate_budgets(p_org_id)`, reading `organizations.default_currency` for the organization's active reporting currency.
4. Spend is aggregated strictly within UTC-bounded period dates (`billing_date >= v_period_start AND billing_date < v_period_end`) matching the budget's `scope`:
   - `ORGANIZATION`: Total `cost_records.converted_cost_amount` (allocated + unallocated).
   - `TEAM`: Total `cost_allocations.allocated_converted_amount` across all projects in `team_id`.
   - `PROJECT`: Total `cost_allocations.allocated_converted_amount` for `project_id`.
5. **Strict Alert Deduplication (Preserving Acknowledged Alerts):**
   - Every threshold alert generates a deterministic `idempotency_key`: `BUDGET:<budget_id>:<period_start_date>:REV<budget_revision>:<threshold_tier>` (e.g., `WARNING_80` or `CRITICAL_100`).
   - Database partial unique index `uq_alerts_idempotency ON alerts (organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL` guarantees an alert for a given threshold tier and budget revision is inserted **at most once per billing period** (`ON CONFLICT DO NOTHING`).
   - If a user acknowledges a `WARNING` alert (`is_acknowledged = TRUE`), subsequent hourly runs will **not** recreate it. A new alert is generated only if spending crosses a higher tier (e.g., `CRITICAL_100`) or if an admin modifies the budget limit/threshold (which increments `budgets.revision`).

### 4.4 Workflow 4: AI-Generated Advisory Recommendations
1. User or scheduled task requests an advisory audit for a project or billing cycle.
2. The backend extracts aggregate cost statistics, recent resource spikes, idle indicators, and historical variance.
3. Prompt payload containing only non-sensitive metadata (service names, usage aggregates, variance percentages; zero access keys, zero PII) is sent to the configured AI provider (or evaluated locally via deterministic heuristic rules if AI is disabled).
4. AI generates structured optimization strategies (e.g., idle compute right-sizing, storage tier migration, reserved capacity evaluation).
5. The recommendation is stored in `ai_recommendations` with explicit provenance metadata:
   - Analysis window and source metrics.
   - Confidence score and rationale.
   - Prominent flag: `ADVISORY_ONLY: Human approval required. No resources have been modified.`

---

## 5. Functional & Non-Functional Requirements

### 5.1 Functional Requirements (FR)

- **FR-01 (Multi-Tenancy):** The system shall isolate all data, budgets, accounts, allocation rules, and users by `organization_id`.
- **FR-02 (Authentication & RBAC):** Users must authenticate via secure JWT tokens with refresh-token rotation. The system must enforce 5 distinct roles at the API layer, with resource-level scoping for Project Managers.
- **FR-03 (Asynchronous CSV Ingestion):** The system shall accept standard AWS and Azure billing CSV files up to 50 MB, validate headers synchronously, immediately return `HTTP 202 Accepted` with a batch `job_id`, process parsing/deduplication asynchronously via the dedicated worker, log import summaries in `ingestion_batches`, and expose row validation diagnostics in `ingestion_row_errors`.
- **FR-04 (Synthetic Dataset Ingestion):** The system must provide reproducible synthetic datasets simulating multi-team AWS and Azure spend, untagged resources, and shared costs for offline demonstration.
- **FR-05 (Live Cloud Integration - Planned):** The system shall define interfaces to connect to AWS Cost Explorer via IAM Role/Credentials and Azure Cost Management via Service Principal.
- **FR-06 (Shared-Cost Allocation & Tagging):** Costs must be attributable to one or more projects and teams based on cloud tags (`Project`, `Environment`, `CostCenter`) and priority-ranked user-defined allocation rules (including percentage-split shared allocations). Unallocated costs and partial remainders must be tracked explicitly.
- **FR-07 (Dashboard Analytics):** The web and desktop interfaces shall render:
  - Total expenditure over time (daily, weekly, monthly).
  - Breakdown by cloud provider, service, project, team, tag, and unallocated pool.
  - Actual spend vs. allocated budget.
  - Top cost drivers (highest dollar-value resources).
- **FR-08 (Anomaly Detection):** The backend shall detect cost anomalies using:
  - Rule-based triggers (e.g., spending increase > X% week-over-week).
  - Statistical deviation algorithms (rolling 14-day z-score > 2.5).
- **FR-09 (AI Advisory Recommendations):** The system shall provide contextual cost-saving recommendations with explanations, confidence levels, and mandatory human-in-the-loop disclaimers.
- **FR-10 (Multi-Channel Notifications):** Alerts must be delivered via in-app feeds, email (Azure Communication Services), and native Windows toast notifications.
- **FR-11 (Reporting & Export):** Users must be able to export filtered financial summaries in CSV (formula-injection sanitized) and PDF formats.
- **FR-12 (Security Audit Logging vs. Operational Telemetry):** All security, authentication, credential, governance, and export events must be appended to an immutable security audit log (`audit_logs`), strictly separated from technical worker/system error telemetry (`job_execution_logs` and structured server logs).

### 5.2 Non-Functional Requirements (NFR)

- **NFR-01 (Performance - Dashboards):** Monthly summary dashboards must load in under 3.0 seconds for datasets containing up to 250,000 cost records (design goal, subject to test verification).
- **NFR-02 (Performance - Ingestion):** Ingestion and normalization of a 50,000-line CSV file must complete in under 30 seconds (design goal, subject to test verification).
- **NFR-03 (API Responsiveness):** Standard query endpoints must respond with p95 latency under 1.0 second under normal university demo workloads.
- **NFR-04 (Security - Transport & Storage):** All network traffic must use HTTPS/TLS 1.3. Cloud credentials must be encrypted at rest using AES-GCM-256 or stored in Azure Key Vault.
- **NFR-05 (Availability Target):** The design targets 99.0% availability for university evaluation, with health check endpoints for App Service and Database monitoring.
- **NFR-06 (Portability & Code Cleanliness):** Backend components must follow clean architecture with decoupled service layers, enabling mock testing and local offline execution.
- **NFR-07 (Platform Support):** Desktop application must support Windows 10 (version 1903+) and Windows 11 on x64 architectures.

---

## 6. Data Classification & Security Architecture

### 6.1 Data Classification Taxonomy (Security Sensitivity & DP-900 Structure)

#### A. Security Sensitivity Classification
| Sensitivity Tier | Data Category | Data Structure (DP-900) | Example Elements | Storage Location | Protection Measures |
|---|---|---|---|---|---|
| **Highly Sensitive (Tier 1)** | Cloud Auth Credentials & Security Tokens | Structured / Secret Strings | Azure Client Secrets, AWS Keys, Password Reset & Refresh Token Hashes | Azure Key Vault / `refresh_tokens`, `password_reset_tokens`, `organization_invitations` | Never logged, SHA-256 hashed tokens, Key Vault or AES-GCM-256 fallback |
| **Confidential (Tier 2)** | Financial Audit Exports & Reports | Structured Tabular (CSV) / Unstructured (PDF) | Generated CSV/PDF audit reports, executive summaries | Azure Blob Storage | Short-lived signed SAS tokens (15-min expiry), CSV formula-sanitized, access-logged |
| **Sensitive (Tier 3)** | Cloud Billing & Allocations | Structured + Semi-Structured (`JSONB`) | Signed daily cost records (charges & credits), resource IDs, project splits, `tags_json` | `cost_records`, `cost_allocations` | Organization-scoped, indexed, PostgreSQL RLS-enforced |
| **Internal (Tier 4)** | Security & Financial Audit Logs | Structured + Semi-Structured (`JSONB`) | Login logs, IP addresses, budget/role changes, `details_json` | `audit_logs` table | Append-only, no update/delete API, actor-validated trigger, restricted to Org Owner |
| **Internal (Tier 4)** | Operational & Job Telemetry | Structured | Background sync status, batch row validation errors | `job_execution_logs`, `ingestion_batches`, `ingestion_row_errors` | Separated from security audit logs; `app_user` `SELECT` tenant-only (`NULL` global telemetry hidden); `UPDATE`/`DELETE` revoked; `job_execution_logs` accessible to **Owner/Admin** (matching `§10 /jobs/logs`; `ingestion_batches` & row errors accessible to Owner/Admin/Analyst) |
| **Internal (Tier 4)** | Org Metadata, Allocation Config & Power BI Tenant Map | Structured | Team/project names, rules, FX rates, `pbi_tenant_principals` | `teams`, `projects`, `allocation_rules`, `exchange_rates`, `pbi_tenant_principals` | Standard RBAC, PostgreSQL RLS-isolated (global FX rates read-only to orgs; `pbi_tenant_principals` `SELECT`-only to `app_user`, writes reserved strictly for `db_admin`) |
| **Internal / Confidential (Tier 5)** | Uploaded & Synthetic Billing CSV Files | Structured Tabular (CSV) | Uploaded AWS/Azure/generic billing CSVs, synthetic billing CSV fixtures | Azure Blob Storage | Private containers, SSE encrypted, TLS 1.3; raw cloud API JSON responses are **not** stored in Blob Storage in v1 (normalized strictly in-memory in transit) |

#### B. DP-900 Data Structure Mapping
- **Structured Data:** Strictly typed relational records stored across 23 normalized PostgreSQL tables (`organizations`, `users`, `teams`, `projects`, `cloud_accounts`, `cost_records` scalar columns, `cost_allocations`, `budgets`, `alerts`, `exchange_rates`, `audit_logs`, etc.) obeying schema constraints and composite foreign keys, as well as **uploaded/exported billing CSV files** (fixed-schema delimited tabular data validated against expected headers before persistence in Azure Blob Storage).
- **Semi-Structured Data:** Hierarchical key-value / JSON documents including PostgreSQL `JSONB` columns (`cost_records.tags_json` for variable multi-cloud resource tags, `audit_logs.details_json` for flexible action metadata), ephemeral AWS Cost Explorer & Azure Cost Management API JSON responses processed strictly in memory over TLS prior to PostgreSQL normalization (**never** stored raw in Azure Blob Storage), and Azure OpenAI structured JSON prompt/completion payloads.
- **Unstructured Data:** Generated **PDF** financial audit reports and narrative executive summaries persisted in **Azure Blob Storage** (tabular CSV files are classified under Structured Data above).

### 6.2 Authentication, Session Management & Password Security
- **Primary Password Hashing (v1 Standard):** Passwords are hashed exclusively using **`Argon2id`** (via `argon2-cffi`, configured to OWASP minimum parameters: 19 MiB memory cost, 2 iterations, 1 thread). Plaintext passwords are never stored or logged.
- **JWT Architecture & CSRF Mitigation:**
  - **Access Token:** Short-lived (15–30 minutes), containing `user_id`, active `organization_id`, and `role`. Signed with HMAC-SHA256 or RSA-256, passed via `Authorization: Bearer <token>` header (immune to ambient cookie CSRF).
  - **Refresh Token:** Long-lived (7 days), stored in the `refresh_tokens` database table with token family tracking, SHA-256 hash validation, and revoked status. For web clients using HTTP-only refresh cookies, cookies enforce `HttpOnly`, `Secure`, `SameSite=Strict`, plus custom header validation (`X-Requested-With`) on `/auth/refresh` to prevent CSRF.
  - **Token Rotation & Reuse Detection:** When a refresh token is exchanged, a new refresh token is issued and the old one is marked as used. If a previously used refresh token is presented, the entire token family is immediately revoked, protecting against token theft.
- **Logout & Revocation:** `POST /api/v1/auth/logout` explicitly marks the refresh token as revoked.
- **Brute Force Protection:** Login endpoints enforce rate limiting (e.g., maximum 5 failed attempts per 15 minutes per IP/email address) returning HTTP 429 Too Many Requests.
- **Password Reset & Account Recovery:** Managed via **`POST /api/v1/auth/password-reset/request`** and **`POST /api/v1/auth/password-reset/confirm`**, backed by the `password_reset_tokens` table using cryptographically secure single-use tokens with a 15-minute expiration, stored as SHA-256 hashes, delivered via email, and atomically revoking all active `refresh_tokens` for the user upon completion via `SECURITY DEFINER` database helper `fn_consume_password_reset_token(...)`.
- **Organization Invitations:** Managed via the `organization_invitations` table with single-use SHA-256 token hashes, role binding, and explicit 7-day expiration.

### 6.3 Authorization Enforcement & Cross-Tenant Isolation
- **Endpoint Header Classification & Pre-Org Exceptions:**
  1. **Public Endpoints (No JWT, No `X-Organization-Id`):** `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/refresh`, `POST /api/v1/auth/password-reset/request`, `POST /api/v1/auth/password-reset/confirm`, and `GET /api/v1/health`.
  2. **Authenticated Pre-Org / Global Endpoints (`Authorization: Bearer <token>` ONLY; `X-Organization-Id` NOT required):**
     - `GET /api/v1/auth/organizations` — lists all organizations where the authenticated JWT `user_id` holds an active row in `organization_memberships` (enabling the post-login organization selector before an active org header exists).
     - `POST /api/v1/organizations/invitations/accept` — accepts a single-use invite token; authenticates the JWT `user_id`, verifies token hash and invited user email match, and adds `organization_memberships` for the invite's `organization_id` inside the DB transaction.
     - `POST /api/v1/auth/logout` — revokes the user's active refresh token family for JWT `user_id`.
  3. **Organization-Scoped Authenticated Endpoints (JWT + `X-Organization-Id` Mandatory):** Every remaining authenticated API route enforces `X-Organization-Id`.
  4. **URL Path Organization ID vs. `X-Organization-Id` Consistency Rule:** For any endpoint containing an organization ID in the URL path (e.g., `/api/v1/organizations/{id}/members`, `/api/v1/organizations/{id}/members/{user_id}`, `/api/v1/organizations/{id}/invitations`, `/api/v1/organizations/{id}/invitations/{iid}`), the path `{id}` **MUST equal** the validated active `X-Organization-Id` header. On mismatch, the backend **immediately rejects the request with `HTTP 403 Forbidden`** and appends an immutable `audit_logs` record (`action = 'ORG_PATH_HEADER_MISMATCH'`, `organization_id = :validated_header_org_id`, `user_id = :jwt_user_id`, recording attempted path ID vs. active header ID).
- **Application-Established DB Tenant Context (PostgreSQL RLS & Trust-Boundary Clarification):** For every organization-scoped request (and every per-tenant worker chunk), FastAPI/SQLAlchemy executes a strict 4-step sequence:
  1. Verifies the JWT signature, `users.is_active = TRUE`, and active membership for `X-Organization-Id` in `organization_memberships` **before** establishing database tenant context, injecting the verified role into request state.
  2. Opens a database transaction (`async with session.begin():`) and executes `SELECT set_config('app.organization_id', :org_id, true);` (transaction-local `SET LOCAL app.organization_id`).
  3. **Connection Pool Safety:** Because `is_local => true` clears `app.organization_id` automatically on `COMMIT` or `ROLLBACK`, `asyncpg`/SQLAlchemy connection pools never bleed tenant context across requests, and queries executed with unset `app.organization_id` fail closed (`0` rows returned; writes rejected by RLS `WITH CHECK`).
  4. **Explicit Security Limitation of Custom GUCs:** `SET LOCAL app.organization_id` is an **application-established tenant context**, **not** an independently authenticated database identity. Because all web API and worker connections authenticate under one shared role (`app_user`), **custom GUC settings alone do not stop a compromised `app_user` session, leaked `app_user` DB credential, or stacked-SQL / arbitrary-SQL injection flaw from running `set_config('app.organization_id', '<other_org_id>', true)` and switching tenants.** Consequently, tenant isolation depends on a **combined defense-in-depth stack**: (a) mandatory JWT + `organization_memberships` authorization in FastAPI before opening tenant transactions, (b) strictly parameterized SQLAlchemy queries and `asyncpg` prepared-statement binary protocol (which rejects multi-statement queries natively), (c) least-privilege DB grants (`app_user` is `NOSUPERUSER NOBYPASSRLS` with zero DDL/trigger-disable/`audit_logs` mutation rights), and (d) explicit `WHERE organization_id = :active_org_id` filters plus `view_monthly_cost_summary` (`security_invoker = true`) and Power BI `current_user`-authenticated roles (`pbi_org_<slug>`). Stronger v2 hardening options are detailed in Section 8.4.
- **Resource Ownership Verification:** For all operations on specific resources (e.g., `PATCH /budgets/{id}`), the query validates both `id = :resource_id` AND `organization_id = :active_org_id`, backed by RLS. Cross-tenant manipulation returns HTTP 404/403.
- **Precise Scope & Unallocated Access Control (RBAC):**
  - `ORGANIZATION_OWNER`, `CLOUD_ADMINISTRATOR`, and `FINOPS_ANALYST` access `ORGANIZATION`, `TEAM`, and `PROJECT` scoped records and can inspect individual unallocated billing lines (`GET /costs/unallocated`) and execute manual remediation splits (`PUT /costs/{id}/allocations`).
  - `FINANCE_VIEWER` views read-only organization summaries, trend aggregations (including **aggregate Unallocated Spend totals**), project summaries, and exports (`/costs/summary`, `/costs/trends`, `/reports/export`), **but is denied** (`HTTP 403 Forbidden`) access to individual unallocated line inspection (`/costs/unallocated`) and manual allocations (`PUT /costs/{id}/allocations`).
  - `PROJECT_MANAGER` is strictly restricted to `scope = 'PROJECT'` records for explicitly assigned projects (`WHERE organization_id = :active_org_id AND scope = 'PROJECT' AND project_id IN (SELECT project_id FROM project_assignments WHERE user_id = :user_id AND organization_id = :active_org_id)`). Project Managers **never** see `ORGANIZATION`-wide or `TEAM`-wide alerts, budgets, unallocated spend, or AI recommendations where `project_id IS NULL`.
- **Automated Cross-Tenant, RLS Trust-Boundary, View Execution & Power BI Isolation Testing:** The planned test suite defines explicit negative and boundary-evaluation tests:
  1. User A in Org 1 attempts to query or modify resources belonging to Org 2 via API (asserts HTTP 404 or 403).
  2. A Project Manager attempts to access unassigned or org/team-wide alerts, budgets, or recommendations (asserts HTTP 403 or empty scope); a Finance Viewer calls `/costs/unallocated` (asserts HTTP 403).
  3. Direct SQL negative & trust-boundary tests using `app_user`: test expected table-category behaviors across missing both contexts, valid `app.user_id` without `app.organization_id` (pre-org discovery + global `exchange_rates` read only), valid `SET LOCAL app.organization_id`, cross-tenant read/write rejection, `app_user` write denial on `pbi_tenant_principals` (`SELECT`-only), and `SELECT` denial on `organization_id IS NULL` rows in `audit_logs` and `job_execution_logs`; plus a dedicated limitation-evaluation test confirming an arbitrary raw-SQL `set_config` on `app_user` would switch context, verifying upstream rejection of spoofed `X-Organization-Id` headers and multi-statement SQL injection rejection in `asyncpg`.
  4. Organization-specific Power BI database principal (`pbi_org_alpha`) queries all four `view_pbi_*` views (`WHERE organization_id = '<org_beta_uuid>'`, plus `SECURITY BARRIER` leaky-operator division-by-zero probes -> `0` rows, no error leak) and attempts `SELECT` on base tables and `view_monthly_cost_summary` (asserts `permission denied`).

### 6.4 Export Security & Credential Protection
- **CSV Formula Injection Mitigation:** All exported CSV cells are sanitized. Any field starting with `=`, `+`, `-`, `@`, `\t`, or `\r` is prepended with a single quote (`'`) to prevent formula execution in spreadsheet applications.
- **XSS Prevention & Content Security Policy:** The React/TypeScript frontend prohibits `dangerouslySetInnerHTML`, `eval()`, and direct unsafe HTML DOM manipulation. Any intentionally rendered rich text or markdown (such as formatted AI rationales) must pass through strict allowlist HTML sanitization (`DOMPurify`) prior to rendering, backed by restrictive `Content-Security-Policy` (CSP) HTTP response headers.
- **Cloud Credential Storage & Retrieval:**
  - **Production Mode:** The backend retrieves cloud credentials from Azure Key Vault using Managed Identity (`DefaultAzureCredential`). The database stores only the Key Vault secret URI (`auth_credentials_vault_ref`).
  - **Local Academic Demonstration Fallback:** If Azure Key Vault is not provisioned, credentials may be stored encrypted in `cloud_accounts.encrypted_credentials` using AES-GCM-256. The master encryption key is loaded from an environment variable (`CREDENTIAL_ENCRYPTION_KEY`) and is never written to source code, logs, or the database. Plaintext cloud credentials are never accepted or stored.

### 6.5 Threat Model (STRIDE Methodology)

| Threat Category | Potential Attack Vector | System Countermeasure & Planned Mitigation |
|---|---|---|
| **Spoofing** | Attacker impersonates a FinOps analyst or cloud admin. | `Argon2id` password hashing, short-lived JWTs (15–30 min), refresh token family rotation, single-use reset tokens, rate limiting on login. |
| **Tampering** | User attempts to alter billing records, spoof FX conversion math, or delete audit trails. | Trigger-validated FX snapshots (`trg_validate_cost_record_fx_snapshot`), database triggers and `REVOKE` permissions on `audit_logs`, `trg_validate_audit_log_actor`, and parameterized `asyncpg` queries preventing multi-statement SQL injection or `set_config` tampering. |
| **Repudiation** | An admin disconnects a cloud account and denies doing so. | Immutable security `audit_logs` capturing verified `user_id`, `action`, `ip_address`, `user_agent`, and `timestamp`. |
| **Information Disclosure** | Multi-tenant leak, PM viewing org-wide alerts, or Power BI cross-tenant query. | Verified JWT + `organization_memberships` gate prior to setting transaction-local `app.organization_id` (`app_user` `NOBYPASSRLS` + 23-table RLS matrix + `security_invoker = true` app views), pre-org header exemptions strictly scoped to JWT `user_id`, strict `scope = 'PROJECT'` guard for PMs, and org-scoped Power BI login roles (`pbi_org_<slug>`) bound to `SECURITY BARRIER` owner-rights views via `current_user`. |
| **Denial of Service** | Malicious upload of multi-gigabyte files to overwhelm memory. | File size capped at 50 MB at reverse proxy / FastAPI router; asynchronous background processing via HTTP 202; streaming chunk parser prevents memory exhaustion. |
| **Elevation of Privilege** | Project Manager attempts to invoke user invite or credential APIs. | FastAPI role dependency guards (`require_role(["ORGANIZATION_OWNER"])`). |

### 6.6 Security Implementation Checklist (`PLANNED` / `UNVERIFIED`)
> *Note: Implementation has not started. All items below represent `PLANNED` / `UNVERIFIED` Layer 2 requirements and MUST NOT be marked complete merely by generating SQL or source files—actual clean-DB execution and recorded test results are mandatory (Section 8.7).*
- [ ] No plaintext secrets or passwords in source control (enforced via `.env.example` and secret scanning).
- [ ] `Argon2id` password hashing active across registration, login, and password resets.
- [ ] CORS policies restricted to authorized web client origins and `SameSite=Strict` + custom header validation for refresh cookies.
- [ ] SQL Injection prevention via SQLAlchemy parameterized queries.
- [ ] Cross-Site Scripting (XSS) mitigated via React escaping, strict prohibition of `dangerouslySetInnerHTML`, `DOMPurify` sanitization for any rendered rich text, and restrictive CSP headers.
- [ ] Database firewall rules strictly scoped (no broad `0.0.0.0` / "Allow any Azure service" rule); limited to VNet/App Service outbound IPs and temporary reviewer `/32` IPs with TLS enforced.
- [ ] Dedicated least-privilege PostgreSQL roles configured (`db_admin` `NOSUPERUSER BYPASSRLS` strictly for DDL/views/`SECURITY DEFINER` helpers/PBI role mapping; `app_user` `NOSUPERUSER NOBYPASSRLS` with `UPDATE/DELETE` denied on `audit_logs` and `job_execution_logs`, `INSERT/UPDATE/DELETE` denied on `pbi_tenant_principals`, and command-specific RLS policies enabled & forced across all 23 tables; `view_monthly_cost_summary` set `security_invoker = true`; per-org `pbi_org_<slug>` roles restricted strictly to `view_pbi_*` views with zero base-table or app-view access).
- [ ] Consistent single password-reset endpoint pair (`POST /api/v1/auth/password-reset/request` and `POST /api/v1/auth/password-reset/confirm`) wired to atomic single-use `SECURITY DEFINER` token handling.
- [ ] Server-side file validation verifying MIME types and CSV structural headers before streaming CSV to Blob Storage and inserting crash-safe `PENDING` `ingestion_batches` queue rows.
- [ ] CSV export formula injection sanitization active on all report exports.
- [ ] Refresh token rotation and reuse revocation active in authentication service.
- [ ] Security HTTP response headers enforced (`Strict-Transport-Security` / HSTS, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and restrictive `Content-Security-Policy` / CSP across API and web responses) (`PLANNED` / `UNVERIFIED`).
- [ ] Automated GitHub Actions CI pipeline running static linting (`ruff`, `eslint`, `tsc`) and automated test suites on every push (`PLANNED` / `UNVERIFIED`).
- [ ] Automated cross-tenant API (including URL path `{id}` vs. `X-Organization-Id` mismatch `403` + `audit_logs`), `app_user` PostgreSQL RLS (including custom GUC trust-boundary verification), view execution (`view_monthly_cost_summary` + `view_pbi_*`), Project Manager scope, Finance Viewer granularity, and Power BI negative isolation test suites executed and passing (`PLANNED` / `UNVERIFIED`).

---

## 7. Cloud Integrations Specification

### 7.1 Azure Cost Management Integration (Planned Interface)
- **Protocol:** REST API over HTTPS.
- **Authentication:** Azure Entra ID (formerly Azure AD) Service Principal using OAuth 2.0 Client Credentials Grant.
- **Required Azure Roles:** `Cost Management Reader` scoped to the Target Subscription or Management Group.
- **Query Endpoint:** `POST https://management.azure.com/subscriptions/{subscriptionId}/providers/Microsoft.CostManagement/query?api-version=2023-11-01`
- **Data Granularity:** Daily aggregation grouped by `ResourceId`, `ResourceType`, `ResourceLocation`, `MeterId`, and `Tags`.
- **Handling Data Delays & Revisions:** Azure Cost Management records exhibit an ingestion lag of 8 to 24 hours and may revise preliminary estimates. The synchronization pipeline uses a 72-hour sliding window with canonical `line_identity_hash` + `content_hash` upserts to safely update revised billing records and recalculate allocations.
- **Status:** Planned design interface; not yet configured or tested.

### 7.2 AWS Cost Explorer Integration (Planned Interface)
- **Protocol:** AWS SDK for Python (`boto3`).
- **Authentication:** IAM Role with external ID (for cross-account assuming) or dedicated IAM User with least-privilege policy.
- **IAM Policy Required:**
  ```json
  {
    "Version": "2012-10-17",
    "Statement": [
      {
        "Effect": "Allow",
        "Action": [
          "ce:GetCostAndUsage",
          "ce:GetDimensionValues",
          "ce:GetTags"
        ],
        "Resource": "*"
      }
    ]
  }
  ```
- **Query Parameters:** Daily granularity, `UnblendedCost` metric, grouped by `DIMENSION (SERVICE)` and `DIMENSION (USAGE_TYPE)`.
- **Cost Minimization (`PLANNED` / `UNVERIFIED`):** AWS Cost Explorer charges per paginated API request (**rate UNVERIFIED — verify current official AWS Cost Explorer pricing for your payer account region prior to enabling live syncs**). The background collector batches live queries to once per 24 hours per account (or manual trigger) while `SYNTHETIC` and `CSV_ONLY` modes incur zero AWS API fees.
- **Status:** Planned design interface; not yet configured or tested.

### 7.3 Synthetic Dataset Ingestion & Fallback Engine
To guarantee a 100% reliable evaluation during academic grading without requiring live cloud accounts or spending real money:
- **Cloud Account Representation:** Synthetic datasets are attached to registered `cloud_accounts` configured with `provider IN ('AWS', 'AZURE')` and `connection_mode = 'SYNTHETIC'`.
- **Synthetic Generator:** A deterministic Python script that produces realistic 90-day AWS and Azure billing CSVs.
- **Simulated Real-World Behaviors:**
  - **Idle Resources:** An unattached Azure Premium SSD disk and an idle developer EC2 instance left running over the weekend (triggers idle alert and savings recommendation).
  - **Cost Spikes:** A runaway DynamoDB/Cosmos DB read/write capacity spike on Day 45 (triggers statistical anomaly detection).
  - **Budget Breaches:** A project team approaching 95% of its monthly budget by Day 20 (triggers budget threshold alert).
  - **Shared Infrastructure:** Shared NAT gateways and multi-tenant Kubernetes clusters tagged for percentage-split `cost_allocations` across multiple projects (including partial allocations leaving positive or negative unallocated remainders).
  - **Untagged Resources:** A pool of untagged virtual machines and storage accounts that leave residual unallocated costs (`cost_allocations` absent) to test tag compliance reporting.
  - **Credits, Refunds & Negative Adjustments:** Signed negative billing line items, including:
    1. An AWS Savings Plan / EDP credit (`-250.00 USD`, partially split `-125.00 USD` to two projects, leaving `-125.00 USD` unallocated credit residual).
    2. An Azure billing adjustment / refund (`-45.00 USD`, completely unallocated) to verify negative residuals, signed largest-remainder rounding, budget net-spend offset calculations, and Power BI negative unallocated row reconciliation.

### 7.4 Google Cloud Platform (Reserved for Future Use — Unsupported in v1)
- **v1 Exclusion:** Google Cloud Platform (GCP) is **explicitly unsupported in v1**. Database `CHECK` constraints (`cloud_accounts.provider` and `allocation_rules.match_provider`) permit only `'AWS'` and `'AZURE'` (plus `'ALL'` for rules) in v1.
- **Extensibility:** The backend ingestion layer defines an abstract `CloudProviderAdapter` interface so a future v2 `GCPCostAdapter` and schema migration adding `'GCP'` to allowed provider constraints can be introduced without redesigning the core billing or allocation tables.

---

## 8. Relational Database Design (Azure PostgreSQL Schema)

The database schema satisfies all university RDBMS criteria: 3NF normalization across organizational, security, allocation, and configuration entities, 23 interrelated tables, composite tenant foreign keys, check constraints, unique deduplication keys, database indexes, `SECURITY BARRIER` reporting views, stored functions, triggers, and atomic transaction controls.

### 8.1 3NF Normalization & Controlled Ledger Snapshots
The relational schema eliminates transitive dependencies across all organizational, billing, allocation, and governance entities:
1. **First Normal Form (1NF):** Every table possesses a primary key (`UUID` or `BIGSERIAL`). All columns store atomic scalar values (`tags_json` and `details_json` are strictly semi-structured JSONB payloads for variable cloud provider tags and audit metadata, while all relational queries and allocation rules operate on normalized attributes). There are no repeating groups.
2. **Second Normal Form (2NF):** All tables are in 1NF and every non-key attribute depends on the full primary/candidate key (e.g., `organization_memberships`, `project_assignments`, `allocation_rule_targets`, `cost_allocations`).
3. **Third Normal Form (3NF) & Redundancy Removal:**
   - Removed `cost_records.provider` (derived via `cloud_account_id -> cloud_accounts.provider`).
   - Removed `cost_allocations.allocated_currency` (derived via `cost_record_id -> cost_records.converted_currency`).
   - Removed `budgets.currency` and `ai_recommendations.currency` (derived via `organization_id -> organizations.default_currency`).
   - Project attribution lives strictly in `cost_allocations`, supporting 1:N shared-cost splits without duplicating line-item billing fields.
   - Derived aggregates (month-to-date project spend, unallocated residuals) are never stored in entity tables; they are computed dynamically via database views and `proc_evaluate_budgets`.
4. **Controlled Denormalization Exception (Point-in-Time Financial Snapshot in `cost_records`):**
   - `cost_records` retains `converted_cost_amount`, `converted_currency`, `exchange_rate`, `exchange_rate_date`, and `exchange_rate_source` alongside `exchange_rate_id` as an **explicitly documented controlled denormalization**. Because cloud billing ledgers require historical financial auditability and sub-second `SUM(converted_cost_amount)` reporting without runtime multiplication, snapshotting conversion outputs at ingestion ensures historical reports remain stable even if future organization currency policies evolve, and allows `content_hash` to verify exact financial ledger revisions. All other 22 tables strictly satisfy 3NF.

### 8.2 Entity-Relationship (ER) Overview
```
+--------------------+       1:N       +--------------------+       1:N       +--------------------+
|   organizations    |----------------<|       teams        |----------------<|      projects      |
+--------------------+                 +--------------------+                 +--------------------+
  | | | | |   |                          |                                      |        |        |
  | | | | |   +--> pbi_tenant_principals |                                      |        |        v
  | | | | +------> organization_         |                                      |        | +--------------------+
  | | | |          invitations           |                                      |        | |project_assignments |
  | | | +--------> allocation_rules -----+--> allocation_rule_targets --------->+        | +--------------------+
  | | +----------> exchange_rates        |                                      |        |          |
  | +--> users <---> organization_memberships (refresh_tokens,                  |        |          |
  |        |         password_reset_tokens)                                     |        |          |
  |        +-----------------------------------------------------------------------------+----------+
  |                                                                             |        |
  | 1:N                                  +--------------------------------------+--------+
  v                                      v                                      |
+--------------------+                 +--------------------+                   |
|    audit_logs      |                 |      budgets       |                   |
+--------------------+                 +--------------------+                   |
                                         |                                      v
+--------------------+       1:N       +--------------------+       1:N       +--------------------+
|   cloud_accounts   |----------------<|    cost_records    |----------------<|  cost_allocations  |
+--------------------+                 +--------------------+                 +--------------------+
  |                                      ^                                      |
  | 1:N                                  | 1:N                                  v
  +--> ingestion_batches ----------------+---> ingestion_row_errors           alerts / ai_recs
```

### 8.3 Detailed Table Specifications & Composite Consistency Constraints

To enforce cross-table organization consistency, parent tables implement composite unique keys on `(id, organization_id)`, and child tables enforce composite foreign keys matching both entity ID and `organization_id`.

#### 1. `organizations`
Primary multi-tenant anchor.
- `id`: UUID, PRIMARY KEY.
- `name`: VARCHAR(100), NOT NULL.
- `slug`: VARCHAR(100), UNIQUE, NOT NULL.
- `default_currency`: VARCHAR(3), NOT NULL DEFAULT 'INR' (Check: `LENGTH(default_currency) = 3`). *(Locked once budgets or cost records exist to preserve historical reporting consistency).*
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE (Enables soft-deactivation preserving financial records and `audit_logs`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- `updated_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 2. `users`
Global user credentials and authentication records.
- `id`: UUID, PRIMARY KEY.
- `email`: VARCHAR(255), UNIQUE, NOT NULL.
- `hashed_password`: VARCHAR(255), NOT NULL (`Argon2id` PHC string).
- `full_name`: VARCHAR(150), NOT NULL.
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 3. `refresh_tokens`
Tracks active sessions and enables refresh token rotation and reuse detection.
- `id`: UUID, PRIMARY KEY.
- `user_id`: UUID, NOT NULL, FK -> `users(id)` ON DELETE CASCADE.
- `token_hash`: VARCHAR(64), UNIQUE, NOT NULL.
- `token_family`: UUID, NOT NULL.
- `is_revoked`: BOOLEAN, NOT NULL DEFAULT FALSE.
- `expires_at`: TIMESTAMPTZ, NOT NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 4. `password_reset_tokens`
Supports single-use account recovery and password reset workflows.
- `id`: UUID, PRIMARY KEY.
- `user_id`: UUID, NOT NULL, FK -> `users(id)` ON DELETE CASCADE.
- `token_hash`: VARCHAR(64), UNIQUE, NOT NULL (SHA-256 hash of single-use secure token).
- `expires_at`: TIMESTAMPTZ, NOT NULL (15-minute expiration).
- `used_at`: TIMESTAMPTZ, NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 5. `organization_memberships`
Join table enabling multi-org membership and role scoping.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `user_id`: UUID, NOT NULL, FK -> `users(id)` ON DELETE CASCADE.
- `role`: VARCHAR(30), NOT NULL (Check: `role IN ('ORGANIZATION_OWNER', 'CLOUD_ADMINISTRATOR', 'FINOPS_ANALYST', 'PROJECT_MANAGER', 'FINANCE_VIEWER')`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraint:* `UNIQUE(organization_id, user_id)` (Referenced by `project_assignments`).

#### 6. `organization_invitations`
Tracks pending and historical member invitations issued by Organization Owners.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `invited_by_user_id`: UUID, NULL, FK -> `users(id)` ON DELETE SET NULL.
- `email`: VARCHAR(255), NOT NULL.
- `role`: VARCHAR(30), NOT NULL (Check: `role IN ('ORGANIZATION_OWNER', 'CLOUD_ADMINISTRATOR', 'FINOPS_ANALYST', 'PROJECT_MANAGER', 'FINANCE_VIEWER')`).
- `token_hash`: VARCHAR(64), UNIQUE, NOT NULL.
- `status`: VARCHAR(20), NOT NULL DEFAULT 'PENDING' (Check: `status IN ('PENDING', 'ACCEPTED', 'REVOKED', 'EXPIRED')`).
- `expires_at`: TIMESTAMPTZ, NOT NULL.
- `accepted_at`: TIMESTAMPTZ, NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Index:* `UNIQUE INDEX uq_pending_org_invite ON organization_invitations (organization_id, LOWER(email)) WHERE status = 'PENDING'`.

#### 7. `teams`
Organizational sub-units.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `name`: VARCHAR(100), NOT NULL.
- `cost_center_code`: VARCHAR(50), NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, name)`
  - `UNIQUE(id, organization_id)`

#### 8. `projects`
Specific initiatives under teams. Uses archival flag (`is_archived`) rather than hard deletion when historical cost allocations exist.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL.
- `team_id`: UUID, NOT NULL.
- `name`: VARCHAR(100), NOT NULL.
- `description`: TEXT, NULL.
- `is_archived`: BOOLEAN, NOT NULL DEFAULT FALSE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, name)`
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE RESTRICT`

#### 9. `project_assignments`
Assigns `PROJECT_MANAGER` members to specific projects for scoped visibility.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL.
- `project_id`: UUID, NOT NULL.
- `user_id`: UUID, NOT NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(project_id, user_id)`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE CASCADE`
  - `FOREIGN KEY (organization_id, user_id) REFERENCES organization_memberships(organization_id, user_id) ON DELETE CASCADE` (Guarantees user is a member of the same organization; cascading removal if membership is deleted)
- *Database Role Integrity Trigger:* `trg_validate_project_assignment_role` (`BEFORE INSERT OR UPDATE ON project_assignments`) checks `organization_memberships` to enforce that `role = 'PROJECT_MANAGER'`. A companion trigger on `organization_memberships` (`AFTER UPDATE OF role`) removes existing `project_assignments` if a member's role changes away from `PROJECT_MANAGER`.

#### 10. `cloud_accounts`
Registered AWS and Azure credentials, CSV import sources, and synthetic data containers. Accounts referenced by historical batches, cost records, or rules cannot be hard-deleted (`ON DELETE RESTRICT`); `DELETE /cloud-accounts/{id}` disconnects the account via `is_active = FALSE` and purges Key Vault / `encrypted_credentials`. Unused draft accounts with zero dependent records may be removed cleanly.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `provider`: VARCHAR(20), NOT NULL (Check: `provider IN ('AWS', 'AZURE')` — GCP is unsupported in v1). *(Immutable after creation).*
- `connection_mode`: VARCHAR(20), NOT NULL (Check: `connection_mode IN ('LIVE_API', 'CSV_ONLY', 'SYNTHETIC')`).
- `account_name`: VARCHAR(100), NOT NULL.
- `account_identifier`: VARCHAR(100), NOT NULL.
- `auth_credentials_vault_ref`: VARCHAR(255), NULL.
- `encrypted_credentials`: TEXT, NULL.
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE.
- `sync_status`: VARCHAR(30) DEFAULT 'IDLE' (Check: `sync_status IN ('IDLE', 'SYNCING', 'FAILED', 'SUCCESS')`).
- `last_synced_at`: TIMESTAMPTZ, NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, provider, account_identifier)`
  - `UNIQUE(id, organization_id)`

#### 11. `allocation_rules`
Priority-ranked matching criteria for attributing costs to projects (either direct 100% or shared percentage split). Rules referenced by historical `cost_allocations` cannot be hard-deleted (`ON DELETE RESTRICT` across `allocation_rule_targets -> cost_allocations`); `DELETE /allocation-rules/{id}` sets `is_active = FALSE` soft deactivation, while unused draft rules with zero allocations may be deleted cleanly.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `priority`: INTEGER NOT NULL DEFAULT 100.
- `rule_name`: VARCHAR(100), NOT NULL.
- `rule_type`: VARCHAR(20) NOT NULL DEFAULT 'DIRECT' (Check: `rule_type IN ('DIRECT', 'SHARED_SPLIT')`).
- `match_provider`: VARCHAR(20), NULL (Check: `match_provider IN ('AWS', 'AZURE', 'ALL')` — GCP unsupported in v1).
- `match_cloud_account_id`: UUID, NULL.
- `match_tag_key`: VARCHAR(50), NULL.
- `match_tag_value`: VARCHAR(100), NULL.
- `match_service_pattern`: VARCHAR(100), NULL.
- `match_resource_pattern`: VARCHAR(150), NULL.
- `is_active`: BOOLEAN NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (match_cloud_account_id, organization_id) REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT` *(PostgreSQL `MATCH SIMPLE` allows `match_cloud_account_id` to be NULL for org-wide rules while enforcing org consistency and blocking unsafe account cascades when populated).*

#### 12. `allocation_rule_targets`
Defines one or more target projects and split percentages for each allocation rule. Mutations lock the parent `allocation_rules` row with `SELECT ... FOR UPDATE`.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL.
- `allocation_rule_id`: UUID, NOT NULL.
- `project_id`: UUID, NOT NULL.
- `allocation_percentage`: NUMERIC(5, 2) NOT NULL (Check: `allocation_percentage > 0.00 AND allocation_percentage <= 100.00`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(allocation_rule_id, project_id)`
  - `UNIQUE(allocation_rule_id, project_id, organization_id)` (Enables composite FK validation in `cost_allocations`)
  - `FOREIGN KEY (allocation_rule_id, organization_id) REFERENCES allocation_rules(id, organization_id) ON DELETE CASCADE` *(Blocked automatically by `cost_allocations`'s `RESTRICT` FK if historical allocations reference this rule target).*
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
- *Validation Rule:* Under parent-row `SELECT ... FOR UPDATE` on `allocation_rules`, trigger `trg_validate_rule_targets_sum` enforces `SUM(allocation_percentage) <= 100.00` per `allocation_rule_id` (`DIRECT` rules require a single target with `100.00%`; `SHARED_SPLIT` rules allow multiple targets totaling up to `100.00%`, leaving any remainder unallocated).

#### 13. `exchange_rates`
Stores both global platform-wide rates (`organization_id IS NULL`) and organization-specific rate overrides (`organization_id IS NOT NULL`).
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NULL, FK -> `organizations(id)` ON DELETE CASCADE *(NULL designates global platform rates; non-NULL scopes custom rates strictly to one organization)*.
- `base_currency`: VARCHAR(3) NOT NULL (Check: `LENGTH(base_currency) = 3`).
- `target_currency`: VARCHAR(3) NOT NULL (Check: `LENGTH(target_currency) = 3`).
- `rate`: NUMERIC(12, 6) NOT NULL (Check: `rate > 0`).
- `effective_date`: DATE NOT NULL.
- `expires_at`: DATE NULL (Check: `expires_at IS NULL OR expires_at >= effective_date`; NULL indicates an open-ended rate, while setting `expires_at` retires stale overrides without violating `ON DELETE RESTRICT`).
- `source`: VARCHAR(50) NOT NULL (e.g., `'MANUAL_ORG_CONFIG'`, `'STATIC_PARITY'`, `'SYNTHETIC_DEMO_RATES'`).
- `source_priority`: INTEGER NOT NULL DEFAULT 100 (Check: `source_priority > 0`; lower value = higher precedence, e.g., `10` = manual org override, `50` = verified reference feed, `100` = static parity, `200` = synthetic demo).
- `is_synthetic`: BOOLEAN NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints & Partial Unique Indexes:*
  - `UNIQUE(id, base_currency, target_currency)` (Referenced by `cost_records.exchange_rate_id` composite FK guaranteeing currency-pair match)
  - `UNIQUE INDEX uq_fx_global_prio ON exchange_rates (base_currency, target_currency, effective_date, source_priority) WHERE organization_id IS NULL` (Prevents priority ties in global rates)
  - `UNIQUE INDEX uq_fx_org_prio ON exchange_rates (organization_id, base_currency, target_currency, effective_date, source_priority) WHERE organization_id IS NOT NULL` (Prevents priority ties within an organization)
  - `UNIQUE INDEX uq_fx_global_src ON exchange_rates (base_currency, target_currency, effective_date, source) WHERE organization_id IS NULL`
  - `UNIQUE INDEX uq_fx_org_src ON exchange_rates (organization_id, base_currency, target_currency, effective_date, source) WHERE organization_id IS NOT NULL`
- *Deterministic Lookup Precedence, Expiry & Contractual Override Policy:*
  - Queries filter strictly for active validity on `:billing_date`: `effective_date <= :billing_date AND (expires_at IS NULL OR expires_at >= :billing_date)`.
  - Lookups resolve **exactly one deterministic row** ordered by: `(organization_id IS NOT NULL) DESC` (active org override beats global), `effective_date DESC`, `source_priority ASC`, `created_at DESC, id DESC`.
  - **Contractual Org Override Precedence Policy:** An active, non-expired organization-specific rate intentionally supersedes newer global market/reference rates (modeling fixed enterprise contract/budget FX agreements). To prevent forgotten stale overrides from silently skewing months-later imports, the UI/API flags org overrides active > 90 days without an `expires_at`, and administrators expire superseded overrides via `PATCH /api/v1/exchange-rates/{id}` (`expires_at`), preserving `ON DELETE RESTRICT` historical ledger integrity while seamlessly falling back to active global rates for dates after `expires_at`.
  - **Referenced-Rate Immutability & Expiry Guard (`trg_protect_referenced_fx_rates`):** `BEFORE UPDATE OR DELETE` prevents modifying `base_currency`, `target_currency`, `rate`, `effective_date`, `source`, or `organization_id`—and blocks setting `expires_at < MAX(billing_date)` across existing `cost_records` referencing that `exchange_rate_id` unless those records are updated cleanly in an audited `POST /api/v1/billing/revalue-fx` transaction—preserving permanent point-in-time auditability.
  - **No Implicit Runtime Inversion:** To ensure `cost_records.exchange_rate_id` always validates against the exact `(original_currency, converted_currency)` currency pair via foreign key, runtime inversion across mismatched reverse-pair rows is prohibited; bidirectional pairs (e.g., `USD -> INR` and `INR -> USD`) are stored explicitly as directional entries in `exchange_rates`.

#### 14. `ingestion_batches`
Tracks asynchronous CSV uploads, synthetic imports, and live cloud sync jobs, acting simultaneously as the **durable PostgreSQL worker job queue**.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `cloud_account_id`: UUID, NULL.
- `source_type`: VARCHAR(30) NOT NULL (Check: `source_type IN ('CSV_UPLOAD', 'SYNTHETIC_DATASET', 'LIVE_API')`).
- `dedup_confidence`: VARCHAR(30) NOT NULL DEFAULT 'PROVIDER_ID_EXACT' (Check: `dedup_confidence IN ('PROVIDER_ID_EXACT', 'DIMENSION_AGGREGATED')`).
- `restatement_mode`: VARCHAR(30) NOT NULL DEFAULT 'PRESERVE_EXISTING' (Check: `restatement_mode IN ('PRESERVE_EXISTING', 'REPLACE_EXISTING_DIMENSIONS')`) *(Prevents separate partial `DIMENSION_AGGREGATED` CSV uploads from silently overwriting existing stored aggregates unless explicitly submitted as an authoritative full-day replacement).*
- `file_name`: VARCHAR(255), NULL.
- `blob_uri`: TEXT, NULL *(Azure Blob Storage URI written prior to queuing `PENDING` CSV/synthetic batches; `NULL` for in-memory `LIVE_API` syncs)*.
- `status`: VARCHAR(30) NOT NULL DEFAULT 'PENDING' (Check: `status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')`).
- `attempt_count`: INTEGER NOT NULL DEFAULT 0 (Check: `attempt_count >= 0`).
- `max_attempts`: INTEGER NOT NULL DEFAULT 3 (Check: `max_attempts >= 1`).
- `next_retry_at`: TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP.
- `started_at`: TIMESTAMPTZ, NULL.
- `heartbeat_at`: TIMESTAMPTZ, NULL *(Updated per processed chunk so crashed workers are detected cleanly)*.
- `total_rows`: INTEGER NOT NULL DEFAULT 0.
- `ingested_rows`: INTEGER NOT NULL DEFAULT 0.
- `revised_rows`: INTEGER NOT NULL DEFAULT 0.
- `duplicate_rows`: INTEGER NOT NULL DEFAULT 0.
- `conflict_skipped_rows`: INTEGER NOT NULL DEFAULT 0 *(Counts conflicting cross-batch `DIMENSION_AGGREGATED` lines safely skipped under `PRESERVE_EXISTING` and logged to `ingestion_row_errors`)*.
- `unallocated_rows`: INTEGER NOT NULL DEFAULT 0.
- `error_message`: TEXT, NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- `completed_at`: TIMESTAMPTZ, NULL.
- *Constraints & Indexes:*
  - `UNIQUE(id, organization_id)` (Referenced by `cost_records` and `ingestion_row_errors`)
  - `FOREIGN KEY (cloud_account_id, organization_id) REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT` *(Batches with historical cost records cannot be cascade-deleted; empty/failed batches with zero cost records may be removed).*
  - `UNIQUE INDEX uq_active_ingestion_per_account ON ingestion_batches (organization_id, cloud_account_id) WHERE status IN ('PENDING', 'PROCESSING') AND cloud_account_id IS NOT NULL` (Prevents concurrent overlapping imports on the same cloud account; automatically clears when a worker transitions an exhausted batch to `FAILED`).
  - `INDEX idx_ingestion_queue ON ingestion_batches (status, next_retry_at, created_at) WHERE status IN ('PENDING', 'PROCESSING')` (Supports `SELECT ... FOR UPDATE SKIP LOCKED` polling and stale heartbeat reaper queries).

#### 15. `ingestion_row_errors`
Stores line-level CSV validation errors exposed via `GET /api/v1/billing/jobs/{job_id}/errors`.
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `ingestion_batch_id`: UUID, NOT NULL.
- `row_number`: INTEGER, NOT NULL.
- `raw_snippet`: TEXT, NULL (Truncated diagnostic preview, sanitized of sensitive tokens).
- `error_message`: TEXT, NOT NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraint:* `FOREIGN KEY (ingestion_batch_id, organization_id) REFERENCES ingestion_batches(id, organization_id) ON DELETE CASCADE`.

#### 16. `cost_records`
Core normalized billing line items (raw/converted monetary amounts without embedded project attribution or redundant `provider`, supporting 1:N shared-cost splits via `cost_allocations`).
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE RESTRICT *(Financial billing history is preserved; organizations soft-deactivate via `is_active = FALSE`).*
- `cloud_account_id`: UUID, NOT NULL *(Uniquely determines `provider` via `cloud_accounts.provider` in strict 3NF).*
- `ingestion_batch_id`: UUID, NOT NULL.
- `billing_date`: DATE, NOT NULL.
- `provider_line_item_id`: VARCHAR(255), NULL.
- `service_name`: VARCHAR(100), NOT NULL.
- `resource_id`: VARCHAR(255), NOT NULL DEFAULT '__UNSPECIFIED_RESOURCE__' *(Normalized sentinel for account-level/untagged charges).*
- `resource_name`: VARCHAR(255), NULL.
- `region`: VARCHAR(50), NOT NULL DEFAULT 'GLOBAL' *(Normalized sentinel for cross-region/global services).*
- `sku_id`: VARCHAR(120), NULL.
- `meter_name`: VARCHAR(150), NULL.
- `usage_type`: VARCHAR(150), NULL.
- `charge_type`: VARCHAR(50), NULL.
- `pricing_unit`: VARCHAR(50), NULL.
- `usage_quantity`: NUMERIC(18, 6) NOT NULL DEFAULT 0.000000.
- `original_cost_amount`: NUMERIC(18, 4) NOT NULL *(Signed billing amount: positive for usage/fees/taxes; negative for credits, refunds, discounts, and billing adjustments).*
- `original_currency`: VARCHAR(3) NOT NULL.
- `converted_cost_amount`: NUMERIC(18, 4) NOT NULL *(Signed controlled point-in-time ledger snapshot `ROUND(original_cost_amount * exchange_rate, 4)`: positive for charges, negative for credits/refunds).*
- `converted_currency`: VARCHAR(3) NOT NULL.
- `exchange_rate_id`: UUID, NOT NULL.
- `exchange_rate`: NUMERIC(12, 6) NOT NULL DEFAULT 1.000000 (Check: `exchange_rate > 0`).
- `exchange_rate_date`: DATE NOT NULL.
- `exchange_rate_source`: VARCHAR(50) NOT NULL DEFAULT 'STATIC_PARITY'.
- `tags_json`: JSONB, NULL *(Semi-structured tag metadata).*
- `line_identity_hash`: VARCHAR(64), NOT NULL (Canonical billing-line identity).
- `content_hash`: VARCHAR(64), NOT NULL (Expanded checksum across financial, FX, dimension, and tag fields).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- `updated_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints & Validation Triggers:*
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (ingestion_batch_id, organization_id) REFERENCES ingestion_batches(id, organization_id) ON DELETE RESTRICT` *(Prevents batch deletion from wiping historical billing records; controlled batch rollbacks purge records explicitly in an audited transaction).*
  - `FOREIGN KEY (cloud_account_id, organization_id) REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT` *(Prevents cloud account deletion from wiping financial history; accounts disconnect via `is_active = FALSE`).*
  - `FOREIGN KEY (exchange_rate_id, original_currency, converted_currency) REFERENCES exchange_rates(id, base_currency, target_currency) ON DELETE RESTRICT` *(Enforces exact currency-pair provenance).*
  - `UNIQUE(organization_id, cloud_account_id, billing_date, line_identity_hash)` (Strict billing-line deduplication & revision upsert key)
  - *Database Trigger (`trg_validate_cost_record_fx_snapshot`):* `BEFORE INSERT OR UPDATE` enforces full FX snapshot consistency and point-in-time financial integrity by validating against the referenced `exchange_rates` (`er`) and `organizations` (`o`) rows:
    1. **Permitted FX Ownership:** `(er.organization_id IS NULL OR er.organization_id = NEW.organization_id)` (permits global rates or this tenant's overrides; blocks cross-tenant rates).
    2. **Currency Pair & Reporting Currency:** `NEW.converted_currency = o.default_currency`, aligned with the composite FK matching `(er.id, er.base_currency, er.target_currency)`.
    3. **Exact Snapshot Value Equality:** `NEW.exchange_rate = er.rate`, `NEW.exchange_rate_date = er.effective_date`, and `NEW.exchange_rate_source = er.source`.
    4. **Effective Date & Expiry Validity:** `er.effective_date <= NEW.billing_date AND (er.expires_at IS NULL OR er.expires_at >= NEW.billing_date)`.
    5. **Converted Amount Arithmetic & Rounding:** `NEW.converted_cost_amount = ROUND(NEW.original_cost_amount * NEW.exchange_rate, 4)` (exact signed 4-decimal rounding consistency).
    6. **Point-in-Time Auditability & Revaluation:** Combined with `trg_protect_referenced_fx_rates` on `exchange_rates`, ingested snapshots stay permanently auditable while controlled FX corrections via `POST /api/v1/billing/revalue-fx` atomically update `exchange_rate_id`, snapshot fields, `converted_cost_amount`, `content_hash`, and dependent `cost_allocations` within a locked transaction (`ORDER BY id ASC FOR UPDATE`).
- *Performance Indexes:*
  - `idx_cost_org_date ON cost_records (organization_id, billing_date)`
  - `idx_cost_service ON cost_records (organization_id, service_name)`

#### 17. `cost_allocations`
Associates each `cost_record` with zero, one, or multiple projects (supporting shared-cost splits, rounding reconciliation, and partial allocations). Reporting currency is strictly derived via `cost_records.converted_currency` (3NF compliant).
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE RESTRICT.
- `cost_record_id`: BIGINT, NOT NULL.
- `project_id`: UUID, NOT NULL.
- `allocation_rule_id`: UUID, NULL.
- `allocation_percentage`: NUMERIC(5, 2) NOT NULL (Check: `allocation_percentage > 0.00 AND allocation_percentage <= 100.00`).
- `allocated_converted_amount`: NUMERIC(18, 4) NOT NULL *(Signed share matching parent `cost_records.converted_cost_amount` sign, or `0.0000` for zero/rounded sub-cent splits).*
- `allocation_method`: VARCHAR(30) NOT NULL (Check: `allocation_method IN ('TAG_DIRECT', 'RULE_DIRECT', 'RULE_SHARED_SPLIT', 'MANUAL')`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints & Indexes:*
  - `UNIQUE(cost_record_id, project_id)`
  - `CHECK ((allocation_method IN ('RULE_DIRECT', 'RULE_SHARED_SPLIT') AND allocation_rule_id IS NOT NULL) OR (allocation_method IN ('TAG_DIRECT', 'MANUAL') AND allocation_rule_id IS NULL))` (Prevents manual/tag splits from claiming invalid rules, and requires rule provenance for rule-driven splits)
  - `FOREIGN KEY (cost_record_id, organization_id) REFERENCES cost_records(id, organization_id) ON DELETE CASCADE`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT` *(Protects financial allocation history across all PostgreSQL versions; projects soft-archive via `is_archived = TRUE`).*
  - `FOREIGN KEY (allocation_rule_id, project_id, organization_id) REFERENCES allocation_rule_targets(allocation_rule_id, project_id, organization_id) ON DELETE RESTRICT` *(PostgreSQL `MATCH SIMPLE` skips check when `allocation_rule_id IS NULL` for `MANUAL`/`TAG_DIRECT`, and enforces that any referenced rule explicitly targets that exact project in that organization).*
  - `idx_alloc_org_proj ON cost_allocations (organization_id, project_id, cost_record_id)`
- *Concurrency Locking, Sign-Aware Rounding & Revision Guarantees:*
  - **Parent-Row Locking & Sign-Aware Sum Validation (`SELECT ... FOR UPDATE`):** All automated and manual allocation transactions lock the parent `cost_records` rows (`ORDER BY id ASC FOR UPDATE`) before computing, inserting, or updating `cost_allocations`. Trigger `trg_validate_cost_allocations_sum` additionally acquires `FOR UPDATE` on parent `cost_records` as defense-in-depth and enforces `SUM(allocation_percentage) <= 100.00` plus signed bounding invariants:
    - When `cr.converted_cost_amount >= 0`: `MIN(allocated_converted_amount) >= 0.0000` AND `SUM(allocated_converted_amount) <= cr.converted_cost_amount`.
    - When `cr.converted_cost_amount < 0`: `MAX(allocated_converted_amount) <= 0.0000` AND `SUM(allocated_converted_amount) >= cr.converted_cost_amount` *(preventing reversed-sign splits or allocating a larger credit magnitude than the parent record)*.
  - **Sign-Aware Executable PostgreSQL Largest-Remainder Rounding:** When splitting signed `converted_cost_amount` across $N$ targets, each target initially receives PostgreSQL 4-decimal truncation toward zero: `TRUNC((converted_cost_amount * allocation_percentage) / 100.0, 4)` (e.g., `TRUNC(-33.333333, 4) = -33.3333`). The signed remainder `ROUND((converted_cost_amount * SUM(allocation_percentage)) / 100.0, 4) - SUM(initial_amounts)` (`+0.0001` steps for positive charges; `-0.0001` steps for negative credits) is distributed to targets with the largest absolute fractional remainders (tie-breaking deterministically by lowest `project_id` UUID).
  - **Atomic Billing & FX Revision Recalculation:** When a live API revision or FX revaluation batch updates `cost_records.converted_cost_amount` under `FOR UPDATE`, automated allocations (`TAG_DIRECT`, `RULE_*`) recalculate atomically in the same transaction, while `MANUAL` allocations retain their configured `allocation_percentage` and recompute `allocated_converted_amount` via sign-aware largest-remainder rounding.
  - **Unallocated Portion (Signed Residuals):** Any cost record with `0` rows in `cost_allocations`, or where `SUM(allocated_converted_amount) <> converted_cost_amount`, dynamically exposes its signed remainder `(converted_cost_amount - COALESCE(SUM(allocated_converted_amount), 0.0000))` as **Unallocated Spend** (positive for unallocated charges; negative for unallocated or partially allocated credits/refunds).

#### 18. `budgets`
Spending limits configured strictly for one scope: Organization, Team, or Project. Reporting currency is derived from `organizations.default_currency` (3NF compliant).
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `scope`: VARCHAR(20) NOT NULL (Check: `scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')`).
- `team_id`: UUID, NULL.
- `project_id`: UUID, NULL.
- `name`: VARCHAR(100), NOT NULL.
- `amount`: NUMERIC(14, 2) NOT NULL (Check: `amount > 0`).
- `period`: VARCHAR(20) NOT NULL DEFAULT 'MONTHLY' (Check: `period IN ('MONTHLY', 'QUARTERLY')`).
- `alert_threshold_percent`: INTEGER NOT NULL DEFAULT 80 (Check: `alert_threshold_percent BETWEEN 1 AND 200`).
- `revision`: INTEGER NOT NULL DEFAULT 1 (Incremented on budget amount or threshold modifications).
- `is_active`: BOOLEAN NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, name)`
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE CASCADE`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE CASCADE`
  - `CHECK ((scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL))`

#### 19. `alerts`
Generated alerts for anomalies, overruns, and system events, strictly scoped and validated for RBAC enforcement.
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `scope`: VARCHAR(20) NOT NULL DEFAULT 'ORGANIZATION' (Check: `scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')`).
- `budget_id`: UUID, NULL.
- `team_id`: UUID, NULL.
- `project_id`: UUID, NULL (Mandatory when `scope = 'PROJECT'`; NULL for `ORGANIZATION` and `TEAM` alerts).
- `period_start_date`: DATE NOT NULL.
- `severity`: VARCHAR(20) NOT NULL (Check: `severity IN ('INFO', 'WARNING', 'CRITICAL')`).
- `alert_type`: VARCHAR(50) NOT NULL (Check: `alert_type IN ('BUDGET_THRESHOLD', 'ANOMALY_SPIKE', 'IDLE_RESOURCE', 'CLOUD_DISCONNECTED')`).
- `threshold_percent_triggered`: INTEGER NULL.
- `idempotency_key`: VARCHAR(150) NULL.
- `title`: VARCHAR(200), NOT NULL.
- `message`: TEXT, NOT NULL.
- `is_acknowledged`: BOOLEAN NOT NULL DEFAULT FALSE.
- `acknowledged_by`: UUID, NULL, FK -> `users(id)` ON DELETE RESTRICT *(Users soft-deactivate via `is_active = FALSE` and depart orgs via `organization_memberships` deletion, preserving governance attribution and consistency with the acknowledgement `CHECK` constraint).*
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints, Triggers & Indexes:*
  - `CHECK ((is_acknowledged = FALSE AND acknowledged_by IS NULL) OR (is_acknowledged = TRUE AND acknowledged_by IS NOT NULL))` (Prevents contradictory acknowledgement states)
  - `CHECK ((scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL))`
  - `CHECK ((alert_type = 'BUDGET_THRESHOLD' AND budget_id IS NOT NULL) OR (alert_type <> 'BUDGET_THRESHOLD' AND budget_id IS NULL))`
  - `FOREIGN KEY (budget_id, organization_id) REFERENCES budgets(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
  - *Trigger `trg_validate_alert_budget_consistency` (`BEFORE INSERT OR UPDATE`):* When `budget_id IS NOT NULL`, verifies that the referenced budget row has matching `scope`, `team_id`, and `project_id`. Budgets referenced by historical alerts cannot mutate `scope`, `team_id`, or `project_id`.
  - *Trigger `trg_validate_alert_acknowledger_membership` (`BEFORE INSERT OR UPDATE`):* Executes the membership and role check **only when** `(TG_OP = 'INSERT' AND (NEW.is_acknowledged = TRUE OR NEW.acknowledged_by IS NOT NULL)) OR (TG_OP = 'UPDATE' AND (NEW.acknowledged_by IS DISTINCT FROM OLD.acknowledged_by OR (NEW.is_acknowledged = TRUE AND OLD.is_acknowledged = FALSE)))`. When triggered, verifies `NEW.acknowledged_by` holds an active `organization_memberships` record in `NEW.organization_id` with role `IN ('ORGANIZATION_OWNER', 'CLOUD_ADMINISTRATOR', 'FINOPS_ANALYST')`. Unrelated updates to already-acknowledged alerts (`is_acknowledged` stays `TRUE`, `acknowledged_by` unchanged) succeed even if the historical acknowledger has since left the organization.
  - `UNIQUE INDEX uq_alerts_idempotency ON alerts (organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL` (Guarantees alert deduplication even after acknowledgement)
  - `idx_alerts_budget_period ON alerts (organization_id, budget_id, period_start_date, severity)`
  - `idx_alerts_scope_proj ON alerts (organization_id, scope, project_id)`

#### 20. `ai_recommendations`
Auditable cost optimization recommendations, strictly scoped for RBAC enforcement. Currency is derived from `organizations.default_currency` (3NF compliant).
- `id`: UUID, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `scope`: VARCHAR(20) NOT NULL DEFAULT 'ORGANIZATION' (Check: `scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')`).
- `team_id`: UUID, NULL.
- `project_id`: UUID, NULL.
- `recommendation_type`: VARCHAR(50) NOT NULL.
- `title`: VARCHAR(200), NOT NULL.
- `description`: TEXT, NOT NULL.
- `estimated_monthly_savings`: NUMERIC(14, 2) NOT NULL DEFAULT 0.00.
- `confidence_score`: NUMERIC(3, 2) NOT NULL (Check: `confidence_score BETWEEN 0.00 AND 1.00`).
- `rationale`: TEXT, NOT NULL.
- `analysis_window_days`: INTEGER NOT NULL DEFAULT 30.
- `is_advisory_only`: BOOLEAN NOT NULL DEFAULT TRUE (Check: `is_advisory_only = TRUE`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints & Indexes:*
  - `CHECK ((scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL))`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
  - `idx_ai_recs_scope_proj ON ai_recommendations (organization_id, scope, project_id)`

#### 21. `audit_logs`
Immutable security and governance trail (Internal Tier 4), strictly separated from technical worker telemetry:
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NULL, FK -> `organizations(id)` ON DELETE RESTRICT.
- `user_id`: UUID, NULL, FK -> `users(id)` ON DELETE SET NULL.
- `action`: VARCHAR(100), NOT NULL (`USER_LOGIN`, `CREDENTIAL_CREATE`, `BUDGET_UPDATE`, `ROLE_CHANGE`, `FX_REVALUATION`, `EXPORT_REPORT`).
- `resource_type`: VARCHAR(50), NOT NULL.
- `resource_id`: VARCHAR(100), NULL.
- `ip_address`: VARCHAR(45), NULL.
- `user_agent`: VARCHAR(255), NULL.
- `details_json`: JSONB, NULL *(Semi-structured governance metadata).*
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Trigger `trg_validate_audit_log_actor` (`BEFORE INSERT`):* Whenever `NEW.organization_id IS NOT NULL AND NEW.user_id IS NOT NULL`, verifies that `(NEW.user_id, NEW.organization_id)` exists in `organization_memberships`, rejecting cross-tenant or non-member actor spoofing. System/worker/anonymous events (`NEW.user_id IS NULL`) and global/pre-org events (`NEW.organization_id IS NULL`) are permitted without membership checks, and `ON DELETE SET NULL` cleanly preserves historical logs if an orphaned user row is later cleared.

#### 22. `job_execution_logs`
Operational and scheduler telemetry, strictly separated from security audit trails (`app_user` holds `SELECT, INSERT` ONLY; `UPDATE`, `DELETE`, and `TRUNCATE` are revoked—workers emit completed run telemetry in `try ... finally:`, optionally using a `db_admin`-owned `SECURITY DEFINER` finalizer `fn_finish_job_execution_log(...)` if live `STARTED` transitions are tracked):
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `job_name`: VARCHAR(100), NOT NULL.
- `status`: VARCHAR(20), NOT NULL (Check: `status IN ('STARTED', 'SUCCEEDED', 'FAILED', 'SKIPPED_LOCKED')`).
- `started_at`: TIMESTAMPTZ, NOT NULL.
- `finished_at`: TIMESTAMPTZ, NULL.
- `duration_ms`: INTEGER, NULL.
- `error_summary`: TEXT, NULL *(Sanitized operational error summary; full redacted traces go to container stderr logs)*.

#### 23. `pbi_tenant_principals`
Maps each organization-scoped Power BI PostgreSQL login role (`pbi_org_<slug>`) strictly 1:1 to a single organization for database-enforced Power BI tenant isolation. Mapping creation, modification, rotation, and revocation are reserved exclusively for **`db_admin`**; `app_user` receives active-org `SELECT`-only access, and Power BI login roles (`pbi_org_<slug>`) receive zero direct table access.
- `db_role_name`: VARCHAR(63), PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, UNIQUE, FK -> `organizations(id)` ON DELETE CASCADE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

---

### 8.4 Database-Enforced Tenant Isolation (RLS), Security Model & Audit Log Immutability

#### 1. PostgreSQL Role Hierarchy & Privileges (`db_admin` vs. `app_user` vs. `pbi_org_<slug>`)
To prevent ordinary application sessions, compromised API paths, and Power BI connections from bypassing tenant isolation or altering audit trails:
- **`db_admin` (`NOSUPERUSER BYPASSRLS`, Migration & View Owner Only):** Privileged administrative/DDL role owning all 23 tables, indexes, triggers, `SECURITY DEFINER` helpers, RLS policies, and views. Held as **`NOSUPERUSER BYPASSRLS`** (never superuser, never assigned to FastAPI HTTP pools, background workers, or Power BI clients). Why `BYPASSRLS` exists strictly on `db_admin`: because base tables enable `FORCE ROW LEVEL SECURITY` (which enforces RLS even on table owners lacking `BYPASSRLS`), `db_admin` requires `BYPASSRLS` specifically to run schema migrations, execute narrow `SECURITY DEFINER` auth/worker-claim routines, and allow owner-privileges evaluation of the four `view_pbi_*` Power BI reporting views (which in turn enforce `ptp.db_role_name = current_user`).
- **`app_user` (`NOSUPERUSER NOBYPASSRLS`, Runtime API & Worker Pool Role):** Least-privilege role utilized by FastAPI/SQLAlchemy (`asyncpg`) and the background worker. Has zero DDL rights, cannot create/alter triggers or functions, is denied direct access to `password_reset_tokens` except via `SECURITY DEFINER` helpers, is restricted to active-org `SELECT` ONLY on `pbi_tenant_principals`, and is granted `SELECT, INSERT` ONLY on `audit_logs` and `job_execution_logs` with `UPDATE`, `DELETE`, and `TRUNCATE` explicitly revoked:
  ```sql
  REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs, job_execution_logs FROM app_user;
  GRANT SELECT, INSERT ON audit_logs, job_execution_logs TO app_user;

  REVOKE INSERT, UPDATE, DELETE, TRUNCATE ON pbi_tenant_principals FROM app_user;
  GRANT SELECT ON pbi_tenant_principals TO app_user;
  ```
- **`pbi_viewer_group` (`NOLOGIN`) & per-organization `pbi_org_<slug>` (`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS INHERIT`, `NO` cross-role grant):** Power BI reporting roles. Each organization maps 1:1 (`db_role_name PRIMARY KEY`, `organization_id UNIQUE`) in `pbi_tenant_principals` to its dedicated login credential (`pbi_org_<slug>`), granted membership solely in `pbi_viewer_group` (`GRANT pbi_viewer_group TO pbi_org_<slug>`) which holds `SELECT` **exclusively on the four `view_pbi_*` reporting views**. All direct schema privileges on `PUBLIC`, all 23 base tables (`cost_records`, `cost_allocations`, `budgets`, `pbi_tenant_principals`, `users`, `refresh_tokens`, `password_reset_tokens`, `organization_invitations`, `cloud_accounts`, `audit_logs`, etc.), and `view_monthly_cost_summary` are explicitly revoked. `pbi_org_<slug>` cannot `SET ROLE` to `app_user` or any sibling `pbi_org_<other>` role (Section 14.2 defines full provisioning, rotation, and revocation controls).

#### 2. PostgreSQL RLS Trust-Boundary Clarification, Limitations & Future Hardening
> [!IMPORTANT]
> **`SET LOCAL app.organization_id` Is Application-Established Context, NOT an Authenticated DB Identity:**
> All HTTP and background worker connections share the single PostgreSQL login `app_user`. Custom GUC settings (`SELECT set_config('app.organization_id', :org_id, true);` / `SET LOCAL app.organization_id`) are **self-asserted variables established by application code**, NOT cryptographically authenticated tenant identities verified independently by PostgreSQL.

1. **Mandatory Verification Prerequisite:** Before entering any tenant DB transaction, FastAPI MUST validate the signed JWT, verify `users.is_active = TRUE`, and query `organization_memberships` proving active membership for `X-Organization-Id`. Only after authorization succeeds does SQLAlchemy execute `SELECT set_config('app.organization_id', :org_id, true);` (transaction-local so `asyncpg` pool return on `COMMIT`/`ROLLBACK` leaves zero lingering tenant context).
2. **Core Limitation of Custom-GUC RLS:** If the `app_user` PostgreSQL password leaks, if an attacker gains arbitrary SQL execution (or RCE inside the backend container), or if an endpoint allows unparameterized multi-statement SQL injection, the caller holding that `app_user` session can execute `SET LOCAL app.organization_id = '<target_org_uuid>'` and switch tenants inside PostgreSQL. Custom GUC RLS therefore **must never be claimed as standalone protection against DB credential compromise or arbitrary SQL execution**.
3. **Why It Still Adds Real Defense-in-Depth Alongside Compensating Controls:**
   - **Catches Application/ORM Bugs:** Fail-closed RLS (`NULLIF(current_setting('app.organization_id', true), '')::uuid`) returns `0` rows on ordinary tenant-owned tables when `app.organization_id` is unset (while preserving intentional `app.user_id` pre-org discovery and read-only global `exchange_rates`) and blocks accidental ORM joins or missing `WHERE organization_id = :active_org_id` filters before data ever leaves PostgreSQL.
   - **Parameterized SQL & Protocol Guard:** All application queries use SQLAlchemy bind parameters strictly (zero string interpolation), and `asyncpg` executes prepared binary statements that disallow multiple stacked SQL statements per query call—preventing user input from injecting `set_config(...)`.
   - **Least-Privilege DB & Backend RBAC:** `app_user` (`NOBYPASSRLS`) cannot disable RLS, alter policies, or impersonate `pbi_org_<slug>`, while FastAPI role dependencies enforce tenant & object permissions before SQL execution.
4. **Stronger Future Hardening Path (v2 / Enterprise):**
   - **HMAC-Signed Context Helper:** Replace raw GUC writes with a `db_admin`-owned `SECURITY DEFINER` function `fn_bind_signed_tenant(org_id UUID, exp BIGINT, hmac_sig BYTEA)` verifying an HMAC secret stored in an unprivileged-unreadable schema/extension before setting a session-private GUC (`custom_prefix`), OR
   - **Authenticated Per-Tenant DB Identities:** Authenticate each tenant connection pool with a distinct PostgreSQL role or Azure Entra ID identity (mirroring how Power BI `pbi_org_<slug>` uses unspoofable `current_user`) or isolate tenants via schema/database-per-tenant sharding.

#### 3. Complete 23-Table RLS & Access Control Coverage Matrix
Blanket applying `organization_id = app.organization_id` to authentication, global identity, and hybrid tables would break login, registration, password reset, invite acceptance, and shared FX rates. Every table in the 23-table schema is governed explicitly below:

| # | Table | Scope Category | RLS (`ENABLE` + `FORCE`) | Permitted Roles (`SELECT` / Write) | How Context Is Established & Enforced | Special `SECURITY DEFINER` Helpers (`db_admin` Owned) |
|---|---|---|---|---|---|---|
| 1 | `organizations` | Org Anchor (Pre-Org Discovery + Active Org) | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (`SELECT`/`UPDATE`); `pbi_*`: **None** | Active org `id = app.organization_id` OR pre-org member discovery via `organization_memberships.user_id = app.user_id`; creation restricted | `fn_register_user_and_org(...)` creates org + owner membership atomically |
| 2 | `users` | Global Identity / Directory | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (`SELECT` self/org members, `UPDATE` self); `pbi_*`: **None** | `id = app.user_id` OR co-member inside `app.organization_id`; blocks global email enumeration by `app_user` | `fn_auth_lookup_user_by_email(...)` (`login` and `/password-reset/request` lookup) |
| 3 | `refresh_tokens` | User-Scoped Auth Session | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (strictly own `user_id = app.user_id`); `pbi_*`: **None** | `SET LOCAL app.user_id` for authenticated logout/revocation; no `organization_id` dependency | `fn_rotate_refresh_token(p_token_hash)` (pre-JWT `/auth/refresh` rotation & reuse revocation) |
| 4 | `password_reset_tokens` | Auth Recovery Secret Tokens | Yes (`ENABLE` + `FORCE`, **Default Deny**) | `db_admin` / helpers only (`app_user` direct policy `USING (false)`); `pbi_*`: **None** | Direct `app_user` table reads/writes denied (`USING (false)`); zero cross-user token visibility | `fn_create_password_reset_token(...)` & `fn_consume_password_reset_token(...)` |
| 5 | `organization_memberships` | Multi-Org User Role Bridge | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (`SELECT` dual scope; writes org-scoped); `pbi_*`: **None** | `SELECT`: `organization_id = app.organization_id OR user_id = app.user_id` (`/auth/organizations`); writes strictly `app.organization_id` | `fn_register_user_and_org(...)`, `fn_accept_org_invitation(...)` |
| 6 | `organization_invitations` | Org-Managed + Pre-Org Token Accept | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (org-scoped management); `pbi_*`: **None** | Owner CRUD strictly via `SET LOCAL app.organization_id`; pre-org token accept validates JWT `user_id` email match | `fn_accept_org_invitation(p_token_hash, p_jwt_user_id)` |
| 7 | `teams` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 8 | `projects` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 9 | `project_assignments` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` + `PROJECT_MANAGER` role trigger | None |
| 10 | `cloud_accounts` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 11 | `allocation_rules` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 12 | `allocation_rule_targets` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` + parent rule `FOR UPDATE` | None |
| 13 | `exchange_rates` | Mixed Global (`NULL`) + Tenant Overrides | Yes (`ENABLE` + `FORCE`) | `db_admin` (all); `app_user` (`SELECT` global+org; write org only); `pbi_*`: **None** | `SELECT`: `organization_id IS NULL OR organization_id = app.organization_id`; writes require non-NULL matching org | None (`db_admin` seeds global platform rates) |
| 14 | `ingestion_batches` | Tenant-Scoped + Worker Queue | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | API/tenant updates via `SET LOCAL app.organization_id` | `fn_claim_next_ingestion_batch(p_stale_interval)` + `fn_reap_stale_ingestion_batches(...)` (`SKIP LOCKED` across tenants) |
| 15 | `ingestion_row_errors` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 16 | `cost_records` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (plus `view_pbi_*` owner reads); `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None (`view_pbi_*` uses `db_admin` owner rights + `current_user`) |
| 17 | `cost_allocations` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (plus `view_pbi_*` owner reads); `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 18 | `budgets` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user` (plus `view_pbi_*` owner reads); `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 19 | `alerts` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` + acknowledger transition trigger | None |
| 20 | `ai_recommendations` | Tenant-Scoped | Yes (`ENABLE` + `FORCE`) | `db_admin`, `app_user`; `pbi_*`: **None** | Strict `SET LOCAL app.organization_id` | None |
| 21 | `audit_logs` | Hybrid Global (`NULL`) + Tenant Append-Only | Yes (`ENABLE` + `FORCE`) | `db_admin`; `app_user` (`SELECT` tenant only, `INSERT` tenant or `NULL`; `UPDATE`/`DELETE` revoked); `pbi_*`: **None** | Command-specific: `SELECT` = `organization_id = app.organization_id` (hides `NULL` pre-org logs); `INSERT` allows `NULL` auth events + actor trigger | None |
| 22 | `job_execution_logs` | Hybrid Global (`NULL`) + Tenant Worker Ops | Yes (`ENABLE` + `FORCE`) | `db_admin`; `app_user` (`SELECT` tenant only, `INSERT` tenant or `NULL`; `UPDATE`/`DELETE` revoked); `pbi_*`: **None** | Command-specific (NO `FOR ALL`): `SELECT` = `organization_id = app.organization_id` (blocks `NULL` global read); `INSERT` permits worker org/global telemetry | Optional `fn_finish_job_execution_log(...)` (`db_admin` owned) if live `STARTED` rows update on finish |
| 23 | `pbi_tenant_principals` | Tenant Power BI Role Mapping | Yes (`ENABLE` + `FORCE`) | `db_admin` (all writes/lifecycle); `app_user` (`SELECT` active org ONLY; writes denied); `pbi_*`: **None** | Excluded from generic `FOR ALL` policy: `app_user` gets `FOR SELECT` matching `app.organization_id` ONLY; writes reserved strictly for `db_admin` | None (`view_pbi_*` joins it via `db_admin` owner rights) |

> [!IMPORTANT]
> **Mandatory Executable Layer 2 RLS Implementation & Verification Requirement (`PLANNED` / `UNVERIFIED`):**
> During Layer 2, `database/migrations/001_initial_schema.sql` and `database/tests/002_tenant_isolation.sql` MUST implement and actually execute category-accurate PostgreSQL tests verifying:
> 1. `ENABLE ROW LEVEL SECURITY` and `FORCE ROW LEVEL SECURITY` on all 23 tables above, using command-specific policies where `SELECT`, `INSERT`, `UPDATE`, and `DELETE` rules differ (never permissive `FOR ALL` policies that expose `NULL`-org rows on `SELECT`).
> 2. **Expected Missing-Context Matrix Behavior:**
>    - When **both** `app.organization_id` and `app.user_id` are unset/`NULL`: ordinary tenant tables (`teams`–`ai_recommendations`, `pbi_tenant_principals`, `organization_invitations`) default-deny (`0` rows on `SELECT`; policy violation on writes); `organizations`/`users`/`organization_memberships`/`refresh_tokens`/`audit_logs`/`job_execution_logs` return `0` rows on `SELECT`; `password_reset_tokens` enforces direct deny-all (`USING (FALSE)`); `exchange_rates` permits `SELECT` strictly on global (`organization_id IS NULL`) reference rows while rejecting org writes.
>    - When valid `app.user_id` is set **without** `app.organization_id`: pre-org authenticated discovery works strictly for own `organizations`, `users` (self), `organization_memberships`, and `refresh_tokens`, while unrelated users and all ordinary tenant tables stay default-denied.
> 3. Special authentication, pre-organization, global/org FX (`exchange_rates`), command-specific global-insert/tenant-read telemetry (`job_execution_logs`, `audit_logs`), and read-only `app_user` mapping enforcement on `pbi_tenant_principals` (writes rejected for `app_user`; reserved exclusively for `db_admin`).
> 4. Tenant-scoped worker dispatch (`fn_claim_next_ingestion_batch()` + per-chunk `SET LOCAL app.organization_id`) and Power BI `pbi_org_<slug>` isolation via `view_pbi_*`.
> 5. Explicit executed tests for missing both contexts, valid user context without org context, valid org context, cross-tenant reads/writes, `app_user` write denial on `pbi_tenant_principals`, and non-visibility of global `NULL` log rows to `app_user SELECT`—while preserving and testing the custom-GUC limitation on a shared `app_user` DB credential.

#### 4. Representative Special-Case & Tenant SQL RLS Policy Definitions (Layer 1 Design Specs — Executable in Layer 2)
All `SECURITY DEFINER` helpers are owned by `db_admin` and hardened with `SET search_path = pg_catalog, public` to prevent object shadowing:

```sql
-- Representative Tenant-Scoped Policy (Applied ONLY to tables 7–12 and 14–20; excludes Table 23 pbi_tenant_principals)
ALTER TABLE cost_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE cost_records FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation_cost_records ON cost_records
    FOR ALL TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid)
    WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);

-- Table 23: pbi_tenant_principals (Active-org SELECT ONLY for app_user; writes reserved exclusively for db_admin)
ALTER TABLE pbi_tenant_principals ENABLE ROW LEVEL SECURITY;
ALTER TABLE pbi_tenant_principals FORCE ROW LEVEL SECURITY;
CREATE POLICY pbi_principals_select_active_org ON pbi_tenant_principals
    FOR SELECT TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
-- Zero INSERT / UPDATE / DELETE policies or privileges granted to app_user.

-- Table 1: organizations (Pre-org membership discovery + active org update; creation via fn_register_user_and_org)
ALTER TABLE organizations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organizations FORCE ROW LEVEL SECURITY;
CREATE POLICY org_select_member_or_active ON organizations
    FOR SELECT TO app_user
    USING (
        id = NULLIF(current_setting('app.organization_id', true), '')::uuid
        OR EXISTS (
            SELECT 1 FROM organization_memberships om
            WHERE om.organization_id = organizations.id
              AND om.user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
        )
    );
CREATE POLICY org_update_active ON organizations
    FOR UPDATE TO app_user
    USING (id = NULLIF(current_setting('app.organization_id', true), '')::uuid)
    WITH CHECK (id = NULLIF(current_setting('app.organization_id', true), '')::uuid);

-- Table 2 & 5: users & organization_memberships (Command-specific policies; zero circular RLS recursion)
ALTER TABLE organization_memberships ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_memberships FORCE ROW LEVEL SECURITY;
CREATE POLICY om_select_self_or_org ON organization_memberships
    FOR SELECT TO app_user
    USING (
        organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid
        OR user_id = NULLIF(current_setting('app.user_id', true), '')::uuid
    );
CREATE POLICY om_insert_active_org ON organization_memberships
    FOR INSERT TO app_user
    WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
CREATE POLICY om_update_active_org ON organization_memberships
    FOR UPDATE TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid)
    WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
CREATE POLICY om_delete_active_org ON organization_memberships
    FOR DELETE TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);

ALTER TABLE users ENABLE ROW LEVEL SECURITY;
ALTER TABLE users FORCE ROW LEVEL SECURITY;
CREATE POLICY users_select_self_or_comember ON users
    FOR SELECT TO app_user
    USING (
        id = NULLIF(current_setting('app.user_id', true), '')::uuid
        OR EXISTS (
            SELECT 1 FROM organization_memberships om
            WHERE om.user_id = users.id
              AND om.organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid
        )
    );
CREATE POLICY users_update_self ON users
    FOR UPDATE TO app_user
    USING (id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    WITH CHECK (id = NULLIF(current_setting('app.user_id', true), '')::uuid);

-- Table 3 & 4: refresh_tokens & password_reset_tokens (User-scoped / Strict helper-only tokens)
ALTER TABLE refresh_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE refresh_tokens FORCE ROW LEVEL SECURITY;
CREATE POLICY refresh_tokens_user_own ON refresh_tokens
    FOR ALL TO app_user
    USING (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid)
    WITH CHECK (user_id = NULLIF(current_setting('app.user_id', true), '')::uuid);

ALTER TABLE password_reset_tokens ENABLE ROW LEVEL SECURITY;
ALTER TABLE password_reset_tokens FORCE ROW LEVEL SECURITY;
CREATE POLICY password_reset_tokens_deny_direct ON password_reset_tokens
    FOR ALL TO app_user
    USING (FALSE) WITH CHECK (FALSE); -- Exclusively accessed via fn_create/consume_password_reset_token

-- Table 6: organization_invitations (Org owner CRUD via app.organization_id; invite accept via fn_accept_org_invitation)
ALTER TABLE organization_invitations ENABLE ROW LEVEL SECURITY;
ALTER TABLE organization_invitations FORCE ROW LEVEL SECURITY;
CREATE POLICY org_invites_tenant_crud ON organization_invitations
    FOR ALL TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid)
    WITH CHECK (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);

-- Table 13: exchange_rates (Command-specific: global read allowed; org-only writes)
ALTER TABLE exchange_rates ENABLE ROW LEVEL SECURITY;
ALTER TABLE exchange_rates FORCE ROW LEVEL SECURITY;
CREATE POLICY fx_select_global_or_org ON exchange_rates
    FOR SELECT TO app_user
    USING (
        organization_id IS NULL
        OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid
    );
CREATE POLICY fx_insert_org_only ON exchange_rates
    FOR INSERT TO app_user
    WITH CHECK (organization_id IS NOT NULL AND organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
CREATE POLICY fx_update_org_only ON exchange_rates
    FOR UPDATE TO app_user
    USING (organization_id IS NOT NULL AND organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid)
    WITH CHECK (organization_id IS NOT NULL AND organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
CREATE POLICY fx_delete_org_only ON exchange_rates
    FOR DELETE TO app_user
    USING (organization_id IS NOT NULL AND organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);

-- Table 21 & 22: audit_logs & job_execution_logs (Command-specific ONLY: never FOR ALL, so NULL global rows never leak to SELECT)
ALTER TABLE audit_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE audit_logs FORCE ROW LEVEL SECURITY;
CREATE POLICY audit_select_org_only ON audit_logs
    FOR SELECT TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
CREATE POLICY audit_insert_org_or_preorg ON audit_logs
    FOR INSERT TO app_user
    WITH CHECK (
        organization_id IS NULL
        OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid
    );
-- No UPDATE / DELETE policies on audit_logs (also revoked + immutable trigger).

ALTER TABLE job_execution_logs ENABLE ROW LEVEL SECURITY;
ALTER TABLE job_execution_logs FORCE ROW LEVEL SECURITY;
CREATE POLICY job_logs_select_org_only ON job_execution_logs
    FOR SELECT TO app_user
    USING (organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid);
CREATE POLICY job_logs_insert_worker_scope ON job_execution_logs
    FOR INSERT TO app_user
    WITH CHECK (
        organization_id IS NULL
        OR organization_id = NULLIF(current_setting('app.organization_id', true), '')::uuid
    );
-- IMPORTANT: Zero FOR ALL / FOR UPDATE / FOR DELETE policies on job_execution_logs for app_user;
-- UPDATE, DELETE, and TRUNCATE are revoked so global NULL rows cannot leak via PostgreSQL permissive-policy ORing.
-- db_admin retains full administrative access under NOSUPERUSER BYPASSRLS.
```

> [!NOTE]
> **`INSERT ... RETURNING` Constraint on Global `NULL`-Organization Log Rows (`audit_logs` & `job_execution_logs`):**
> In PostgreSQL, `INSERT ... RETURNING` checks **both** the `INSERT` (`WITH CHECK`) policy **and** the `SELECT` (`USING`) policy against the inserted row before returning columns to the client. Because `app_user` `SELECT` policies strictly require `organization_id = app.organization_id`, executing `INSERT ... RETURNING` on a pre-org `audit_logs` event or global `job_execution_logs` row where `organization_id IS NULL` fails with an RLS `SELECT` policy violation. Consequently, all `organization_id IS NULL` inserts into `audit_logs` and `job_execution_logs` **MUST be executed without `RETURNING`** (`INSERT ...` only—no `RETURNING *`), OR routed through a narrow `db_admin`-owned `SECURITY DEFINER SET search_path = pg_catalog, public` helper whenever a generated `id`/record return is needed.

#### 5. Trigger-Based Immutability Guard (`audit_logs`) & Legal Archive Options
As defense-in-depth against accidental application-level mutations:
   ```sql
   CREATE OR REPLACE FUNCTION prevent_audit_log_modification()
   RETURNS TRIGGER AS $$
   BEGIN
       RAISE EXCEPTION 'Audit log records are immutable and cannot be altered or deleted.';
   END;
   $$ LANGUAGE plpgsql;

   CREATE TRIGGER trg_audit_logs_immutable
   BEFORE UPDATE OR DELETE ON audit_logs
   FOR EACH ROW
   EXECUTE FUNCTION prevent_audit_log_modification();
   ```
4. **Immutability Limitations & Privileged Admin Scope:**
   - Database triggers protect against application-level operations. However, a PostgreSQL superuser or Azure subscription administrator possessing `db_admin` credentials retains the technical capability to run `ALTER TABLE audit_logs DISABLE TRIGGER ALL` or drop the table.
   - To achieve formal enterprise regulatory WORM compliance (Write-Once-Read-Many), audit logs can be exported asynchronously to Azure Blob Storage configured with an **Immutable Blob Storage Policy** (legal hold / time-based retention).
5. **Resolution of `ON DELETE CASCADE` Conflict:**
   - In `audit_logs`, `organization_id` is defined with `ON DELETE RESTRICT` (not `CASCADE`). Organizations with audit logs cannot be hard-deleted; they must be deactivated via `organizations.is_active = FALSE`, preserving the complete audit trail.

---

### 8.5 Required RDBMS Script Objects & View Execution Security Model

#### Database View Execution Security Model
All views are owned by **`db_admin`** (`NOSUPERUSER BYPASSRLS`, never used as an application or Power BI login), targeting **PostgreSQL 15/16+**:

| View Name | Executing Query Role | Privilege Mode | `security_barrier` | How Tenant Isolation Is Enforced & Guaranteed |
|---|---|---|---|---|
| `view_monthly_cost_summary` | `app_user` (`NOBYPASSRLS`) *(revoked from `pbi_*`)* | **`security_invoker = true`** *(Invoker Rights)* | Yes (`true`) | Evaluates base-table permissions & RLS policies (`cost_records`, `cost_allocations`, `projects`, `teams`) as **`app_user`** using `app.organization_id`—NOT `db_admin`. Unfiltered `SELECT *` cannot leak cross-tenant rows; unset context returns `0` rows. |
| `view_pbi_monthly_cost_summary` | `pbi_org_<slug>` *(via `pbi_viewer_group`)* | **`security_invoker = false`** *(Owner Rights: `db_admin`)* | Yes (`true`) | Queries underlying tables under `db_admin` owner rights (`BYPASSRLS`) while joining `pbi_tenant_principals ptp` strictly on **`ptp.db_role_name = current_user`** across every branch (`pbi_org_<slug>` cannot query base tables directly or `SET ROLE` to another org). |
| `view_pbi_daily_cost_details` | `pbi_org_<slug>` | **`security_invoker = false`** *(Owner Rights: `db_admin`)* | Yes (`true`) | Reconciles allocated and unallocated/negative daily residuals, filtering every CTE branch strictly via **`ptp.db_role_name = current_user`**. |
| `view_pbi_budget_status` | `pbi_org_<slug>` | **`security_invoker = false`** *(Owner Rights: `db_admin`)* | Yes (`true`) | Exposes active tenant budgets strictly filtered via **`ptp.db_role_name = current_user`**. |
| `view_pbi_org_dimensions` | `pbi_org_<slug>` | **`security_invoker = false`** *(Owner Rights: `db_admin`)* | Yes (`true`) | Exposes tenant org/team/project dimensions strictly filtered via **`ptp.db_role_name = current_user`**. |

> [!NOTE]
> **Why `SECURITY BARRIER` Alone Is NOT a Tenant-Isolation Control:**
> `WITH (security_barrier = true)` does **not** authenticate callers or restrict row access on its own. It strictly prevents PostgreSQL's query optimizer from pushing potentially "leaky" caller-supplied operators/functions (e.g., `1 / (col - x)` division-by-zero oracle probes or exception-throwing expressions) **below** the view's tenant filter predicate. Actual Power BI isolation requires the complete triad: (1) revoking direct base-table & app-view privileges from `pbi_viewer_group` / `pbi_org_<slug>`, (2) enforcing unspoofable **`ptp.db_role_name = current_user`** inside owner-rights views, and (3) `security_barrier = true` to block side-channel predicate pushdown. Meanwhile, `view_monthly_cost_summary` uses **`security_invoker = true`** specifically so `db_admin`'s `BYPASSRLS` privilege never bypasses `app_user`'s RLS filtering when queried by the backend!

#### Database View 1: Application Monthly Project & Unallocated Cost Summary (`app_user` Invoker-Rights)
```sql
CREATE OR REPLACE VIEW view_monthly_cost_summary
WITH (security_invoker = true, security_barrier = true) AS
WITH allocated_rows AS (
    SELECT 
        ca.organization_id,
        p.id AS project_id,
        p.name AS project_name,
        t.name AS team_name,
        DATE_TRUNC('month', cr.billing_date)::DATE AS billing_month,
        cr.converted_currency AS currency,
        SUM(ca.allocated_converted_amount) AS total_spend,
        COUNT(DISTINCT cr.resource_id) AS active_resources_count
    FROM cost_allocations ca
    JOIN cost_records cr ON ca.cost_record_id = cr.id
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    GROUP BY 
        ca.organization_id, p.id, p.name, t.name, 
        DATE_TRUNC('month', cr.billing_date)::DATE, cr.converted_currency
),
unallocated_per_record AS (
    SELECT 
        cr.organization_id,
        cr.billing_date,
        cr.resource_id,
        cr.converted_currency,
        cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS unallocated_amount
    FROM cost_records cr
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY 
        cr.id, cr.organization_id, cr.billing_date, cr.resource_id, 
        cr.converted_currency, cr.converted_cost_amount
    HAVING cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
),
unallocated_rows AS (
    SELECT 
        organization_id,
        '00000000-0000-0000-0000-000000000000'::UUID AS project_id,
        'Unallocated Spend'::VARCHAR(100) AS project_name,
        'Unallocated'::VARCHAR(100) AS team_name,
        DATE_TRUNC('month', billing_date)::DATE AS billing_month,
        converted_currency AS currency,
        SUM(unallocated_amount) AS total_spend,
        COUNT(DISTINCT resource_id) AS active_resources_count
    FROM unallocated_per_record
    GROUP BY organization_id, DATE_TRUNC('month', billing_date)::DATE, converted_currency
)
SELECT * FROM allocated_rows
UNION ALL
SELECT * FROM unallocated_rows;

REVOKE ALL ON view_monthly_cost_summary FROM PUBLIC, pbi_viewer_group;
GRANT SELECT ON view_monthly_cost_summary TO app_user;
```

#### Database Views 2–5: Tenant-Isolated Power BI `SECURITY BARRIER` Owner-Rights Views (`pbi_org_<slug>`)
```sql
CREATE OR REPLACE VIEW view_pbi_monthly_cost_summary
WITH (security_invoker = false, security_barrier = true) AS
WITH allocated_rows AS (
    SELECT
        ca.organization_id,
        p.id AS project_id,
        p.name AS project_name,
        t.name AS team_name,
        DATE_TRUNC('month', cr.billing_date)::DATE AS billing_month,
        cr.converted_currency AS currency,
        SUM(ca.allocated_converted_amount) AS total_spend,
        COUNT(DISTINCT cr.resource_id) AS active_resources_count
    FROM cost_allocations ca
    JOIN cost_records cr ON ca.cost_record_id = cr.id
    JOIN pbi_tenant_principals ptp
      ON ptp.organization_id = cr.organization_id
     AND ptp.db_role_name = current_user
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    GROUP BY
        ca.organization_id, p.id, p.name, t.name,
        DATE_TRUNC('month', cr.billing_date)::DATE, cr.converted_currency
),
unallocated_per_record AS (
    SELECT
        cr.organization_id,
        cr.billing_date,
        cr.resource_id,
        cr.converted_currency,
        cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS unallocated_amount
    FROM cost_records cr
    JOIN pbi_tenant_principals ptp
      ON ptp.organization_id = cr.organization_id
     AND ptp.db_role_name = current_user
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY
        cr.id, cr.organization_id, cr.billing_date, cr.resource_id,
        cr.converted_currency, cr.converted_cost_amount
    HAVING cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
),
unallocated_rows AS (
    SELECT
        organization_id,
        '00000000-0000-0000-0000-000000000000'::UUID AS project_id,
        'Unallocated Spend'::VARCHAR(100) AS project_name,
        'Unallocated'::VARCHAR(100) AS team_name,
        DATE_TRUNC('month', billing_date)::DATE AS billing_month,
        converted_currency AS currency,
        SUM(unallocated_amount) AS total_spend,
        COUNT(DISTINCT resource_id) AS active_resources_count
    FROM unallocated_per_record
    GROUP BY organization_id, DATE_TRUNC('month', billing_date)::DATE, converted_currency
)
SELECT * FROM allocated_rows
UNION ALL
SELECT * FROM unallocated_rows;

CREATE OR REPLACE VIEW view_pbi_daily_cost_details
WITH (security_invoker = false, security_barrier = true) AS
WITH allocated_daily AS (
    SELECT
        cr.organization_id,
        cr.billing_date,
        ca_acc.provider,
        cr.service_name,
        cr.region,
        p.id AS project_id,
        p.name AS project_name,
        t.name AS team_name,
        ca.allocation_method,
        cr.converted_currency AS currency,
        SUM(ca.allocated_converted_amount) AS spend_amount,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb) AS has_tags
    FROM cost_allocations ca
    JOIN cost_records cr ON ca.cost_record_id = cr.id
    JOIN cloud_accounts ca_acc ON cr.cloud_account_id = ca_acc.id
    JOIN pbi_tenant_principals ptp
      ON ptp.organization_id = cr.organization_id
     AND ptp.db_role_name = current_user
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    GROUP BY
        cr.organization_id, cr.billing_date, ca_acc.provider, cr.service_name, cr.region,
        p.id, p.name, t.name, ca.allocation_method, cr.converted_currency,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb)
),
unallocated_per_record AS (
    SELECT
        cr.organization_id,
        cr.billing_date,
        ca_acc.provider,
        cr.service_name,
        cr.region,
        cr.converted_currency AS currency,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb) AS has_tags,
        cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) AS unallocated_amount
    FROM cost_records cr
    JOIN cloud_accounts ca_acc ON cr.cloud_account_id = ca_acc.id
    JOIN pbi_tenant_principals ptp
      ON ptp.organization_id = cr.organization_id
     AND ptp.db_role_name = current_user
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY
        cr.id, cr.organization_id, cr.billing_date, ca_acc.provider, cr.service_name,
        cr.region, cr.converted_currency, cr.converted_cost_amount,
        (cr.tags_json IS NOT NULL AND cr.tags_json <> '{}'::jsonb)
    HAVING cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000) <> 0
),
unallocated_daily AS (
    SELECT
        organization_id,
        billing_date,
        provider,
        service_name,
        region,
        '00000000-0000-0000-0000-000000000000'::UUID AS project_id,
        'Unallocated Spend'::VARCHAR(100) AS project_name,
        'Unallocated'::VARCHAR(100) AS team_name,
        'UNALLOCATED'::VARCHAR(30) AS allocation_method,
        currency,
        SUM(unallocated_amount) AS spend_amount,
        has_tags
    FROM unallocated_per_record
    GROUP BY
        organization_id, billing_date, provider, service_name, region, currency, has_tags
)
SELECT * FROM allocated_daily
UNION ALL
SELECT * FROM unallocated_daily;

CREATE OR REPLACE VIEW view_pbi_budget_status
WITH (security_invoker = false, security_barrier = true) AS
SELECT
    b.id AS budget_id,
    b.organization_id,
    b.scope,
    b.team_id,
    b.project_id,
    b.name AS budget_name,
    b.amount,
    o.default_currency AS currency,
    b.period,
    b.alert_threshold_percent
FROM budgets b
JOIN organizations o ON b.organization_id = o.id
JOIN pbi_tenant_principals ptp
  ON ptp.organization_id = b.organization_id
 AND ptp.db_role_name = current_user
WHERE b.is_active = TRUE;

CREATE OR REPLACE VIEW view_pbi_org_dimensions
WITH (security_invoker = false, security_barrier = true) AS
SELECT
    o.id AS organization_id,
    o.name AS organization_name,
    o.default_currency,
    t.id AS team_id,
    t.name AS team_name,
    p.id AS project_id,
    p.name AS project_name,
    p.is_archived
FROM organizations o
JOIN pbi_tenant_principals ptp
  ON ptp.organization_id = o.id
 AND ptp.db_role_name = current_user
LEFT JOIN teams t ON t.organization_id = o.id
LEFT JOIN projects p ON p.team_id = t.id;

-- Enforce privilege boundaries across all Power BI views & base tables:
REVOKE ALL ON view_pbi_monthly_cost_summary, view_pbi_daily_cost_details, view_pbi_budget_status, view_pbi_org_dimensions FROM PUBLIC;
GRANT SELECT ON view_pbi_monthly_cost_summary, view_pbi_daily_cost_details, view_pbi_budget_status, view_pbi_org_dimensions TO pbi_viewer_group;
```

#### Stored Procedure: Multi-Scope Budget Health Check (UTC Bounded & Deduplicated)
```sql
CREATE OR REPLACE PROCEDURE proc_evaluate_budgets(p_org_id UUID)
LANGUAGE plpgsql
AS $$
DECLARE
    v_budget RECORD;
    v_org_currency VARCHAR(3);
    v_utc_today DATE;
    v_current_spend NUMERIC(14,2);
    v_ratio NUMERIC(7,2);
    v_period_start DATE;
    v_period_end DATE;
    v_tier_key VARCHAR(40);
    v_target_severity VARCHAR(20);
    v_threshold_triggered INTEGER;
    v_idempotency_key VARCHAR(150);
BEGIN
    SELECT default_currency INTO v_org_currency
    FROM organizations
    WHERE id = p_org_id AND is_active = TRUE;

    IF v_org_currency IS NULL THEN
        RETURN;
    END IF;

    v_utc_today := (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::DATE;

    FOR v_budget IN 
        SELECT b.id, b.name, b.scope, b.amount, b.team_id, b.project_id, 
               b.period, b.alert_threshold_percent, b.revision
        FROM budgets b
        WHERE b.organization_id = p_org_id AND b.is_active = TRUE
    LOOP
        -- 1. Determine UTC-bounded period window [v_period_start, v_period_end)
        IF v_budget.period = 'QUARTERLY' THEN
            v_period_start := DATE_TRUNC('quarter', v_utc_today)::DATE;
            v_period_end := (v_period_start + INTERVAL '3 months')::DATE;
        ELSE
            v_period_start := DATE_TRUNC('month', v_utc_today)::DATE;
            v_period_end := (v_period_start + INTERVAL '1 month')::DATE;
        END IF;

        -- 2. Calculate spend strictly aligned to budget scope, UTC bounds, and org default currency
        IF v_budget.scope = 'ORGANIZATION' THEN
            SELECT COALESCE(SUM(cr.converted_cost_amount), 0.00)
            INTO v_current_spend
            FROM cost_records cr
            WHERE cr.organization_id = p_org_id
              AND cr.converted_currency = v_org_currency
              AND cr.billing_date >= v_period_start
              AND cr.billing_date < v_period_end;

        ELSIF v_budget.scope = 'TEAM' THEN
            SELECT COALESCE(SUM(ca.allocated_converted_amount), 0.00)
            INTO v_current_spend
            FROM cost_allocations ca
            JOIN cost_records cr ON ca.cost_record_id = cr.id
            JOIN projects p ON ca.project_id = p.id
            WHERE ca.organization_id = p_org_id
              AND p.team_id = v_budget.team_id
              AND cr.converted_currency = v_org_currency
              AND cr.billing_date >= v_period_start
              AND cr.billing_date < v_period_end;

        ELSIF v_budget.scope = 'PROJECT' THEN
            SELECT COALESCE(SUM(ca.allocated_converted_amount), 0.00)
            INTO v_current_spend
            FROM cost_allocations ca
            JOIN cost_records cr ON ca.cost_record_id = cr.id
            WHERE ca.organization_id = p_org_id
              AND ca.project_id = v_budget.project_id
              AND cr.converted_currency = v_org_currency
              AND cr.billing_date >= v_period_start
              AND cr.billing_date < v_period_end;
        END IF;

        -- 3. Evaluate thresholds using deterministic idempotency keys (never re-alerts acknowledged tiers)
        IF v_budget.amount > 0 THEN
            v_ratio := (v_current_spend / v_budget.amount) * 100.0;

            IF v_ratio >= v_budget.alert_threshold_percent THEN
                IF v_ratio >= 100.0 THEN
                    v_target_severity := 'CRITICAL';
                    v_threshold_triggered := GREATEST(100, v_budget.alert_threshold_percent);
                    v_tier_key := 'CRITICAL_' || v_threshold_triggered;
                ELSE
                    v_target_severity := 'WARNING';
                    v_threshold_triggered := v_budget.alert_threshold_percent;
                    v_tier_key := 'WARNING_' || v_threshold_triggered;
                END IF;

                v_idempotency_key := 'BUDGET:' || v_budget.id || ':' || v_period_start || ':REV' || v_budget.revision || ':' || v_tier_key;

                INSERT INTO alerts (
                    id, organization_id, scope, budget_id, team_id, project_id, period_start_date,
                    severity, alert_type, threshold_percent_triggered, idempotency_key,
                    title, message, created_at
                ) VALUES (
                    gen_random_uuid(),
                    p_org_id,
                    v_budget.scope,
                    v_budget.id,
                    CASE WHEN v_budget.scope = 'TEAM' THEN v_budget.team_id ELSE NULL END,
                    CASE WHEN v_budget.scope = 'PROJECT' THEN v_budget.project_id ELSE NULL END,
                    v_period_start,
                    v_target_severity,
                    'BUDGET_THRESHOLD',
                    v_threshold_triggered,
                    v_idempotency_key,
                    'Budget Alert: ' || v_budget.name || ' (' || v_target_severity || ')',
                    'Current spend (' || v_current_spend || ' ' || v_org_currency || ') reached ' || ROUND(v_ratio, 1) || '% of limit (' || v_budget.amount || ' ' || v_org_currency || ').',
                    CURRENT_TIMESTAMP
                )
                ON CONFLICT (organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL
                DO NOTHING;
            END IF;
        END IF;
    END LOOP;
END;
$$;
```

#### Concrete Transaction Example: Atomic Sign-Aware Shared-Cost Split with `SELECT ... FOR UPDATE`
The following SQL pattern demonstrates atomic concurrent-safe shared-cost allocation (`60.00%` to Project A, `40.00%` to Project B) with sign-aware executable `TRUNC(..., 4)` largest-remainder rounding (identical logic works for both positive usage charges and negative credits/refunds, e.g., `-10.0001` split 50/50 -> `-5.0001` and `-5.0000`):

```sql
BEGIN;
SELECT set_config('app.organization_id', '11111111-1111-1111-1111-111111111111', true);

-- 1. Lock parent cost_record exclusively (serializes concurrent allocations on this record)
SELECT id, converted_cost_amount
FROM cost_records
WHERE id = 1042 AND organization_id = '11111111-1111-1111-1111-111111111111'
FOR UPDATE;

-- 2. Replace existing allocations atomically inside the locked transaction
DELETE FROM cost_allocations
WHERE cost_record_id = 1042
  AND organization_id = '11111111-1111-1111-1111-111111111111';

-- 3. Compute exact 4-decimal truncation toward zero & distribute signed residual steps by largest remainder
WITH target_splits(project_id, pct) AS (
    VALUES
        ('aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa'::UUID, 60.00::NUMERIC(5,2)),
        ('bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb'::UUID, 40.00::NUMERIC(5,2))
),
base_calc AS (
    SELECT
        cr.id AS cost_record_id,
        cr.organization_id,
        ts.project_id,
        ts.pct,
        cr.converted_cost_amount,
        TRUNC((cr.converted_cost_amount * ts.pct) / 100.0, 4) AS base_amt,
        ROW_NUMBER() OVER (
            ORDER BY
                ABS((cr.converted_cost_amount * ts.pct) / 100.0 - TRUNC((cr.converted_cost_amount * ts.pct) / 100.0, 4)) DESC,
                ts.pct DESC,
                ts.project_id ASC
        ) AS rn,
        SUM(ts.pct) OVER () AS total_pct
    FROM cost_records cr
    CROSS JOIN target_splits ts
    WHERE cr.id = 1042 AND cr.organization_id = '11111111-1111-1111-1111-111111111111'
),
residual_calc AS (
    SELECT
        *,
        ROUND((converted_cost_amount * total_pct) / 100.0, 4) - SUM(base_amt) OVER () AS remainder_amt
    FROM base_calc
)
INSERT INTO cost_allocations (
    organization_id, cost_record_id, project_id, allocation_rule_id,
    allocation_percentage, allocated_converted_amount, allocation_method
)
SELECT
    organization_id,
    cost_record_id,
    project_id,
    NULL,
    pct,
    CASE
        WHEN rn <= ROUND(ABS(remainder_amt) * 10000)::INT
        THEN base_amt + (SIGN(remainder_amt) * 0.0001)
        ELSE base_amt
    END,
    'MANUAL'
FROM residual_calc;

COMMIT;
-- Note: Any invariant violation (pct > 100, sign mismatch, or magnitude > |converted_cost_amount|) triggers automatic ROLLBACK.
```

---

### 8.6 Reproducible Layer 2 SQL Deliverables Specification (`PLANNED`)

> [!IMPORTANT]
> **Design Specifications vs. Executable SQL Artifacts:** All SQL listings in Sections 8.3–8.5 are **Layer 1 design specifications only**—documentation examples alone do NOT satisfy university RDBMS or security implementation requirements. Layer 2 (beginning only after explicit user sign-off) must deliver actual standalone `.sql` scripts executable cleanly against PostgreSQL 15/16+ matching the exact hierarchy below:

```text
database/
├── migrations/
│   └── 001_initial_schema.sql
├── seeds/
│   └── 001_demo_data.sql
├── queries/
│   ├── 001_joins_and_aggregates.sql
│   ├── 002_views.sql
│   ├── 003_transactions.sql
│   └── 004_stored_procedures_and_triggers.sql
└── tests/
    ├── 001_constraints.sql
    ├── 002_tenant_isolation.sql
    └── 003_allocation_integrity.sql
```

| Deliverable File (`PLANNED`) | Mandatory Contents & Reproducible Scope |
|---|---|
| `database/migrations/001_initial_schema.sql` | Complete PostgreSQL schema bootstrap (aligned with Alembic migrations): role definitions (`db_admin`, `app_user`, `pbi_viewer_group`), all **23 tables** with primary keys, foreign keys, composite `(id, organization_id)` & currency-pair tenant FKs, `CHECK` constraints (signed amounts/allocations, alert ack state, `expires_at >= effective_date`), `UNIQUE` constraints & partial unique indexes (`uq_active_ingestion_per_account`, `uq_alerts_idempotency`, `uq_pending_org_invite`, `uq_fx_*`), required query/queue indexes, **`ENABLE` + `FORCE ROW LEVEL SECURITY`**, command-specific `USING` / `WITH CHECK` policies across the 23-table matrix (command-specific `job_execution_logs`, active-org `SELECT`-only `pbi_tenant_principals`, global/org `exchange_rates`), hardened `SECURITY DEFINER SET search_path = pg_catalog, public` helpers, base-table `REVOKE` permissions, views, stored procedures, and triggers. |
| `database/seeds/001_demo_data.sql` | Reproducible synthetic seed script populating **at least two organizations** (`Org Alpha`, `Org Beta`), multi-org/single-org users, teams, projects, project-manager assignments, cloud accounts, allocation rules/targets, global + org-override FX rates, positive billing lines, idle/spike/budget-breach scenarios, shared-infrastructure splits, untagged unallocated lines, signed negative credits/refunds, and mapped `pbi_org_alpha` / `pbi_org_beta` Power BI roles. |
| `database/queries/001_joins_and_aggregates.sql` | Reproducible analytical SQL demonstrations showcasing multi-table `INNER` and `LEFT JOIN` queries, UTC period aggregations, signed unallocated residual tracking (`HAVING ... <> 0`), currency-normalized rollups via `converted_cost_amount`, and Project Manager assigned-project filters. |
| `database/queries/002_views.sql` | Standalone reproducible view creation, privilege grants (`app_user` on invoker-rights `view_monthly_cost_summary`; `pbi_viewer_group` strictly on the four `view_pbi_*` reporting views), and verification queries confirming exact residual reconciliation. |
| `database/queries/003_transactions.sql` | Executable transaction demonstrations including explicit `BEGIN ... COMMIT` shared-cost split allocation (`SELECT ... FOR UPDATE` + sign-aware largest-remainder `TRUNC(..., 4)` rounding), explicit **`ROLLBACK` demonstration** triggered by invariant violations (sign mismatch, magnitude > parent, or >100% split), and `FOR UPDATE SKIP LOCKED` ingestion queue claim/recovery. |
| `database/queries/004_stored_procedures_and_triggers.sql` | Standalone executable definition & demonstration script invoking `proc_evaluate_budgets(p_org_id)` across Organization, Team, and Project scopes and exercising all triggers (`trg_validate_cost_record_fx_snapshot`, `trg_protect_referenced_fx_rates`, `trg_validate_cost_allocations_sum`, `trg_validate_rule_targets_sum`, `trg_validate_project_assignment_role`, `trg_validate_alert_budget_consistency`, `trg_validate_alert_acknowledger_membership`, `trg_validate_audit_log_actor`, `trg_audit_logs_immutable`). |
| `database/tests/001_constraints.sql` | Automated SQL constraint verification tests exercising composite FKs, FX currency-pair FK, `restatement_mode`/`dedup_confidence` checks, alert ack state checks, `audit_logs` immutability, and referenced FX rate immutability. |
| `database/tests/002_tenant_isolation.sql` | Executable RLS & Power BI negative isolation test script testing all table categories: missing both contexts, valid `app.user_id` without `app.organization_id`, valid `app.organization_id`, cross-tenant reads/writes (`app_user`), global FX read vs org-only FX write (`exchange_rates`), pre-org auth/invite helpers, `app_user` write denial on `pbi_tenant_principals`, `app_user` `SELECT` exclusion of `organization_id IS NULL` rows in `audit_logs` & `job_execution_logs`, custom-GUC limitation reproduction, AND all 5 `pbi_org_alpha` vs `pbi_org_beta` Power BI isolation/impersonation/view-denial assertions. |
| `database/tests/003_allocation_integrity.sql` | Automated SQL verification tests for signed positive/negative allocation splitting, largest-remainder `TRUNC(..., 4)` cent balancing, partial allocation unallocated residuals, cross-batch `DIMENSION_AGGREGATED` preservation vs replacement, and `proc_evaluate_budgets` idempotency. |

---

### 8.7 Strict Layer 2 Implementation Verification Rule (`PLANNED` / `UNVERIFIED` Gate)

> [!CAUTION]
> **No Code-Only Completion Claim:** Generating SQL scripts, ORM models, or test files does **not** permit marking any database, security, or integration requirement as implemented or verified. Every item in this specification remains **`PLANNED`** or **`UNVERIFIED`** until executed against an actual PostgreSQL server with observed pass results recorded.

During Layer 2 verification, ALL eight execution steps below MUST be run against a clean PostgreSQL 15/16+ database and recorded verbatim (PostgreSQL `SELECT version();` output + exact commands + query/assertion output):
- [ ] **1. Clean Migration Replay:** Execute `database/migrations/001_initial_schema.sql` against a fresh empty PostgreSQL database with zero errors.
- [ ] **2. Multi-Tenant Seed Execution:** Execute `database/seeds/001_demo_data.sql` populating at least two organizations cleanly.
- [ ] **3. SQL Demonstrations Execution:** Run `database/queries/001_joins_and_aggregates.sql` and `database/queries/002_views.sql` and record output totals.
- [ ] **4. Tenant Isolation Negative Tests:** Execute `database/tests/002_tenant_isolation.sql` verifying missing-both-contexts, valid-user-without-org, valid-org, cross-tenant read/write rejection, global FX read / org-only write, pre-org auth/invite flows, `pbi_tenant_principals` write denial by `app_user`, global `NULL` log read denial in `audit_logs` & `job_execution_logs`, and GUC boundary evaluation.
- [ ] **5. Power BI Role Permission Tests:** Connect as `pbi_org_alpha` and execute cross-tenant, base-table denial, `view_monthly_cost_summary` denial, `SET ROLE` impersonation denial, and `SECURITY BARRIER` pushdown probes cleanly.
- [ ] **6. Triggers & Stored Procedure Verification:** Execute `database/queries/004_stored_procedures_and_triggers.sql` and `database/tests/001_constraints.sql` / `003_allocation_integrity.sql` against live tables.
- [ ] **7. Transaction Commit & Rollback Verification:** Execute `database/queries/003_transactions.sql` verifying both committed shared-cost rounding and clean `ROLLBACK` on trigger failure.
- [ ] **8. Version, Command & Pricing Verification Audit Record:** Capture exact `SELECT version();` string and verbatim CLI commands (`psql`, `pytest`) before updating any technical requirement away from `PLANNED` / `UNVERIFIED`, and verify official Azure/Power BI/AWS pricing & licensing terms (Section 14.1) prior to live cloud provisioning.

---

## 9. Currency Handling & Multi-Currency Normalization

### 9.1 Core Currency Principles
1. **Never aggregate raw amounts of different currencies:** The system strictly prohibits SQL queries of the form `SUM(original_cost_amount)` across mixed currencies. All cross-provider analytics and budget evaluations operate exclusively on `converted_cost_amount` / `allocated_converted_amount` matching `organizations.default_currency`.
2. **Dual-Amount Storage, FX Snapshot Validation & Rate Provenance:** For every line item, `cost_records` preserves:
   - Original billing data: `original_cost_amount`, `original_currency`.
   - Converted reporting data (controlled point-in-time snapshot): `converted_cost_amount`, `converted_currency`, `exchange_rate_id` (composite FK to `exchange_rates` enforcing matching currency pair), `exchange_rate`, `exchange_rate_date`, `exchange_rate_source`.
   - **Database Trigger Enforcement (`trg_validate_cost_record_fx_snapshot` + `trg_protect_referenced_fx_rates`):** Every write to `cost_records` verifies permitted org/global ownership of `exchange_rate_id`, exact `(original_currency, converted_currency)` & `organizations.default_currency` match, exact equality of stored `(exchange_rate, exchange_rate_date, exchange_rate_source)` against the referenced row, active date window (`effective_date <= billing_date AND (expires_at IS NULL OR expires_at >= billing_date)`), and exact arithmetic (`converted_cost_amount = ROUND(original_cost_amount * exchange_rate, 4)`). Once referenced, FX rate values cannot be mutated (`trg_protect_referenced_fx_rates`), preserving permanent point-in-time auditability; controlled corrections run explicitly through `POST /api/v1/billing/revalue-fx`.
3. **Organization Default Currency (3NF Derivation):** Each organization configures a single reporting currency (`organizations.default_currency`, defaulting to **INR**). `budgets` and `ai_recommendations` do not store redundant currency columns; their reporting currency is derived strictly from `organizations.default_currency`.
4. **Deterministic Exchange Rate Precedence, Expiry & Inverse-Rate Policy:** `exchange_rates` supports global platform rates (`organization_id IS NULL`) and organization-specific overrides (`organization_id IS NOT NULL`), with `source_priority` uniqueness preventing same-scope ties. Conversion lookups first filter to active non-expired rates matching the billing date (`effective_date <= :billing_date AND (expires_at IS NULL OR expires_at >= :billing_date)`), then resolve deterministically in exact order:
   1. Active non-expired organization override beats global rate (`(organization_id IS NOT NULL) DESC`).
   2. Most recent effective date on or prior to `billing_date` (`effective_date DESC`).
   3. Lowest `source_priority` integer wins (`source_priority ASC`, e.g., `10 = MANUAL_ORG_CONFIG` over `100 = STATIC_PARITY` over `200 = SYNTHETIC_DEMO_RATES`).
   4. Tie-breaker (`created_at DESC, id DESC`).
   **Contractual Override vs. Stale Override Prevention:** An active, non-expired organization override intentionally supersedes newer global market rates (representing contractual enterprise budget FX rates). To prevent stale un-expired overrides from silently skewing months-later imports, open-ended org overrides older than 90 days surface a UI/API warning badge, and administrators set `expires_at` via `PATCH /api/v1/exchange-rates/{id}` rather than deleting historical rates (`ON DELETE RESTRICT`). Dates strictly after `expires_at` deterministically fall back to active global rates.
   **Inverse-Rate Policy:** Implicit runtime inversion across mismatched reverse-pair rows is prohibited so `cost_records.exchange_rate_id` always references the exact `(original_currency, converted_currency)` pair; directional rates are explicitly populated in `exchange_rates`.
   > *Note:* Any example conversion rates used in local demonstrations or synthetic seed scripts (e.g., `1 USD = 85.00 INR`, `1 EUR = 92.00 INR` with `source = 'SYNTHETIC_DEMO_RATES'` and `is_synthetic = TRUE`) are **purely illustrative synthetic values**, not verified live market exchange rates.

---

## 10. API Endpoint Specifications

All endpoints are prefixed with `/api/v1` and fall into three strict header/authentication tiers:
1. **Public:** Require neither JWT nor `X-Organization-Id` (`/api/v1/auth/register`, `/api/v1/auth/login`, `/api/v1/auth/refresh`, `/api/v1/auth/password-reset/request`, `/api/v1/auth/password-reset/confirm`, `/api/v1/health`).
2. **Authenticated Pre-Org / Global:** Require `Authorization: Bearer <token>` **only** and explicitly **exempt `X-Organization-Id`**, authorizing strictly against JWT `user_id` (`/api/v1/auth/logout`, `/api/v1/auth/organizations`, `/api/v1/organizations/invitations/accept`).
3. **Organization-Scoped:** Require **both** `Authorization: Bearer <token>` and `X-Organization-Id: <uuid>`, verified against `organization_memberships` and bound via PostgreSQL `SET LOCAL app.organization_id`. Whenever a URL path also contains an organization ID (`/organizations/{id}/...`), path `{id}` **must match** the validated `X-Organization-Id`; mismatches return **`HTTP 403 Forbidden`** and write an `ORG_PATH_HEADER_MISMATCH` event to `audit_logs`.

| Endpoint | Method | Required Roles | Authorization Scope | Description |
|---|:---:|:---:|---|---|
| `/auth/register` | POST | Public | None | Register new user (`Argon2id`) and initial organization. |
| `/auth/login` | POST | Public | None | Authenticate user, receive access & refresh tokens. |
| `/auth/refresh` | POST | Public | Refresh Cookie/Token | Exchange valid refresh token for rotated token pair. |
| `/auth/logout` | POST | Authenticated | JWT Only (No `X-Organization-Id`) | Revoke active refresh token family for JWT `user_id`. |
| `/auth/password-reset/request` | POST | Public | None | Issue single-use SHA-256 token via `fn_create_password_reset_token` & email. |
| `/auth/password-reset/confirm` | POST | Public | None | Validate token, update `Argon2id` hash, revoke all refresh sessions via `fn_consume_password_reset_token`. |
| `/auth/organizations` | GET | Authenticated | JWT Only (No `X-Organization-Id`) | List all organizations where JWT `user_id` holds active membership. |
| `/organizations/{id}/invitations` | GET, POST | Owner | Active Org (`path {id} == X-Organization-Id`) | List pending invitations or create invite (`403` + `audit_logs` on ID mismatch). |
| `/organizations/{id}/invitations/{iid}` | DELETE | Owner | Active Org (`path {id} == X-Organization-Id`) | Revoke pending invitation (`403` + `audit_logs` on ID mismatch). |
| `/organizations/invitations/accept` | POST | Authenticated | JWT Only (No `X-Organization-Id`) | Validate single-use invite token & JWT `user_id`/email match; insert membership. |
| `/organizations/{id}/members` | GET | All Roles | Active Org (`path {id} == X-Organization-Id`) | List org members (`403` + `audit_logs` on ID mismatch). |
| `/organizations/{id}/members/{user_id}` | PATCH, DELETE | Owner | Active Org (`path {id} == X-Organization-Id`) | Update/remove member (`403` + `audit_logs` on ID mismatch). |
| `/exchange-rates` | GET, POST | All (GET), Admin/Owner (POST) | Active Org (POST) / Global+Org (GET) | List active/historical FX rates or create org-scoped rate override. |
| `/exchange-rates/{id}` | PATCH | Owner, Admin | Active Org | Set/update `expires_at` on org-specific FX override (preserves history). |
| `/cloud-accounts` | GET, POST | Owner, Admin | Active Org | List registered cloud accounts or connect AWS/Azure account. |
| `/cloud-accounts/{id}` | GET, DELETE | Owner, Admin | Active Org | View account details or soft-disconnect (`is_active=FALSE` + purge secret). |
| `/cloud-accounts/{id}/verify-connection` | POST | Owner, Admin | Active Org | Test live cloud connectivity and permission scope. |
| `/teams` | GET, POST | All (GET), Admin/Owner (POST) | Active Org | List teams or create new team with cost center code. |
| `/teams/{id}` | PATCH, DELETE | Owner, Admin | Active Org | Update team details or delete team (`RESTRICT` on projects).|
| `/projects` | GET, POST | All (GET), Admin/Owner (POST) | Active Org (PM: assigned) | List projects or create new project under team. |
| `/projects/{id}` | PATCH, DELETE | Owner, Admin | Active Org | Update project metadata or archive (`is_archived=TRUE`). |
| `/projects/{id}/assignments` | GET, POST | Owner, Admin | Active Org | List or assign `PROJECT_MANAGER` users to project. |
| `/projects/{id}/assignments/{aid}` | DELETE | Owner, Admin | Active Org | Remove user assignment from project. |
| `/allocation-rules` | GET, POST | Analyst, Admin, Owner | Active Org | List or create direct/shared-split cost allocation rules. |
| `/allocation-rules/reorder` | PUT | Analyst, Admin, Owner | Active Org | Update priority ordering of allocation rules. |
| `/allocation-rules/{id}` | PATCH, DELETE | Analyst, Admin, Owner | Active Org | Update rule pattern/targets (`FOR UPDATE`) or deactivate rule (`is_active=FALSE`). |
| `/billing/upload` | POST | Analyst, Admin, Owner | Active Org | Stream CSV to Blob first, queue `PENDING` batch (`restatement_mode` default `PRESERVE_EXISTING`), return **HTTP 202 Accepted**. |
| `/billing/jobs/{job_id}` | GET | Analyst, Admin, Owner | Active Org | Poll status and row counts in `ingestion_batches`. |
| `/billing/jobs/{job_id}/errors`| GET | Analyst, Admin, Owner | Active Org | Retrieve row validation errors from `ingestion_row_errors`. |
| `/billing/sync-cloud` | POST | Owner, Admin | Active Org | Trigger on-demand async sync of connected cloud accounts. |
| `/billing/revalue-fx` | POST | Owner, Admin | Active Org | Trigger controlled FX revaluation across bounded dates (`ORDER BY id ASC FOR UPDATE`). |
| `/costs/summary` | GET | All Roles | Active Org (PM: assigned; Finance Viewer: incl. aggregate unallocated total) | Aggregate allocated spend & net Unallocated Spend summary total. |
| `/costs/trends` | GET | All Roles | Active Org (PM: assigned; Finance Viewer: incl. aggregate unallocated total) | Time-series spend history joining `cloud_accounts` for provider. |
| `/costs/top-drivers` | GET | All Roles | Active Org (PM: assigned) | Highest cost resources for the active period. |
| `/costs/unallocated` | GET | Analyst, Admin, Owner *(Finance Viewer / PM -> 403)* | Active Org | Inspect individual unallocated billing lines and partial residuals. |
| `/costs/{id}/allocations` | PUT | Analyst, Admin, Owner *(Finance Viewer / PM -> 403)* | Active Org | Manually split/assign signed billing line across projects (`FOR UPDATE` locked). |
| `/budgets` | GET, POST | All (GET), Admin/Owner (POST) | Active Org (PM: `scope=PROJECT` assigned) | List budgets (currency from `organizations`) or create org/team/project budget.|
| `/budgets/{id}` | GET, PATCH, DELETE | All (GET), Admin/Owner (Mod) | Active Org (PM: `scope=PROJECT` assigned) | View, update amount/threshold (increments revision), or deactivate/delete budget. |
| `/alerts` | GET | All Roles | Active Org (PM: `scope=PROJECT` assigned) | List active/historical alerts (PMs strictly excluded from org/team alerts). |
| `/alerts/unread-count` | GET | All Roles | Active Org (PM: `scope=PROJECT` assigned) | Lightweight endpoint for desktop tray badge polling. |
| `/alerts/{id}/acknowledge` | PATCH | Analyst, Admin, Owner | Active Org | Acknowledge alert (DB trigger verifies org membership & role). |
| `/recommendations/ai` | GET | All Roles | Active Org (PM: `scope=PROJECT` assigned) | Fetch active advisory recommendations (PMs excluded from org/team recs). |
| `/recommendations/ai/history` | GET | All Roles | Active Org (PM: `scope=PROJECT` assigned) | Historical log of generated recommendations. |
| `/recommendations/ai/generate`| POST | Analyst, Admin, Owner | Active Org | Trigger new on-demand AI cost analysis run. |
| `/reports/export` | GET | All Roles | Active Org (PM: assigned) | Download CSV (formula-sanitized) or PDF cost report. |
| `/audit/logs` | GET | Owner | Active Org | Inspect immutable security governance audit trails. |
| `/jobs/logs` | GET | Owner, Admin | Active Org | Inspect active-org worker execution telemetry (`NULL` global logs excluded via command-specific RLS). |
| `/health` | GET | Public | None | Healthcheck endpoint reporting DB and app status. |

---

## 11. Background Jobs & Scheduled Processing Architecture

### 11.1 Architecture Selection: Dedicated Worker (APScheduler Crons + Crash-Safe DB Queue)
For v1, background processing uses a **single dedicated worker process** combining a **PostgreSQL-backed `SELECT ... FOR UPDATE SKIP LOCKED` ingestion queue** with an **APScheduler periodic timer** (for recurring syncs/evaluations and reaper ticks), cleanly decoupled from Uvicorn HTTP API workers:

```
+-----------------------------------+      +----------------------------------------+
| FastAPI Web API Container/Workers |      | Dedicated Background Worker Process    |
| (uvicorn --workers N)             |      | (python -m app.worker - 1 instance)    |
| Streams CSV -> Blob -> PENDING row|      | - SKIP LOCKED Ingestion Poller (5s)    |
+-----------------+-----------------+      | - Stale Heartbeat Reaper (60s/Startup) |
                  |                        | - APScheduler Periodic Cron Triggers   |
                  |                        +-------------------+--------------------+
                  +---------------------+----------------------+
                                        v
                      +----------------------------------------+
                      | Azure Database for PostgreSQL          |
                      | - ingestion_batches (Authoritative Queue)|
                      | - apscheduler_jobs (Cron Timers Only)  |
                      | - Session-level pg_advisory_lock       |
                      | - job_execution_logs                   |
                      +----------------------------------------+
```

**Why APScheduler's Job Store Is NOT Used as an Ingestion Task Queue:**
- APScheduler's PostgreSQL job store (`apscheduler_jobs`) stores opaque pickled timer schedules rather than tenant-scoped domain work state; it cannot participate atomically in foreign-key relationships, per-account unique concurrency guards (`uq_active_ingestion_per_account`), retry attempt counters, or chunked heartbeat tracking.
- **Authoritative Transactional Queue (`ingestion_batches`):** When `POST /billing/upload` arrives, the API first streams the validated CSV to Azure Blob Storage (obtaining `blob_uri`) and then commits a `status = 'PENDING'` row in `ingestion_batches` (deleting the orphan blob automatically if the DB insert fails or returns `HTTP 409 Conflict`). An optional `NOTIFY ingestion_ready` wakes the idle worker immediately, while PostgreSQL remains the durable source of truth across API/worker crashes.
- **Zero External Broker Overhead & Clean Scalability Path (v2):** Eliminates deploying RabbitMQ or Redis for v1 academic evaluation while allowing multiple horizontally scaled workers in v2 via `FOR UPDATE SKIP LOCKED` without changing database semantics.

### 11.2 Ingestion Dispatch, Scheduled Tasks & Crash Recovery
1. **Crash-Safe CSV Ingestion Poller (`job_process_ingestion_queue`):** Polls `ingestion_batches` every **5 seconds** (plus instant `NOTIFY ingestion_ready` wakeup) calling `SECURITY DEFINER` `fn_claim_next_ingestion_batch()` (`SELECT id FROM ingestion_batches WHERE status = 'PENDING' AND next_retry_at <= NOW() ORDER BY created_at ASC FOR UPDATE SKIP LOCKED LIMIT 1`), setting `status = 'PROCESSING'`, `attempt_count += 1`, `started_at = COALESCE(started_at, NOW())`, and `heartbeat_at = NOW()`. The worker streams CSV rows from `blob_uri` in `1,000`-row transactions (binding `SET LOCAL app.organization_id` per transaction), updating `heartbeat_at = NOW()` on every chunk commit before finalizing `status = 'COMPLETED'`.
2. **Stale Job Reaper & Bounded Retry (`job_reap_stale_ingestion_batches`):** Executes **immediately at worker startup** and every **60 seconds**. Scans `WHERE status = 'PROCESSING' AND heartbeat_at < NOW() - INTERVAL '5 minutes'` (indicating an OOM kill, container restart, or dropped connection):
   - If `attempt_count < max_attempts` (`3`): resets `status = 'PENDING'`, schedules exponential backoff `next_retry_at = NOW() + (attempt_count * INTERVAL '30 seconds')`, allowing safe idempotent resume (`line_identity_hash` upserts avoid duplicate rows).
   - If `attempt_count >= max_attempts`: marks `status = 'FAILED'`, writes `error_message` and `job_execution_logs`, automatically **releasing `uq_active_ingestion_per_account`** so the cloud account is never permanently blocked.
3. **Hourly Cloud Sync (`job_sync_cloud_accounts`):** Executes every 60 minutes (`coalesce=True`, `max_instances=1`). Queries active `LIVE_API` `cloud_accounts` in memory over a 72-hour sliding window and triggers revision-aware upserts without storing raw JSON payloads in Blob Storage.
4. **Hourly Budget & Anomaly Check (`job_evaluate_budgets_and_anomalies`):** Executes hourly and on-demand post-ingestion/revaluation. Runs `proc_evaluate_budgets` and z-score statistical anomaly detection.
5. **Daily Recommendation Scan (`job_generate_daily_recommendations`):** Runs daily at 02:00 UTC. Evaluates 30-day resource utilization metrics and refreshes advisory recommendations.
6. **Token Cleanup (`job_cleanup_expired_tokens`):** Runs daily at midnight UTC to purge expired refresh tokens from `refresh_tokens`.

### 11.3 Locking Split (Periodic Crons vs. Queue Workers) & Telemetry
- **Ingestion Queue Concurrency (`FOR UPDATE SKIP LOCKED` + Chunk Transactions):** Batch workers claim and heartbeat jobs in PostgreSQL without holding long session-level locks across multi-chunk imports, while `uq_active_ingestion_per_account` guarantees one active upload/sync per `(organization_id, cloud_account_id)`.
- **Periodic Scheduled Jobs (Session-Level Advisory Lock):** Because scheduled cloud syncs and AI evaluation sweeps span external HTTP calls and multiple chunked commits, periodic cron handlers acquire a dedicated non-pooled database connection and a **session-level advisory lock** (`SELECT pg_try_advisory_lock(:job_lock_id)`) wrapped in `try ... finally: SELECT pg_advisory_unlock(:job_lock_id)` (automatically released by PostgreSQL on worker crash/TCP disconnect).
- **External API Retries:** Transient HTTP calls to Azure/AWS/OpenAI retry up to 3 times with exponential backoff (2s, 4s, 8s) via `tenacity`.
- **Operational vs. Security Error Separation (`INSERT`-Only Worker Telemetry):** Failed job runs record an `INSERT` row (`status = 'FAILED'`, sanitized summary) in `job_execution_logs` (using `try ... finally:`, or an optional `db_admin`-owned `SECURITY DEFINER` finalizer if two-phase `STARTED -> FAILED` tracking is needed, since `UPDATE`/`DELETE` on `job_execution_logs` are revoked from `app_user`) and record `ingestion_batches.error_message` (while emitting full redacted stack traces to container stderr). Technical worker crashes never pollute the security governance `audit_logs` table, and `app_user` `SELECT` never returns `organization_id IS NULL` global telemetry rows.

---

## 12. Web and Desktop Client Architectures

### 12.1 Web Application (React + TypeScript)
- **Tooling:** Vite, React 18, TypeScript, Tailwind CSS, shadcn/ui.
- **State & Data Management:** TanStack Query (React Query) for server-state caching, automatic refetching, and query invalidation.
- **Visualization:** Recharts for responsive, interactive area, bar, and pie charts.
- **Authentication:** In-memory access token storage with secure HTTP-only refresh cookies (`SameSite=Strict` + `X-Requested-With` custom header validation). Automatic tenant switcher in the top navigation bar.

### 12.2 Windows Desktop Application (Tauri + React/TS)
- **Underlying Architecture:** Tauri v2 framework embedding Microsoft Edge WebView2 on Windows.
- **Backend Communication:** The desktop app communicates solely via HTTPS with the FastAPI cloud backend. **It does not bundle a local database or store cloud-provider credentials.**
- **Desktop-Specific Integrations:**
  - **System Tray:** Displays an icon with real-time status color badges:
    - 🟢 Green: All budgets below 80%.
    - 🟡 Yellow: Warning, at least one budget between 80% and 99%.
    - 🔴 Red: Critical, at least one budget exceeded 100%.
  - **Windows Toast Notifications:** Utilizes the Tauri notification API to emit native Windows toast notifications when budget thresholds or high-severity anomalies trigger.
  - **Background Worker:** A lightweight client-side polling timer (runs every 15 minutes when minimized) querying `/api/v1/alerts/unread-count` to update the badge and toast engine without loading full dashboards into memory.
- **Offline Resiliency:** Displays cached snapshot metrics when network connectivity drops, marked clearly as `Offline - Last updated [Timestamp]`. Write actions (uploads, config changes) are disabled while offline.

---

## 13. AI Functionality & Safety Restrictions

### 13.1 Explicit Provider Configuration & Data Handling Boundaries
AI provider routing is strictly explicit via backend configuration (`AI_PROVIDER=azure_openai | openai | disabled`, `AI_FALLBACK_PROVIDER=none | openai`). The system **never** silently redirects financial telemetry to an external vendor without operator opt-in:

1. **Primary Mode (`AI_PROVIDER=azure_openai`):**
   - Uses Azure OpenAI deployment (e.g., `gpt-4o-mini` or `gpt-35-turbo`, verified against active Azure region quota before deployment).
   - **Data Handling:** Requests remain within the configured Azure OpenAI resource endpoint and subscription boundary, subject to Microsoft Azure Product Terms (terms to be verified against the active Azure account prior to live billing uploads).
2. **Explicit Opt-In Fallback (`AI_FALLBACK_PROVIDER=openai`):**
   - Activated *only* when Azure OpenAI quota is unavailable AND the operator explicitly supplies `OPENAI_API_KEY` and sets `AI_FALLBACK_PROVIDER=openai`.
   - **Data Handling:** Aggregated prompt payloads leave the Azure infrastructure boundary and transmit over HTTPS to OpenAI's public API endpoints, governed by OpenAI's API data-usage and retention policies (subject to verification before enabling).
3. **Deterministic Local Heuristic Mode (`AI_PROVIDER=disabled` or unconfigured fallback):**
   - When no external AI provider is configured or reachable, the recommendation engine executes local rule-based heuristics (e.g., flagging idle 0-usage disks, sustained >30% spend spikes, and unallocated spend ratios) with zero external network transmission.

**Data Minimization Principle (All External Modes):** Prompts transmit strictly aggregated service totals, generic SKU identifiers (`Standard_D4s_v5`, `db.t3.medium`), and variance percentages. Cloud credentials, subscription/account IDs, internal tag values containing customer identifiers, and user PII are stripped prior to prompt assembly.

### 13.2 Safety Rules and Hard Restrictions
> [!IMPORTANT]
> **Advisory-Only Enforcement:**
> 1. The application contains **zero cloud-write SDK permissions**. The service principal and IAM role credentials granted to the app are strictly read-only (`Reader`, `ce:GetCostAndUsage`). Even if the AI model generated code or instructions to stop an instance, the system lacks the technical capability to execute it.
> 2. Every AI recommendation UI card displays:
>    - Proposed Action (e.g., "Downscale unattached Azure Managed Disk from Premium SSD to Standard HDD").
>    - Estimated Monthly Savings (e.g., "₹ 2,400 / month" — illustrative synthetic example).
>    - Metric Rationale ("Resource has had 0 IOPS over the past 21 days").
>    - Mandatory Disclaimer: *"Advisory Only — Manual engineering review required in the respective cloud console."*

---

## 14. Azure Deployment Architecture & Power BI Integration

### 14.1 Azure Deployment Blueprint (`PLANNED` / `UNVERIFIED` — Pending Official Pricing & Offer Verification)
All production cloud components target Microsoft Azure services. **No Azure prices, free-tier quotas, or Azure for Students / Free Account offer eligibility claims are assumed or verified in this specification.** Current pricing and offer eligibility **MUST be verified against official Microsoft terms for the exact target Azure region, SKU, and subscription account prior to provisioning:**

| Component | Target Azure Service | Target SKU / Tier Option (`PLANNED`) | Verification Status & Pre-Provisioning Check (`UNVERIFIED`) |
|---|---|---|---|
| **Application Host** | Azure App Service (Linux) | `B1` (Basic) or `F1` (Free) *(check VNet / TLS support)* | **`PLANNED` / `UNVERIFIED`:** Verify regional `B1` vs `F1` availability, daily CPU limits, VNet Integration tier requirements, and student/free-tier eligibility on official Azure App Service pricing before provisioning. |
| **Relational DB** | Azure Database for PostgreSQL | Flexible Server (`Standard_B1ms` Burstable, PG 15/16+) | **`PLANNED` / `UNVERIFIED`:** Verify current hourly compute, storage/backup rates, PG 15/16 availability, and any 12-month free-tier or Azure for Students coverage against official Azure PostgreSQL pricing. |
| **Object Storage**| Azure Blob Storage | `Standard Hot LRS` | **`PLANNED` / `UNVERIFIED`:** Verify per-GB capacity, transaction/SAS operation billing, and student credit coverage in target region. |
| **Email Service** | Azure Communication Services | Email Service | **`PLANNED` / `UNVERIFIED`:** Verify sender domain verification rules, regional availability, and whether free/trial email volume exists under the active subscription offer. |
| **AI Engine** | Azure OpenAI Service | Standard Pay-As-You-Go | **`PLANNED` / `UNVERIFIED`:** Verify regional model availability, token rates, and gated quota approval before enabling (`AI_PROVIDER=disabled` deterministic heuristic mode incurs zero Azure OpenAI usage charges). |
| **Secrets Mgmt** | Azure Key Vault | Standard | **`PLANNED` / `UNVERIFIED`:** Verify per-operation charges vs student credit coverage (`CREDENTIAL_ENCRYPTION_KEY` local AES-GCM-256 demo fallback avoids Key Vault dependency in offline academic evaluation). |

#### Official Pricing, Free-Tier & Licensing Verification Checklist (`PLANNED` / `UNVERIFIED`)
Prior to provisioning live cloud resources or grading deliverables with cloud services, verify all assumptions against official vendor sources:
- [ ] **Azure Pricing Calculator & Retail Rates** (`https://azure.microsoft.com/pricing/` and Azure Pricing Calculator): Confirm exact SKU rates, currency (`INR` / `USD`), backup storage charges, and outbound bandwidth in the chosen deployment region (e.g., `Central India` vs `East US`).
- [ ] **Azure Free Account & Azure for Students Terms** (`https://azure.microsoft.com/free/` and `https://azure.microsoft.com/free/students/`): Confirm subscription offer type, institutional verification, remaining credit balance, expiration rules, service exclusions, and spending caps.
- [ ] **PostgreSQL & App Service Network/SKU Matrix:** Confirm minimum Azure App Service tier supporting VNet Integration / Private Endpoint connectivity to Azure Database for PostgreSQL Flexible Server in the chosen region.
- [ ] **Azure PostgreSQL Flexible Server Role Privileges (`NOSUPERUSER BYPASSRLS`, `LOGIN` / `NOLOGIN`) & Fallback (`PLANNED` / `UNVERIFIED`):** Verify on live provisioning whether the managed PostgreSQL Flexible Server admin (`azure_pg_admin`) permits creating custom `db_admin` roles with `NOSUPERUSER BYPASSRLS` plus `NOLOGIN` (`pbi_viewer_group`) and per-tenant `LOGIN` (`pbi_org_<slug>`) roles as specified in Sections 8.4–8.5 and 14.2. **Documented Fallback if Restricted (`PLANNED` / `UNVERIFIED`):** If `BYPASSRLS` cannot be delegated to a separate secondary role on the provisioned Azure Flexible Server instance, retain `azure_pg_admin` exclusively as the migration/view-owner role (using `azure_pg_admin` ownership + `security_barrier = true` + `current_user` filtering on the four `view_pbi_*` views—or dedicated per-org reporting views—while keeping runtime `app_user` strictly `NOBYPASSRLS` and never using `azure_pg_admin` in FastAPI HTTP/worker pools). Furthermore, because `FORCE ROW LEVEL SECURITY` applies even to table owners lacking `BYPASSRLS`, if the view-owner role itself lacks `BYPASSRLS` on the provisioned instance, explicit owner-role `SELECT` RLS policies (or removing `FORCE ROW LEVEL SECURITY` strictly for that table-owner path while preserving `ENABLE ROW LEVEL SECURITY` and `NOBYPASSRLS` on `app_user`) **MUST** be defined and tested against PostgreSQL—otherwise owner-rights `view_pbi_*` views querying `FORCE`-RLS base tables would return zero rows.
- [ ] **Microsoft Power BI Licensing Terms** (`https://powerbi.microsoft.com/pricing/`): Verify current official Microsoft Power BI Desktop local authoring/viewing licensing terms (`PLANNED` / `UNVERIFIED`) for offline `.pbix` evaluation, and verify Pro / Premium / Fabric licensing requirements before adding any optional `app.powerbi.com` cloud workspace publishing post-v1.
- [ ] **AWS Cost Explorer API Pricing** (`https://aws.amazon.com/aws-cost-management/aws-cost-explorer/pricing/`): Verify live Cost Explorer per-request charges in the target AWS payer account region prior to enabling `LIVE_API` syncs.

### 14.2 Power BI Integration (Option C Deliverable Specification)
To satisfy the university analytics mandate securely and without provisioning Power BI Embedded capacities:
- **Architecture:** Standalone Power BI Desktop `.pbix` analytical report delivered alongside the repository.
- **Selected Connection Mode for v1 — Import Mode:**
  - **Rationale:** Import Mode loads reporting views into Power BI's in-memory VertiPaq engine. This guarantees sub-second visual slicing, full DAX time-intelligence capabilities, zero continuous query load on the operational PostgreSQL server, and allows university examiners to inspect the interactive `.pbix` report locally (`PLANNED` / `UNVERIFIED` pending Power BI Desktop licensing verification in Section 14.1) without needing live firewall access to the Azure database.
- **Driver, TLS & Licensing Verification Prerequisites:**
  - Power BI Desktop for Windows (**local desktop authoring/viewing licensing assumptions are `PLANNED` / `UNVERIFIED` until checked against official Microsoft Power BI licensing terms in Section 14.1**).
  - Npgsql `.NET Data Provider` (or PostgreSQL ODBC driver) on the authoring machine.
  - PostgreSQL TLS enforced (`sslmode=require` / `verify-full` with DigiCert Global Root G2 CA).
- **Definitive Power BI Security & Tenant-Isolation Specification (`PLANNED` / `UNVERIFIED`):**
  1. **View Ownership & Execution Model:** All four Power BI reporting views (`view_pbi_monthly_cost_summary`, `view_pbi_daily_cost_details`, `view_pbi_budget_status`, `view_pbi_org_dimensions`) are **owned by `db_admin`** (`NOSUPERUSER BYPASSRLS`). Rather than `SECURITY DEFINER` function syntax, PostgreSQL views execute using **view-owner privileges (`security_invoker = false`, PostgreSQL default) with `WITH (security_barrier = true)`** (explicitly contrasting with `view_monthly_cost_summary`, which uses `security_invoker = true` for `app_user`).
  2. **1:1 Tenant Principal Mapping & Filtering:** Table `pbi_tenant_principals` enforces `db_role_name PRIMARY KEY` and `organization_id UNIQUE`, mapping each PostgreSQL authenticated session role `current_user` (`pbi_org_<slug>`) to strictly one `organizations.id`. Every CTE and query branch in all four `view_pbi_*` views filters deterministically via `JOIN pbi_tenant_principals ptp ON ptp.organization_id = <row>.organization_id AND ptp.db_role_name = current_user`. `WITH (security_barrier = true)` prevents leaky optimizer pushdown/error-oracle probes below this tenant predicate, but **`SECURITY BARRIER` alone is NEVER a tenant-isolation control**—isolation relies on combining privilege revocation, unspoofable `current_user`, and `security_barrier = true` together.
  3. **Exclusive View Grants & Base-Table / App-View Denial:** Views are owned by `db_admin` and granted strictly as `SELECT` to `pbi_viewer_group` (`NOLOGIN`) after `REVOKE ALL FROM PUBLIC`. Each tenant login role `pbi_org_<slug>` (`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS INHERIT`) holds membership **only** in `pbi_viewer_group` and has **zero privileges** on `PUBLIC` schema objects, all 23 base tables (`cost_records`, `cost_allocations`, `budgets`, `pbi_tenant_principals`, `users`, `refresh_tokens`, `password_reset_tokens`, `organization_invitations`, `cloud_accounts`, `audit_logs`, etc.), and `view_monthly_cost_summary`. Similarly, `app_user` receives **active-org `SELECT`-only** access on `pbi_tenant_principals` (`INSERT`, `UPDATE`, `DELETE` denied), and `pbi_org_<slug>` cannot execute `SET ROLE` to `db_admin`, `app_user`, or sibling `pbi_org_<other>` roles.
  4. **Administrative Provisioning, Rotation & Revocation Lifecycle (`db_admin` Exclusively):**
     - *Provisioning:* Run strictly as **`db_admin`** (never `app_user`) when Power BI reporting is enabled for an organization: creates `pbi_org_<slug>` with a cryptographically random password, revokes default public/table grants, grants `pbi_viewer_group`, inserts the 1:1 row into `pbi_tenant_principals`, stores/delivers credentials via Azure Key Vault, and logs `PBI_PRINCIPAL_PROVISIONED` to `audit_logs`.
     - *Rotation:* Executed strictly as **`db_admin`** at least every 90 days (or immediately upon staff offboarding / suspected leak) via `ALTER ROLE pbi_org_<slug> WITH PASSWORD ...`, active session termination (`pg_terminate_backend` where `usename = 'pbi_org_<slug>'`), `.pbix` credential update, and `audit_logs` event `PBI_CREDENTIAL_ROTATED`.
     - *Revocation:* Executed strictly as **`db_admin`**: `REVOKE pbi_viewer_group FROM pbi_org_<slug>; ALTER ROLE pbi_org_<slug> NOLOGIN;`, terminates active sessions via `pg_terminate_backend`, deletes/deactivates the `pbi_tenant_principals` mapping row, and records `PBI_PRINCIPAL_REVOKED` in `audit_logs`, blocking any further refreshes from external `.pbix` files.
  5. **TLS & Firewall Restrictions:** PostgreSQL enforces TLS (`sslmode=require` / `verify-full` with DigiCert Global Root G2 CA); `pbi_org_<slug>` connections require encrypted transport.
  6. **Planned Negative Isolation & Reconciliation Tests (`PLANNED` / `UNVERIFIED`):** Layer 2 tests in `database/tests/002_tenant_isolation.sql` and `database/tests/003_allocation_integrity.sql` must verify cleanly against live PostgreSQL that:
     - `pbi_org_alpha` cannot retrieve `Org Beta` data from any of the four `view_pbi_*` views (even with explicit `WHERE organization_id = '<org_beta_uuid>'` or division-by-zero `SECURITY BARRIER` probes -> `0` rows, zero leaked errors).
     - `pbi_org_alpha` receives `permission denied` on direct queries against base tables and `view_monthly_cost_summary`.
     - `pbi_org_alpha` cannot impersonate another org (`SET ROLE pbi_org_beta`, `SET ROLE app_user`, `SET ROLE db_admin`, or mutating `pbi_tenant_principals` fails with `permission denied`), and `app_user` itself cannot `INSERT`, `UPDATE`, or `DELETE` `pbi_tenant_principals`.
     - `SUM(spend_amount)` across `view_pbi_daily_cost_details` reconciles exactly against `SUM(cost_records.converted_cost_amount)` across fully allocated, partially allocated, unallocated, and negative credit/refund rows.
- **Strict Database Network Security:**
  - **Do NOT enable "Allow public access from any Azure service" (`0.0.0.0`).** Broad access allows any Azure tenant's compute resources to reach port 5432.
  - **Backend Access:** Connect Azure App Service to PostgreSQL via Private Endpoint / VNet Integration, or narrowly scoped firewall rules restricted strictly to the App Service's explicit outbound static IP addresses.
  - **Power BI Authoring Access:** When refreshing the `.pbix` model from Azure PostgreSQL, create a temporary, narrowly scoped `/32` firewall rule for the specific developer IP address over TLS, and remove the rule once data refresh is complete.
- **Report Dashboards Included in `.pbix`:**
  - Executive Cost Decomposition Tree (drilling Org -> Team -> Project -> Service, including Unallocated Spend).
  - Variance waterfall chart highlighting month-over-month cost drivers.
  - Tag hygiene scorecard identifying untagged resources causing attribution gaps.

---

## 15. Expected Scale, Performance Targets & Trade-Offs

### 15.1 Design Scale Bounds
- **Organizations:** 5 to 20 tenants.
- **Users:** 5 to 20 users per tenant.
- **Cloud Accounts:** Up to 10 accounts per organization.
- **Data Volume:** Up to 100,000 normalized cost lines per month per organization (provisional planning estimate: ~35–50 MB/month including composite indexes and `cost_allocations`).

### 15.2 Architectural Trade-Off Analysis

| Architectural Decision | Chosen Approach | Alternative Considered | Justification & Trade-Off |
|---|---|---|---|
| **Backend Framework** | Python + FastAPI | .NET / ASP.NET Core | **Chosen:** Richer data/statistical libraries (`pandas`, `scikit-learn`, `numpy`) for anomaly detection; native async performance; rapid student development velocity.<br>**Trade-off:** .NET has stronger compile-time type safety across enterprise stacks, but added no code-sharing benefits given our Tauri/TS desktop architecture. |
| **Cost Attribution Model** | Dedicated `cost_allocations` (1:N) | Nullable `project_id` on `cost_records` | **Chosen:** Supports multi-project shared-cost percentage splits, rounding reconciliation, and eliminates invalid `ON DELETE SET NULL` on NOT NULL composite tenant FKs.<br>**Trade-off:** Queries join `cost_allocations` to `cost_records`, mitigated cleanly via composite indexes and `view_monthly_cost_summary`. |
| **Desktop Framework** | Tauri (Rust + WebView2) | Electron | **Chosen:** Tauri produces tiny binaries (~10 MB vs. 120 MB+ in Electron) and uses < 50 MB RAM, making background tray monitoring feasible on resource-constrained machines.<br>**Trade-off:** Rust toolchain required during desktop compilation. |
| **Background Engine** | Crash-Safe DB Queue (`SKIP LOCKED`) + Single-Process APScheduler Crons | Celery + RabbitMQ / Azure Functions | **Chosen:** `ingestion_batches` provides transactional ACID queueing with heartbeats and stale-job reclamation without external brokers; APScheduler handles periodic timers in a single worker guarded by session advisory locks.<br>**Trade-off:** Multi-worker horizontal queue scaling is straightforward in v2 via `FOR UPDATE SKIP LOCKED`, though v1 runs one worker process. |
| **Billing Granularity** | Aggregated Daily API + CSV | AWS CUR / Azure Blob Export | **Chosen:** API-based ingestion (Cost Explorer & Cost Management) and CSV uploads are immediate, requiring zero complex S3/Blob event queues.<br>**Trade-off:** CUR exports capture sub-hourly granularity, which is deferred to v2. |
| **Power BI Architecture** | Option C (Separate PBIX in Import Mode) | Power BI Embedded / DirectQuery | **Chosen:** Eliminates heavy Azure dedicated capacity costs, enables offline examiner `.pbix` evaluation, and enforces strict firewall boundaries.<br>**Trade-off:** Reports reflect data as of the latest Power BI Import refresh. |

---

## 16. Out-of-Scope Features & v1 Core vs. Stretch Classification

### 16.1 v1 Core vs. Stretch Scope (`PLANNED`)

| Scope Tier (`PLANNED` / `UNVERIFIED`) | Included Modules & Capabilities | Delivery / Fallback Expectation |
|---|---|---|
| **Core (v1 Essential Scope)** | Authentication & 5-role RBAC; Multi-tenant Organizations; CSV & Synthetic Ingestion (`ingestion_batches` DB queue); Cost Allocation Engine (`cost_allocations`); Budgets, Alerts & Anomaly Detection; React + TypeScript Web Dashboard; Power BI `.pbix` Import Mode deliverable (`view_pbi_*` + `pbi_org_<slug>`); Immutable `audit_logs`. | Mandatory core deliverable for primary academic & architectural evaluation (runs cleanly end-to-end offline/locally with PostgreSQL + synthetic data). |
| **Stretch (v1 Optional / Deferred If Constrained)** | Tauri Windows Desktop Client (system tray & toast notifications); Live AWS Cost Explorer & Azure Cost Management API sync (`LIVE_API`); Azure OpenAI advisory integration; Azure Communication Services transactional email. | All stretch components are **`PLANNED` / `UNVERIFIED`**; core workflows remain fully operational without them via Web UI alerts, CSV/synthetic datasets, and `AI_PROVIDER=disabled` deterministic heuristics. |

### 16.2 Explicitly Out-of-Scope Features (v1)

To protect delivery timelines and prevent academic scope creep, the following are explicitly deferred:
1. **Google Cloud Platform (GCP):** Reserved for future versions (v2+); **not supported in v1** schema constraints or ingestion pipelines.
2. **Mobile Apps:** No iOS or Android native clients.
3. **Automated Resource Manipulation:** AI and backend will never stop, terminate, or resize VMs/databases.
4. **Real-Time Dynamic Currency Arbitrage:** Currency conversion uses configurable/static rate tables (`exchange_rates`); live forex API streaming is out of scope.
5. **Commercial SaaS Stripe/Payment Billing:** The application does not charge users subscription fees.
6. **Slack / Microsoft Teams Webhook Integrations:** Deferred to v2.
7. **Sub-Hourly / Real-Time Streaming Ingestion:** Cloud billing is naturally batched in daily increments.

---

## 17. Assumptions, Limitations & Unresolved Questions

### 17.1 Assumptions
1. **Cloud Billing Delays:** It is assumed and accepted that cloud provider billing APIs report data with a 12 to 48-hour delay. "Real-time" refers to instantaneous reporting of whatever data the cloud provider has published.
2. **Academic Cloud Credits & Licensing (`PLANNED` / `UNVERIFIED`):** It is assumed the university project will be evaluated either locally with synthetic datasets or hosted on a qualifying Azure account; **all Azure pricing, free-tier availability, Azure for Students offer eligibility, and Power BI Desktop / workspace licensing assumptions remain `PLANNED` / `UNVERIFIED` until verified against official Microsoft terms (Section 14.1)**.
3. **Primary Demo Independence:** The basic university demo does not require live cloud accounts or real cloud spending.
4. **Immutable Reporting Currency per Org:** `organizations.default_currency` is assumed fixed once financial records/budgets are created (bulk currency migration is out of scope for v1).
5. **Standardized UTC Billing Boundaries:** All billing dates, scheduled background jobs, and monthly/quarterly budget periods operate strictly in **UTC** (`TIMEZONE 'UTC'`).

### 17.2 Limitations
1. **Tauri Windows WebView2 Dependency:** The desktop application requires Windows 10 (1903+) or Windows 11 with the Evergreen WebView2 Runtime pre-installed.
2. **AWS API Cost (`PLANNED` / `UNVERIFIED`):** Repeated on-demand polling of AWS Cost Explorer incurs per-request provider charges (**unverified — verify live official AWS Cost Explorer pricing in target account region prior to enabling live syncs**); the software mitigates this with daily caching and offline `SYNTHETIC`/`CSV_ONLY` modes.
3. **Composite-Dimension Deduplication Fidelity (`DIMENSION_AGGREGATED`):** Sources lacking a genuine provider-guaranteed unique line ID (including generic billing CSVs and Azure Cost Management Query API responses) use deterministic `DIMENSION_AGGREGATED` canonical hashing rather than fragile row-order sequence numbers; exact line-level deduplication requires genuine provider-supplied line IDs (`PROVIDER_ID_EXACT`). Under default `restatement_mode = 'PRESERVE_EXISTING'`, separate CSV batches conflicting on existing `DIMENSION_AGGREGATED` records are rejected safely into `ingestion_row_errors` rather than silently overwriting earlier totals.
4. **Custom-GUC Application RLS Trust Boundary:** Because FastAPI/worker connections share a single `app_user` DB credential, `SET LOCAL app.organization_id` is an application-asserted context rather than an independent DB identity. While it stops accidental missing `WHERE` bugs and pooled-session leakage (`is_local=true`), compromise of `app_user` credentials or arbitrary SQL execution could overwrite custom GUCs; v1 mitigates this via JWT/membership verification, parameterized `asyncpg` queries, and RBAC guards, while stronger per-tenant DB identities or HMAC-signed DB contexts are noted for v2 hardening (§ 8.4).

### 17.3 Unresolved Decisions & External Dependencies
1. **Academic Submission Rubric & Deadline:** Exact university formatting requirements for the written report, formal submission deadline, and final code-archive packaging (pending publication by your academic department).
2. **Official Azure Pricing, Free-Tier, Students Offer & Power BI Licensing Verification:** Final verification against official Microsoft sources listed in Section 14.1 (`Azure Pricing Calculator`, `Azure Free Account`, `Azure for Students`, `Power BI Pricing`) plus Azure Communication Services sender domain verification and regional Azure OpenAI quota approval prior to live Azure provisioning.
3. **AWS Cost Explorer Live API Rate Verification:** Verification of current AWS Cost Explorer API request rates in target account region prior to connecting live AWS accounts.

---

## 18. Acceptance Criteria (Layer 1 Gate) & Planned Acceptance Test Suite

### 18.1 Planned Acceptance Test Specifications (`PLANNED` / `UNVERIFIED`)
> *Note: Implementation has not started. All tests below specify mandatory `PLANNED` Layer 2 verification suites executed against `database/tests/*.sql` and backend `pytest`; none have been run yet.*

1. **Negative Billing Lines (Credits, Refunds & Adjustments):**
   - Ingest positive usage lines alongside negative credit/refund lines (`-250.00` partially allocated, `-45.00` unallocated).
   - Verify sign-aware largest-remainder `TRUNC(..., 4)` rounding (`-10.0001` split 50/50 -> `-5.0001` + `-5.0000`) and verify DB trigger `trg_validate_cost_allocations_sum` rejects mismatched-sign allocations (positive split on negative record) or magnitudes exceeding `ABS(converted_cost_amount)`.
   - Verify `view_monthly_cost_summary` and `view_pbi_daily_cost_details` retain negative unallocated residuals (`HAVING ... <> 0`) and `proc_evaluate_budgets` computes net spend accurately.
2. **FX Snapshot Integrity Trigger & Audited Revaluation (`trg_validate_cost_record_fx_snapshot`):**
   - Attempt direct/simulated inserts or updates referencing a foreign org's `exchange_rate_id`, wrong currency pair, mismatched `exchange_rate` / `exchange_rate_date` / `exchange_rate_source`, expired FX rate (`expires_at < billing_date`), or miscalculated `converted_cost_amount != ROUND(original * rate, 4)` and assert database trigger rejection.
   - Verify `trg_protect_referenced_fx_rates` blocks modifying `rate`/`effective_date` or setting `expires_at` earlier than referenced `billing_date` rows, while controlled `POST /api/v1/billing/revalue-fx` atomically updates snapshot fields, `content_hash`, and dependent `cost_allocations` with `FX_REVALUATION` audit logging.
3. **Cross-Batch `DIMENSION_AGGREGATED` Conflict Preservation & Multi-Page `LIVE_API` Safety:**
   - Upload an initial `$120.00` CSV batch lacking `provider_line_item_id`, then upload a partial `$30.00` CSV sharing the same dimension key under default `restatement_mode = 'PRESERVE_EXISTING'`: assert `$120.00` remains intact (`cost_records` uncorrupted), `conflict_skipped_rows` increments, and `ingestion_row_errors` logs `DIMENSION_AGGREGATED_CROSS_BATCH_CONFLICT`.
   - Re-upload an explicit replacement batch with `restatement_mode = 'REPLACE_EXISTING_DIMENSIONS'` and verify authorized atomic replacement + `audit_logs` provenance + allocation recalculation.
   - Simulate a 3-page `LIVE_API` sync returning identical dimensions across pages 1 and 2 and assert full in-memory pre-aggregation before DB commit; simulate failure on page 3 and assert transaction abort with zero partial aggregates written.
4. **Power BI Partial & Residual Reconciliation (`view_pbi_daily_cost_details` & `view_pbi_monthly_cost_summary`):**
   - Populate one org with a fully allocated record (`60/40`), a partially allocated record (`60%` allocated / `40%` residual), a `0%`-allocated record, and a partially allocated negative credit.
   - Assert separate `'Unallocated Spend'` rows appear with exact residuals and `SUM(spend_amount)` / `SUM(total_spend)` equals `SUM(cost_records.converted_cost_amount)`.
5. **Crash-Safe Ingestion Upload & Stale Worker Recovery:**
   - Simulate worker kill (`SIGKILL`) mid-import leaving `status = 'PROCESSING'` and stale `heartbeat_at < NOW() - 5 minutes`; verify startup/60s reaper re-queues `PENDING` and completes idempotently via `line_identity_hash`.
   - Exhaust `max_attempts` on a corrupt batch and assert transition to `FAILED` releases `uq_active_ingestion_per_account` cleanly.
   - Simulate DB `409 Conflict` / failure during `POST /api/v1/billing/upload` and assert uploaded Blob object is deleted cleanly (zero orphan `PENDING` DB rows without blobs).
6. **Application DB Role (`app_user`) Category-Aware 23-Table RLS & Trust-Boundary Verification (`database/tests/002_tenant_isolation.sql`):**
   - Execute as `app_user` (`NOSUPERUSER NOBYPASSRLS`) validating all required category behaviors rather than a blanket zero-row assumption:
     1. **Missing Both Contexts (`app.organization_id` & `app.user_id` unset/`NULL`):** Ordinary tenant tables (`teams`–`ai_recommendations`, `organization_invitations`, `pbi_tenant_principals`) default-deny (`0` rows on `SELECT`; policy violation on writes); `organizations`/`users`/`organization_memberships`/`refresh_tokens`/`audit_logs`/`job_execution_logs` return `0` rows on `SELECT`; `password_reset_tokens` enforces direct deny-all (`USING (FALSE)`); `exchange_rates` permits `SELECT` strictly on global (`organization_id IS NULL`) reference rows while rejecting writes.
     2. **Valid `app.user_id` Without `app.organization_id`:** Pre-org discovery reads succeed strictly for own `organizations`, own `users` profile, own `organization_memberships` (`/api/v1/auth/organizations`), and own `refresh_tokens`, while unrelated users and ordinary tenant tables remain default-denied.
     3. **Valid `app.organization_id` Context:** Reads/writes succeed for active-org tenant records, org co-members, org+global `exchange_rates`, and active-org `pbi_tenant_principals` (`SELECT` only).
     4. **Cross-Tenant Reads/Writes & Restricted Write Tables:** Bound to `'<org_1>'`, targeting `'<org_2>'` yields `0` rows on `SELECT` and rejects `INSERT`/`UPDATE`/`DELETE`; additionally asserts **`app_user` receives permission/policy rejection attempting `INSERT`, `UPDATE`, or `DELETE` on `pbi_tenant_principals`** (even for `'<org_1>'`!) and `UPDATE`/`DELETE` on `job_execution_logs` & `audit_logs`.
     5. **Global FX Read vs. Org-Only FX Write (`exchange_rates`):** `app_user` reads `organization_id IS NULL` global rates across states and manages overrides solely for `organization_id = <active_org>`, failing writes against global `NULL` rates.
     6. **Pre-Organization Auth & Invitation Flows (`SECURITY DEFINER` Helpers):** `fn_register_user_and_org`, `fn_auth_lookup_user_by_email`, `fn_rotate_refresh_token`, `fn_create/consume_password_reset_token`, and `fn_accept_org_invitation` work cleanly without prior `app.organization_id`, while direct `app_user` table access on `password_reset_tokens` fails.
     7. **Global Log Isolation (`audit_logs` & `job_execution_logs`):** `app_user` worker telemetry `INSERT` with `organization_id IS NULL` succeeds when permitted, **but `app_user` `SELECT` (whether with unset `app.organization_id` or bound to `'<org_1>'`) MUST return ZERO `organization_id IS NULL` global rows** on both `audit_logs` and `job_execution_logs` (confirming command-specific policies prevent `FOR ALL` permissive-OR leaks).
     8. **Pool Reset & Custom-GUC Limitation Evaluation:** Confirm `COMMIT`/`ROLLBACK` clears `SET LOCAL` across pooled connections; evaluate raw-SQL custom-GUC mutation on raw `app_user` and verify compensating API `X-Organization-Id` rejection (`HTTP 403`) + `asyncpg` parameterized statement protection against injected `set_config`.
7. **Database View Execution Security & Comprehensive Power BI Negative Isolation Tests (`view_monthly_cost_summary` & all four `view_pbi_*` views):**
   - Verify `app_user` querying unfiltered `SELECT * FROM view_monthly_cost_summary` enforces `app.organization_id` via `security_invoker = true` (`0` rows for Org Beta when bound to Org Alpha; `0` rows when unset).
   - Connect as `pbi_org_alpha` and assert ALL mandatory Power BI negative controls:
     1. `Org Alpha` cannot retrieve `Org Beta` data across all four `view_pbi_*` views (`0` rows).
     2. `pbi_org_alpha` cannot query any of the 23 base tables (`cost_records`, `cost_allocations`, `budgets`, `pbi_tenant_principals`, `users`, `audit_logs`, etc. -> `permission denied`).
     3. `pbi_org_alpha` cannot query `view_monthly_cost_summary` (`permission denied`).
     4. `pbi_org_alpha` cannot impersonate another organization (`SET ROLE pbi_org_beta`, `SET ROLE app_user`, `SET ROLE db_admin`, or mutating `pbi_tenant_principals` -> `permission denied`; unmapped login returns `0` rows), and `app_user` cannot mutate `pbi_tenant_principals`.
     5. Explicit cross-tenant filters (`WHERE organization_id = '<org_beta_uuid>'`) and `SECURITY BARRIER` leaky division-by-zero oracle probes (`1 / CASE WHEN organization_id = '<org_beta_uuid>' THEN 0 ELSE 1 END`) return `0` rows without throwing leakage errors; rotated/revoked credentials immediately reject connection refreshes.
8. **Standardized Password-Reset Flow, Pre-Org Header Exemptions & Finance Viewer Boundaries:**
   - Exercise full single-use recovery flow exclusively across `POST /api/v1/auth/password-reset/request` and `POST /api/v1/auth/password-reset/confirm` (SHA-256 hash verification, 15-minute expiry check, single-use `used_at` rejection on replay, and automatic revocation of active `refresh_tokens`).
   - Verify `GET /api/v1/auth/organizations`, `POST /api/v1/organizations/invitations/accept`, and `POST /api/v1/auth/logout` succeed with valid JWT and **without** `X-Organization-Id`, while mismatched-user invite acceptance fails.
   - Verify `FINANCE_VIEWER` receives aggregate Unallocated Spend totals in `/api/v1/costs/summary` but gets `HTTP 403 Forbidden` on `GET /api/v1/costs/unallocated` and `PUT /api/v1/costs/{id}/allocations`.
9. **Historical Alert Attribution & Stale FX Override Expiry:**
   - Have an analyst acknowledge an alert (`is_acknowledged = TRUE`), remove them from `organization_memberships`, and assert subsequent metadata updates succeed while assigning a departed/unauthorized `acknowledged_by` or flipping `is_acknowledged` (`FALSE -> TRUE`) fails trigger checks, and inconsistent `is_acknowledged`/`acknowledged_by` pairs fail `CHECK`.
   - Assert active org FX override supersedes newer global rates while `expires_at IS NULL` or `>= billing_date`, and verify `PATCH /api/v1/exchange-rates/{id}` expires the override cleanly so subsequent dates fall back deterministically to active global rates.
10. **URL Path Organization ID vs. `X-Organization-Id` Mismatch Enforcement (`PLANNED`):**
   - Authenticate a multi-org user holding membership in both Org 1 and Org 2, set header `X-Organization-Id: <org_1_uuid>`, and request `/api/v1/organizations/<org_2_uuid>/members` or `/api/v1/organizations/<org_2_uuid>/invitations`.
   - Assert the backend immediately rejects the request with **`HTTP 403 Forbidden`** and writes an immutable `ORG_PATH_HEADER_MISMATCH` record to `audit_logs` under the validated active context (`organization_id = <org_1_uuid>`, `user_id = :jwt_user_id`), returning zero Org 2 data.

### 18.2 Layer 1 Sign-Off Checklist

Before Layer 1 is signed off by the user and Layer 2 begins, the system design requires formal approval of:
- [ ] **Problem, 5-Role RBAC & Standardized Auth Surface:** Complete FinOps problem statement, 5 organization roles, backend RBAC matrix (Project Manager `scope = 'PROJECT'` isolation, Finance Viewer aggregate unallocated summaries with `HTTP 403` on line-level `/costs/unallocated`, pre-org `X-Organization-Id` exemptions, URL path `{id}` vs. `X-Organization-Id` mismatch `403` + `audit_logs`), single password-reset endpoint pair (`POST /api/v1/auth/password-reset/request` and `/confirm`), security response headers, and GitHub Actions CI checks.
- [ ] **23-Table 3NF Architecture & Integrity:** Full **23-table** relational schema (`organizations` through `pbi_tenant_principals`, plus controlled point-in-time FX snapshot in `cost_records`), `trg_validate_cost_record_fx_snapshot`, `trg_protect_referenced_fx_rates`, `POST /api/v1/billing/revalue-fx`, `trg_validate_audit_log_actor`, `trg_validate_alert_acknowledger_membership`, and audit-log immutability.
- [ ] **Complete 23-Table Command-Specific RLS Model & GUC Trust-Boundary Clarity:** Executable Layer 2 mandate enforcing `ENABLE` + `FORCE ROW LEVEL SECURITY` with command-specific `USING`/`WITH CHECK` policies across all 23 tables (`app_user` `NOSUPERUSER NOBYPASSRLS`, command-specific `job_execution_logs` preventing permissive-OR `NULL` log reads with `UPDATE/DELETE` revoked, no-`RETURNING` rule for `NULL`-org inserts on `audit_logs`/`job_execution_logs`, active-org `SELECT`-only `pbi_tenant_principals` reserving writes for `db_admin`, special auth/FX/pre-org policies, category-accurate missing-context tests), candid custom-GUC trust-boundary documentation, and v2 trusted-identity hardening options (§ 8.4).
- [ ] **Definitive View Execution Security & Power BI Option C Model:** `view_monthly_cost_summary` (`security_invoker = true, security_barrier = true` for `app_user`), four `view_pbi_*` views owned by `db_admin` (`NOSUPERUSER BYPASSRLS`, `security_invoker = false, security_barrier = true`) mapping `pbi_org_<slug>` strictly via `pbi_tenant_principals` and `current_user`, clear explanation that `SECURITY BARRIER` alone is not tenant isolation, full base-table/app-view/`pbi_tenant_principals`-write denial, `db_admin`-only credential provisioning/rotation/revocation lifecycle, TLS + `/32` firewall rules (zero `0.0.0.0`), and all negative Power BI & `app_user` test assertions (§ 8.5, § 14.2, § 18.1).
- [ ] **Signed Billing, Shared Allocations & Cross-Batch Reconciliation:** Positive/negative billing support, sign-aware largest-remainder `TRUNC(..., 4)` rounding under `SELECT ... FOR UPDATE`, net `proc_evaluate_budgets(p_org_id)`, `HAVING ... <> 0` residual views, crash-safe PostgreSQL ingestion queue (`ingestion_batches` + `FOR UPDATE SKIP LOCKED` + heartbeats + reaper), in-memory `LIVE_API` normalization without Blob JSON retention, consistent DP-900 taxonomy, cross-batch `DIMENSION_AGGREGATED` reconciliation (`PRESERVE_EXISTING` vs `REPLACE_EXISTING_DIMENSIONS` vs complete paginated `LIVE_API`), and clear `v1` Core vs. Stretch scope (§ 16.1).
- [ ] **Reproducible `database/` SQL Deliverables, Strict Verification Rule & Pricing/Role Check Gate:** Explicit commitment to the 9-file `database/` deliverable structure (§ 8.6), strict execution-evidence gate keeping unexecuted controls marked `PLANNED` / `UNVERIFIED` until verified with recorded PostgreSQL `SELECT version();` and test commands against clean PostgreSQL (§ 8.7), official Azure/Students/Power BI/AWS pricing, licensing, and Azure Flexible Server `BYPASSRLS`/`LOGIN`/`NOLOGIN` privilege check + fallback (§ 14.1, § 17.3), and all 10 planned acceptance test specifications (§ 18.1).

### 18.3 Revision History (`v1.5.0` -> `v1.8.2`)
- **`v1.8.2` (2026-11-11):** Updated §6.1 `job_execution_logs` access description from Owner/Admin/Analyst to **Owner/Admin** matching §10 (`/jobs/logs`); clarified in §14.1 (`PLANNED` / `UNVERIFIED`) that under `FORCE ROW LEVEL SECURITY`, if a fallback view-owner role lacks `BYPASSRLS`, explicit owner-role `SELECT` policies (or selective removal of `FORCE` while preserving `ENABLE` and `app_user NOBYPASSRLS`) must be defined and tested so owner-rights `view_pbi_*` views do not return zero rows; and updated document version/status header to `1.8.2`.
- **`v1.8.1` (2026-11-11):** Changed revision-history window heading cleanly to `v1.5.0 -> v1.8.1`; added strict URL path `{id}` vs. `X-Organization-Id` consistency rule returning `HTTP 403` + `ORG_PATH_HEADER_MISMATCH` `audit_logs` record on mismatch plus matching planned negative test #10 (§ 6.3, § 10, § 18.1); documented PostgreSQL `INSERT ... RETURNING` RLS interaction requiring no-`RETURNING` or `SECURITY DEFINER` helpers when inserting `NULL`-org rows into `audit_logs` and `job_execution_logs` (§ 8.4); added Azure Database for PostgreSQL Flexible Server `NOSUPERUSER BYPASSRLS` / `LOGIN` / `NOLOGIN` role verification & `azure_pg_admin` ownership fallback to the `PLANNED` / `UNVERIFIED` checklist (§ 14.1); added HTTP security response headers (`HSTS`, `X-Content-Type-Options`, `X-Frame-Options`, `CSP`) and GitHub Actions CI pipeline checks (`PLANNED` / `UNVERIFIED`) to § 6.6; and added the `v1` Core vs. Stretch scope table to § 16.1.
- **`v1.7.0` (2026-11-11):** Eliminated residual password-reset wording inconsistency (`fn_auth_lookup_user_by_email` + explicit `/api/v1/auth/password-reset/request` & `/confirm` paths everywhere); unified Section 14.2 and Section 8.5 into one definitive Power BI security specification including role ownership, view-owner vs invoker execution model, 1:1 `pbi_tenant_principals` mapping, privilege revocations, full credential provisioning/90-day rotation/revocation lifecycle, TLS/firewall controls, and 5 explicit negative tests; converted the 23-table RLS coverage matrix into a mandatory executable Layer 2 requirement; replaced `db/sql/` with the exact reproducible `database/{migrations,seeds,queries,tests}` SQL deliverables specification (§ 8.6); added the strict Layer 2 execution & evidence verification rule requiring live clean-DB execution and keeping unexecuted controls `PLANNED` / `UNVERIFIED` (§ 8.7); aligned Section 18 acceptance criteria to 23 tables and all v1.6/v1.7 controls; and verified cross-document terminology consistency across roles, tables, triggers, FX, and deduplication.
- **`v1.6.0` (2026-11-11):** Clarified `SET LOCAL app.organization_id` as application-established context (not independent DB authentication), documenting compromised-session/SQLi limitations, membership prerequisites, parameterized `asyncpg` controls, v2 hardening, and explicit limitation testing (§ 6.3, § 8.4, § 17.2, § 18.1); added the complete **23-table RLS & access-control matrix** with representative special-case SQL policies for `organizations`, `users`, `organization_memberships`, `refresh_tokens`, `password_reset_tokens`, `organization_invitations`, `exchange_rates`, `audit_logs`, and `job_execution_logs` (§ 8.4); specified exact database view execution security across `view_monthly_cost_summary` (`security_invoker = true`) and all four `view_pbi_*` views (`db_admin` `NOSUPERUSER BYPASSRLS` owner-rights + `current_user`, why `SECURITY BARRIER` alone is not tenant isolation) plus negative tests for both view tiers (§ 8.5, § 14.2, § 18.1); standardized password reset endpoints on `/auth/password-reset/request` and `/auth/password-reset/confirm` (§ 6.2, § 6.3, § 6.6, § 10, § 18.1); strengthened FX snapshot validation (`trg_validate_cost_record_fx_snapshot` & `trg_protect_referenced_fx_rates`, § 8.3, § 9.1); defined cross-batch `DIMENSION_AGGREGATED` conflict preservation vs complete paginated `LIVE_API` and audited `REPLACE_EXISTING_DIMENSIONS` modes (`restatement_mode`, `conflict_skipped_rows`, § 4.2, § 8.3, § 10, § 17.2); and added explicit Layer 2 reproducible SQL deliverables checklist (§ 8.6, § 18.2).
- **`v1.5.0` (2026-11-11):** Added signed/negative billing amounts and sign-aware largest-remainder rounding across schema, triggers, views (`HAVING ... <> 0`), and synthetic examples; specified database-enforced PostgreSQL `FORCE ROW LEVEL SECURITY` (`SET LOCAL app.organization_id`, `NOBYPASSRLS`, pool-safe cleanup); fixed `view_pbi_daily_cost_details` partial allocation residual emission using `UNION ALL` CTEs; corrected DP-900 CSV classification to Structured tabular and clarified raw API JSON is in-memory only (not stored in Blob); replaced APScheduler-as-queue ambiguity with Blob-first upload + `FOR UPDATE SKIP LOCKED` DB polling, heartbeats, and stale-job reclamation; added `trg_validate_audit_log_actor` on `audit_logs` and fixed `trg_validate_alert_acknowledger_membership` transition guards + `CHECK` constraint; documented pre-org `X-Organization-Id` endpoint exemptions, Finance Viewer unallocated granularity rules, `exchange_rates.expires_at` stale override handling (`PATCH /exchange-rates/{id}`), and 7 expanded planned acceptance test specifications.

---

*End of Layer 1 System Design Document.*
