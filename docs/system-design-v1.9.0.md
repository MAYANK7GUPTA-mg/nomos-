# Cloud Cost Allocation Auditor — System Design Document (Layer 1)

**Status:** Final Layer 1 SaaS & University Specification (v1.9.0) — Pending Review & Approval *(Implementation Status: PLANNED / UNVERIFIED)*  
**Project:** Cloud Cost Allocation Auditor  
**Scope:** Solo Third-Semester University Main Project / Modular SaaS FinOps Architecture  
**Version:** 1.9.0  
**Date:** 2026-11-11  
**Baseline Reviewed:** `docs/system-design.md` (`v1.8.2`, preserved untouched for audit comparison)

> [!IMPORTANT]
> **Implementation Status & Honesty Notice (`PLANNED` / `UNVERIFIED`):**
> All architectures, database tables, SQL objects, API endpoints, security controls, Azure deployments, and verification tests specified in this document represent **Layer 1 design requirements (`INITIAL RELEASE` vs. `FUTURE ENHANCEMENTS`)**. Nothing in this specification has been implemented, configured, deployed, or executed yet. No control may be marked complete until built and verified with recorded execution evidence in Layer 2.

---

## 1. Executive Summary & Project Boundaries

### 1.1 Problem Statement
Software teams using Microsoft Azure and Amazon Web Services encounter fragmented multi-cloud bills where account-level totals obscure which team, project, or workload drove spending. Shared infrastructure (NAT gateways, Kubernetes nodes, shared databases) frequently lacks tag attribution, native cloud consoles suffer from 24–48 hour reporting lag, and spreadsheet-based reconciliation misses monthly budget overruns and anomalous cost spikes.

**Cloud Cost Allocation Auditor** is a secure, demonstrable FinOps web application designed specifically to be **achievable, testable, and maintainable by a solo student developer** while fulfilling all academic RDBMS, Cloud/DP-900, Analytics, and SaaS architecture standards.

### 1.2 Initial Release vs. Future Enhancements Scope Boundary

To guarantee high engineering quality and eliminate solo-developer scope creep, `v1.9.0` draws an explicit line between what **will be built and demonstrated for the Initial Release** versus **Future Enhancements**:

| Capability Area | Initial Release (`v1.9.0` Mandatory University Baseline) | Future Enhancements (`v2+` / Post-Release Path) |
|---|---|---|
| **Tenancy Model** | **Single primary organization** in app runtime workflows, backed by full `organization_id` tenant scoping & composite FKs across all core tables (plus a 2nd seeded org in SQL test scripts to prove cross-tenant SQL isolation). | Self-serve multi-organization signup UI, org switcher, and automated multi-tenant DB role provisioning (`pbi_tenant_principals` + `pbi_org_<slug>`). |
| **RBAC Roles** | **3 Clear Roles:** `System Administrator` (`SYSTEM_ADMIN`), `FinOps Manager` (`FINOPS_MANAGER`), `Viewer` (`VIEWER`), enforced strictly on the FastAPI backend. | Optional fine-grained per-project delegation (`Project Manager` + `project_assignments`). |
| **Architecture Style** | **Modular Monolith** (React + TS SPA, FastAPI modular backend, PostgreSQL 16) with clear internal module boundaries. | Separate background worker daemons (`FOR UPDATE SKIP LOCKED` + `job_execution_logs`) or extracted microservices if scale demands. |
| **Core Business Modules** | **1. Cloud Cost Tracking** (CSV + synthetic import, deduplication, trends)<br>**2. Cost Allocation** (tag + ordered percentage-split rules, signed manual splits)<br>**3. Budget Management** (monthly budgets, overrun detection, alerts)<br>**4. Cost Intelligence** (deterministic, explainable anomaly & savings rules) | Live cloud API billing sync (`LIVE_API` AWS Cost Explorer / Azure Cost Management adapters); generative AI / Azure OpenAI recommendations. |
| **Notifications & Clients** | Responsive React Web UI + in-app alert notifications (`alerts`) + CSV/PDF financial exports. | Tauri Windows desktop system tray app & Azure Communication Services external email notifications. |
| **SaaS Commercial Features** | None (single institutional/academic deployment; no subscription billing). | Subscription tiers, usage metering for SaaS quotas, trial expiry, Stripe invoicing. |

---

## 2. SaaS Product Design Principles

### 2.1 Tenant & Organization Management
- **Organization Concept:** An organization represents the top-level tenant boundary (a company, university department, or engineering unit) owning its users, teams, projects, cloud account metadata, allocation rules, cost records, budgets, alerts, recommendations, and audit logs.
- **Logical Hierarchy:** `Organization -> Teams -> Projects` and `Organization -> Cloud Accounts -> Cost Records ──(1:N)──> Cost Allocations (Projects)` and `Organization -> Users (via Organization Memberships)`.
- **Tenant Isolation as a Security Requirement:** Every business entity includes `organization_id NOT NULL` backed by composite `(id, organization_id)` unique/foreign keys in PostgreSQL so cross-organization references (e.g., assigning Org A's cost record to Org B's project) are impossible at the schema level. Every authenticated FastAPI endpoint scopes database queries strictly by the authenticated user's verified `organization_id`.
- **Initial Release vs. Expansion Scope:** The initial web UI operates cleanly for **one provisioned primary organization** (eliminating email invitation tokens, multi-org header switchers, and pre-org disambiguation UX), while retaining `organization_id` partitioning, `organization_memberships`, and multi-org SQL isolation tests so upgrading to full SaaS multi-tenancy requires zero schema redesign. *(Where optional DB Row-Level Security policies are included in SQL deliverables, the design preserves v1.8.2's candid caveat that shared-connection custom GUCs `SET LOCAL app.organization_id` are application-asserted context rather than independent DB authentication, relying on backend RBAC and parameterized queries as primary enforcement.)*

### 2.2 Identity & Access Management (3-Role RBAC)
- **Account Provisioning & Lifecycle:**
  - Initial bootstrap via `System Administrator` seed/setup wizard (`organizations` + first `SYSTEM_ADMIN` user). Subsequent users are provisioned directly by `System Administrator` (or optional controlled registration scoped to the initial organization), with temporary password or reset link.
  - Supports **account activation/deactivation** (`users.is_active` toggle — soft-deactivation revokes active `refresh_tokens` and preserves financial/audit foreign-key integrity).
  - Supports **secure login, logout** (explicit refresh-token revocation in `refresh_tokens`), **`Argon2id` password hashing** (`argon2-cffi`), short-lived JWT access tokens, and single-use hashed **password reset** tokens (`POST /api/v1/auth/password-reset/request` & `/confirm` or admin-triggered password reset for offline local demo).
- **Backend-Enforced RBAC (3 Roles Only):** Frontend route guards improve UX only; **all authorization is enforced by FastAPI dependencies**.

| Capability / Action | `SYSTEM_ADMIN` | `FINOPS_MANAGER` | `VIEWER` |
|---|:---:|:---:|:---:|
| Manage Organization Settings, FX Rates & Revaluation | ✅ | ❌ (Read-only view) | ❌ (Read-only view) |
| Create / Deactivate Users & Assign Roles | ✅ | ❌ | ❌ |
| Manage Teams, Projects & Cloud Account Sources | ✅ | ❌ (Read-only) | ❌ (Read-only) |
| Upload Billing CSVs / Trigger Synthetic Dataset Import | ✅ | ✅ | ❌ |
| View Cost Records, Dashboards & Unallocated Lines | ✅ | ✅ | ✅ (Aggregate & cost ledger read-only; no raw unallocated lines) |
| Configure Allocation Rules & Execute Shared Splits | ✅ | ✅ | ❌ |
| Create / Update Monthly Budgets & Acknowledge Alerts | ✅ | ✅ | ❌ |
| View & Run Deterministic Cost Intelligence Analysis | ✅ | ✅ (View & trigger) | ✅ (View only) |
| Export Cost & Budget Reports (CSV sanitized / PDF) | ✅ | ✅ | ✅ |
| View Immutable Security Audit Logs (`audit_logs`) | ✅ | ❌ | ❌ |

*(Justification: Collapsing v1.8.2's 5 roles into `System Administrator`, `FinOps Manager`, and `Viewer` avoids over-fragmented permission matrices and complex `project_assignments` filtering while preserving complete separation between infrastructure/user administration, financial governance, and read-only consumption.)*

### 2.3 SaaS Onboarding & Administrative Experience
A first-time demonstrator or university examiner follows a realistic 6-step onboarding flow under 5 minutes:
1. **Bootstrap / Login:** Run database migrations + seed script (creating initial organization and `SYSTEM_ADMIN` account) or execute first-run organization setup.
2. **Structure Teams & Projects:** Administrator creates/verifies Teams (e.g., *Platform Engineering*, *Data Science*) and Projects (*Core API*, *Analytics Pipeline*).
3. **Provision Users:** Administrator creates a `FINOPS_MANAGER` and `VIEWER` user and verifies RBAC boundaries.
4. **Configure Rules / Exchange Rates:** Verify default reporting currency (`organizations.default_currency`, e.g., `INR` or `USD`) and seed/define priority allocation rules (tag-based and shared percentage split).
5. **Import First Billing Dataset:** Upload an AWS/Azure-format CSV or trigger the built-in 90-day synthetic dataset generator, inspecting immediate row validation counts, deduplication skips, and signed credit handling.
6. **Review & Monitor:** Inspect dashboard trends, drill into unallocated costs, verify budget breach alerts, view deterministic Cost Intelligence explanations, inspect `audit_logs`, and refresh the Power BI `.pbix` report.

### 2.4 Cloud Cost Tracking vs. SaaS Metering Distinction
- **What the Application Records (Domain Usage & Cloud Spend):** Imported cloud billing lines (`cost_records`), normalized monetary spend by date/provider/service/team/project, usage quantities where supplied by CSV/provider exports (`usage_quantity`, `pricing_unit`), and import pipeline execution metrics (`ingestion_batches` counts: total, ingested, revised, duplicate, conflict-skipped, unallocated rows).
- **Explicit Exclusion:** Cloud-provider resource consumption is **not** SaaS tenant billing metering. No SaaS seat-quota billing, invoice generation, or API rate-plan tier enforcement exists in the initial release.

### 2.5 Reliability, Operations & Data Management
- **Operational Controls Implementable by One Developer:**
  - **Error Handling & Logging:** Global FastAPI exception handlers sanitize internal database errors into consistent JSON error envelopes (never leaking SQL traces or secrets) and write structured JSON logs (`timestamp`, `level`, `request_id`, `endpoint`, `duration_ms`) to stdout.
  - **Audit Trails:** Security/governance mutations (`USER_LOGIN`, `USER_CREATED`, `USER_DEACTIVATED`, `ROLE_CHANGED`, `CSV_IMPORT`, `ALLOCATION_UPDATED`, `BUDGET_CHANGED`, `REPORT_EXPORTED`, `FX_REVALUATION`) append to `audit_logs` protected by `REVOKE UPDATE, DELETE` + trigger `trg_audit_logs_immutable`.
  - **Health Checks & DB Connection Pooling:** `GET /api/v1/health` executes `SELECT 1` over the SQLAlchemy 2.0 `asyncpg` pool (bounded `pool_size=5`, `max_overflow=10`, `pool_pre_ping=True`, `pool_recycle=1800`) and reports API/DB liveness cleanly.
  - **Backup & Recovery Expectations:** Locally via documented `pg_dump` / `pg_restore` scripts; in Azure via Azure Database for PostgreSQL Flexible Server automated daily backups (short retention window configured cleanly at provisioning; restore verified manually prior to demo).
  - **Data Ownership, Retention & Safe Deletion:** Organizations soft-deactivate (`is_active = FALSE`), users soft-deactivate (`is_active = FALSE`), and projects soft-archive (`is_archived = TRUE`) so historical `cost_records`, `cost_allocations`, and `audit_logs` remain preserved via `ON DELETE RESTRICT` without orphaned financial trails. Raw CSV exports and uploaded CSVs use sanitized filenames and formula-injection escaping (`'`), with no raw CSV storage inside PostgreSQL `cost_records` (stored cleanly in Blob Storage / local storage directory with configurable retention cleanup).
  - **Configuration Management & CI (`PLANNED`):** Strictly externalized via `.env` / environment variables validated on startup via Pydantic `BaseSettings` (`.env.example` committed; zero secrets in Git), verified via automated GitHub Actions CI running backend `pytest`, frontend `npm run build`, and local PostgreSQL 16 schema/isolation test execution.

### 2.6 SaaS Scalability, Maintainability & Business Scope Guardrails
- **API Versioning & Query Discipline:** Routes prefixed `/api/v1`; list endpoints (`cost_records`, `alerts`, `audit_logs`, `cost_recommendations`) implement explicit `page`/`page_size` (or `limit`/`offset`) pagination, date-range/entity filtering, and composite PostgreSQL indexes (`organization_id, billing_date`, `organization_id, service_name`, `organization_id, project_id`).
- **Explicit Business Exclusions:** Payment gateways (Stripe/Razorpay), automated SaaS subscription plans, free-trial timers, feature paywalls, and automated customer invoicing are **deferred to Future Enhancements** and excluded cleanly from Initial Release code and schema.

---

## 3. System Architecture & Component Responsibilities

### 3.1 Modular Monolith Architecture (`INITIAL RELEASE`)

```text
+---------------------------+        HTTPS / JSON         +------------------------------------------+
| React + TypeScript + Vite |<--------------------------->| FastAPI Backend (Modular Monolith)       |
| - Recharts Visualizations |   (Authorization: Bearer)   | - auth / rbac        - budgets / alerts  |
| - Role-Gated Views        |                             | - org / teams_proj   - cost_intelligence |
+---------------------------+                             | - imports / billing  - reports_audit     |
                                                          | - allocations        - health            |
                                                          +---------+---------------------+----------+
                                                                    |                     |
                                           Parameterized SQL        |                     | File Stream
                                           (SQLAlchemy 2 + asyncpg) |                     | (Dev Disk /
                                                                    v                     v  Azure SDK)
+---------------------------+     TLS (sslmode=require)   +-------------------+   +------------------+
| Power BI Desktop (.pbix)  |<--------------------------->| PostgreSQL 16     |   | Object Storage   |
| - Import Mode             |  SELECT on view_pbi_* only  | (Local Docker/PG  |   | - Azure Blob     |
| - Least-Privilege pbi Role|  (/32 Firewall Rule)        |  -> Azure Flex)   |   |   Storage (CSVs  |
+---------------------------+                             +-------------------+   |   & Exports)     |
                                                                    ^             +------------------+
                                                                    | Managed Identity / .env Secrets
                                                          +-------------------+
                                                          | Azure Key Vault   |
                                                          | (Deployed Secrets)|
                                                          +-------------------+
```

### 3.2 Component Responsibilities
1. **Frontend (`React + TypeScript + Vite + Recharts`):** Single-page web dashboard offering CSV upload diagnostics, cost drill-downs, shared allocation rule editor, monthly budget utilization bars, alert center, deterministic Cost Intelligence cards with rule explanations, admin user management, and report exports.
2. **Backend (`Python + FastAPI + SQLAlchemy 2.0 asyncio + asyncpg`):** Cleanly modularized monolith exposing REST endpoints (`/api/v1/*`), enforcing backend RBAC, orchestrating transactional CSV/synthetic ingestion, allocation splits, `proc_evaluate_budgets` invocations, deterministic anomaly/savings analysis, and formula-sanitized CSV/PDF report generation.
3. **Database (`PostgreSQL 16` Local -> `Azure Database for PostgreSQL Flexible Server`):** Enforces 3NF structure across core relational entities, data constraints, composite tenant FKs, triggers, stored procedure logic, views, and atomic ACID transactions (`COMMIT`/`ROLLBACK`).
4. **Object Storage (`Local Storage Adapter` in Dev -> `Azure Blob Storage` in Deployment):** Stores raw uploaded CSV files, synthetic sample CSVs, and exported audit reports outside the relational database.
5. **Secrets Management (`Environment Variables` in Dev -> `Azure Key Vault` in Deployment):** Holds JWT signing secret, database credentials, and storage SAS/keys strictly outside source code.
6. **Reporting (`Power BI Desktop — Import Mode`):** Connects on demand via PostgreSQL ODBC/Npgsql driver over TLS exclusively to `view_pbi_*` reporting views using a read-only `pbi_reader` database role (with multi-tenant `pbi_org_<slug>` design documented for future multi-org growth).

---

## 4. Core Business Modules Specification (`INITIAL RELEASE`)

### 4.1 Module 1: Cloud Cost Tracking
- **Data Ingestion Modes:**
  - *CSV Upload:* Accepts AWS CUR/Cost Explorer CSV, Azure Cost Management CSV, or canonical template CSV (up to 25–50 MB validated by MIME type, size limit, UTF-8 decoding, and required column headers). Raw file persists to Blob/local object storage (`blob_uri`) before DB ingestion; invalid lines log sanitized diagnostics to `ingestion_row_errors`.
  - *Synthetic Dataset Generator:* Deterministic Python seed/endpoint generates 90 days of multi-team AWS + Azure billing lines simulating idle compute/disk waste, Day-45 usage spikes, 95% monthly budget near-breaches, shared Kubernetes/NAT costs, untagged resources, and **signed negative credits/refunds** (`-250.00` credit, `-45.00` refund).
- **Normalization & Deduplication Integrity:**
  - Empty `resource_id` normalizes to `'__UNSPECIFIED_RESOURCE__'`; missing `region` normalizes to `'GLOBAL'`.
  - Currency conversion resolves active non-expired `exchange_rates` (`effective_date <= billing_date AND (expires_at IS NULL OR expires_at >= billing_date)`), storing exact snapshot metadata (`exchange_rate_id`, `exchange_rate`, `exchange_rate_date`, `exchange_rate_source`, `converted_cost_amount = ROUND(original_cost_amount * exchange_rate, 4)`), validated at DB trigger level (`trg_validate_cost_record_fx_snapshot`).
  - **Tier 1 (`PROVIDER_ID_EXACT`):** Exact deduplication on `(organization_id, cloud_account_id, billing_date, line_identity_hash)` built from `provider_line_item_id`.
  - **Tier 2 (`DIMENSION_AGGREGATED`):** Pre-aggregates identical canonical dimension tuples (`service | normalized_resource_id | normalized_region | sku | meter | usage_type | charge_type | pricing_unit | currency`) within the same upload. Under default `restatement_mode = 'PRESERVE_EXISTING'`, conflicting re-uploads from a different `ingestion_batch_id` **do not silently overwrite larger stored aggregates**; instead they increment `conflict_skipped_rows` and log `DIMENSION_AGGREGATED_CROSS_BATCH_CONFLICT` in `ingestion_row_errors` unless explicitly submitted with `REPLACE_EXISTING_DIMENSIONS`.
- **Analytics & Filtering:** Interactive filtering by date range, provider (`AWS`/`AZURE`), service, team, project, tag key/value, allocation status (allocated vs. unallocated), and monthly spend trend aggregation.

### 4.2 Module 2: Cost Allocation
- **Attribution Mechanisms:**
  1. **Direct Tag Matching (`TAG_DIRECT`):** Matches `cost_records.tags_json` (`Project` / `CostCenter` tags) directly to an active project (100%).
  2. **Rule-Based Direct & Shared Percentage Splits (`RULE_DIRECT`, `RULE_SHARED_SPLIT`):** Priority-ordered `allocation_rules` evaluate provider, cloud account, tag key/value, service pattern, or resource pattern, splitting costs across 1 or multiple targets in `allocation_rule_targets` (e.g., 60% Platform API / 40% Data Pipeline for a shared NAT gateway or Kubernetes cluster; partial totals `< 100.00%` explicitly leave remaining unallocated balance).
  3. **Manual Split Remediation (`MANUAL`):** `FinOps Manager` / `System Administrator` assigns or splits unallocated records (including negative credit/refund lines) across one or more projects via API/UI.
- **Transactional Integrity, Locking & Rounding:**
  - Every mutation to `cost_allocations` acquires `SELECT ... FROM cost_records WHERE id = ... FOR UPDATE` in deterministic ascending ID order inside an explicit `BEGIN ... COMMIT` DB transaction.
  - Database trigger `trg_validate_cost_allocations_sum` enforces `SUM(allocation_percentage) <= 100.00` plus sign parity (positive parent -> non-negative allocations summing `<= converted_cost_amount`; negative parent credit/refund -> non-positive allocations with `SUM >= converted_cost_amount`).
  - Sign-aware largest-remainder rounding uses PostgreSQL truncation toward zero (`TRUNC((converted_cost_amount * pct) / 100.0, 4)`) followed by `+/- 0.0001` distribution ordered by descending fractional remainder magnitude (`ABS(...)`) and `project_id ASC`.
  - Any unallocated or partially allocated line dynamically exposes `(converted_cost_amount - COALESCE(SUM(allocated_converted_amount), 0.0000))` (`HAVING ... <> 0`) in summaries and Power BI views—never lost silently. Allocation history updates preserve existing `MANUAL` split percentages cleanly on cost/FX revisions (`reconcile_allocations`).

### 4.3 Module 3: Budget Management
- **Monthly Budgets:** Configured in `budgets` for `ORGANIZATION`, `TEAM`, or `PROJECT` scope (`period = 'MONTHLY'` primary in initial release, with `QUARTERLY` schema-ready), using `organizations.default_currency` in strict 3NF and customizable `alert_threshold_percent` (default `80%`, `BETWEEN 1 AND 200`).
- **Stored Procedure Evaluation (`proc_evaluate_budgets`):** Executes post-import, post-FX revaluation, or on manual trigger in standardized **UTC (`TIMEZONE 'UTC'`)** month boundaries (`[month_start, next_month_start)`):
  - `ORGANIZATION` budgets sum net signed `cost_records.converted_cost_amount` across allocated + unallocated spend.
  - `TEAM` and `PROJECT` budgets sum net signed `cost_allocations.allocated_converted_amount` strictly matching the target team's projects or project ID.
- **Overrun Alerts & Idempotency:** Computes exact utilization `(actual_spend / budget.amount) * 100.0`. Crosses `alert_threshold_percent` -> generates `WARNING`; crosses `100%` -> generates `CRITICAL`. Deterministic `idempotency_key` (`BUDGET:<budget_id>:<period_start>:REV<revision>:<tier>`) enforced by unique index `uq_alerts_idempotency` ensures acknowledged alerts are **never duplicated** unless budget thresholds/amounts are revised (`budgets.revision` incremented) or a higher severity tier is breached.

### 4.4 Module 4: Cost Intelligence (Deterministic & Explainable — Zero ML/GenAI)
Rather than fragile LLM dependencies or complex ML pipelines, Initial Release Cost Intelligence runs **100% deterministic, transparent, SQL + Python rule analyzers** producing human-readable rationales persisted in `cost_recommendations` and `alerts`:

| Rule ID | Intelligence Capability | Deterministic Detection Logic | Explainability Output Stored |
|---|---|---|---|
| `INTEL-01` | **Statistical & Step Spend Spike Detection** (`ANOMALY_SPIKE` Alert) | Evaluates daily service spend over trailing 14 UTC days (requiring `>= 7` active baseline days & material spend `>= threshold_min`). Triggers when current day `> rolling_mean + 2.5 * sample_stddev` **OR** `> rolling_7d_avg * 1.50` (`+50%` jump). | Exact baseline average, standard deviation/multiple, current day spend, delta amount, `% increase`, and rule triggered. |
| `INTEL-02` | **Idle / Weekend Non-Production Resource Detection** (`IDLE_RESOURCE` Recommendation / Alert) | Identifies compute/disk resources exhibiting constant low/zero `usage_quantity` (`<= 0.01` over `>= 7` consecutive days) or non-production tagged instances (`Env=dev/test`) incurring full weekend (`Sat`/`Sun` UTC) spend identical to weekday peak. | Service name, resource ID, observed zero/flat metric days, and estimated monthly savings (`daily_cost * 30` or weekend-ratio reduction). |
| `INTEL-03` | **Tag Hygiene & Unallocated Cost Reduction** (`TAG_HYGIENE` Recommendation) | Aggregates untagged (`tags_json IS NULL OR '{}'`) and unallocated cost drivers (`> 5%` of org spend or top untagged resources). | Exact unallocated total, % of monthly spend, top 3 offending services/resources, and remediation rule suggestion. |
| `INTEL-04` | **Steady-State Workload / Savings Tier Opportunity** (`RIGHTSIZE_OR_COMMITMENT` Recommendation) | Detects compute/database SKUs running continuously (`>= 25` active days in trailing 30 days with coefficient of variation `stddev / mean < 0.10`). | 30-day cumulative spend, stability coefficient, and advisory note to evaluate Reserved/Savings Plan or tier review in cloud console. |

- **Human-in-the-Loop Safety:** All findings remain **strictly advisory** (`is_advisory_only = TRUE` enforced by DB `CHECK`). The application holds zero cloud-write SDKs or credentials.

---

## 5. Functional & Non-Functional Requirements

### 5.1 Functional Requirements (Initial Release Baseline)
- **FR-01 (Organization Tenant Boundary):** Isolate all billing, allocation, budget, recommendation, and audit records strictly by `organization_id` with composite foreign keys.
- **FR-02 (Authentication & 3-Role RBAC):** Secure `Argon2id` login, JWT bearer access tokens, refresh token rotation/revocation on logout, password reset flow, and backend-enforced RBAC across `SYSTEM_ADMIN`, `FINOPS_MANAGER`, and `VIEWER`.
- **FR-03 (Cost Import & Validation):** Upload AWS/Azure/generic billing CSVs (`<= 50 MB`) or trigger deterministic synthetic 90-day datasets; validate structure, handle negative credits/refunds, prevent duplicates/partial overwrites, and log row diagnostics in `ingestion_row_errors`.
- **FR-04 (Shared & Direct Cost Allocation):** Support tag-direct, priority rule-direct, shared percentage-split, and manual project allocations using ACID transactions with `SELECT ... FOR UPDATE` and signed rounding reconciliation.
- **FR-05 (Analytics Dashboards, Exports & BI Views):** Display total spend, monthly spend trends, service/team/project breakdowns, top resources, budget utilization, sanitized CSV/PDF exports, and Power BI Import Mode views (`view_pbi_*`).
- **FR-06 (Monthly Budgets & Alerts):** Support org/team/project monthly budgets evaluated via `proc_evaluate_budgets` with deduplicated `WARNING`/`CRITICAL` in-app alerts and acknowledgement tracking.
- **FR-07 (Deterministic Cost Intelligence):** Generate explainable anomaly alerts (`INTEL-01`) and rule-based cost-saving recommendations (`INTEL-02`–`04`) with transparent numerical rationale.
- **FR-08 (Audit Logging & Operational Visibility):** Log security/governance events immutably to `audit_logs` (`SYSTEM_ADMIN` read-only) while logging import execution summaries cleanly in `ingestion_batches`.

### 5.2 Non-Functional Requirements
- **NFR-01 (Solo Maintainability):** Clean modular monolith deployable via a single backend service + PostgreSQL 16 + static SPA bundle.
- **NFR-02 (Query Performance Target):** Summary/dashboard endpoints target `< 1.0s` p95 latency and CSV ingestion up to 50,000 rows completes reliably in bounded chunks (`<= 1,000` rows/tx) *(design goals, `PLANNED` / `UNVERIFIED` until benchmarked)*.
- **NFR-03 (Security Baseline):** HTTPS in deployed environments, `Argon2id` password hashing, parameterized SQLAlchemy queries, XSS/CSV formula escaping, and security HTTP headers.
- **NFR-04 (Database Reproducibility):** All SQL DDL, constraints, indexes, views, triggers, procedures, seed data, demo queries, and tests execute cleanly from standalone `database/*.sql` files against a fresh PostgreSQL 16 instance.

---

## 6. Verified Technology Stack & Local Setup Options

| Layer | Selected Technology | Justification & Solo-Developer Suitability |
|---|---|---|
| **Frontend** | **React + TypeScript + Vite + Recharts** | Strong static typing, component ecosystem, lightweight bundle, built-in responsive financial charts (`Recharts`). |
| **Backend API** | **Python 3.11+ + FastAPI + SQLAlchemy 2.0 (`asyncio`) + `asyncpg`** | Clean async I/O, Pydantic strict input validation, native Python financial math (`Decimal` / `pandas` CSV normalization), automated OpenAPI docs. |
| **Local Database** | **PostgreSQL 16 (Docker Compose recommended; native Windows/macOS/Linux PostgreSQL 16 installer supported fallback)** | Ensures identical PG 16 feature parity (`security_invoker`, window functions, `TRUNC`, triggers, CTEs) even on machines where Docker Desktop is disabled or constrained. |
| **Cloud Database (`PLANNED`)** | **Azure Database for PostgreSQL — Flexible Server** | Managed PaaS PostgreSQL 16 compatible directly with local scripts & Power BI Import Mode. |
| **Object Storage (`PLANNED`)** | **Azure Blob Storage** (local filesystem storage driver in offline dev) | Stores uploaded raw CSV files and generated report exports outside PostgreSQL via clean storage adapter abstraction. |
| **Secrets Mgmt (`PLANNED`)** | **Azure Key Vault** (deployed) / **`.env`** (local dev; never committed) | Isolates DB passwords, JWT secrets, and storage credentials outside code and database tables. |
| **Analytics Deliverable** | **Power BI Desktop (Import Mode)** | University BI deliverable running offline on Windows `.pbix` against sanitized `view_pbi_*` PostgreSQL views with zero Power BI Embedded capacity cost. |
| **Security Libraries** | **`argon2-cffi` (`Argon2id`), Python `PyJWT`, Pydantic, parameterized SQLAlchemy 2** | Industry-standard password hashing, cryptographic tokens, strict input validation, SQLi prevention. |

*Explicitly Excluded Infrastructure:* **No Redis, Kafka, RabbitMQ, Kubernetes, Celery cluster, microservices, Tauri desktop toolchain, or external LLM SDKs** in Initial Release.

---

## 7. Database Design & University RDBMS Compliance (`PostgreSQL 16`, `PLANNED`)

### 7.1 Complete 23-Table Scope Disposition Matrix (`v1.8.2` -> `v1.9.0`)
Zero tables from `v1.8.2` were deleted arbitrarily. All 23 relational entities remain accounted for cleanly between **Initial Release (19 Active Core Tables)** and **Future Enhancements (4 Deferred Logical Design Tables)**:

| # | Table (`v1.8.2`) | `v1.9.0` Status | Justification & Role in Architecture |
|---|---|---|---|
| 1 | `organizations` | **Active (Core)** | Primary tenant anchor (`1` active org seeded in UI; multi-org ready in schema & SQL tests). |
| 2 | `users` | **Active (Core)** | User credentials (`Argon2id`), `is_active` account activation/deactivation. |
| 3 | `refresh_tokens` | **Active (Core)** | Secure refresh rotation & explicit revocation on logout/password reset. |
| 4 | `password_reset_tokens` | **Active (Core)** | Single-use SHA-256 hashed recovery tokens (15-min expiration). |
| 5 | `organization_memberships` | **Active (Core)** | Maps users to organization with 3 roles (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`). |
| 6 | `organization_invitations` | *Future Logical Design* | Deferred until self-serve multi-org email onboarding + Azure Communication Services; initial release provisions users directly via `SYSTEM_ADMIN`. |
| 7 | `teams` | **Active (Core)** | Organizational sub-units & cost centers. |
| 8 | `projects` | **Active (Core)** | Target cost-allocation initiatives (`is_archived` safe archival). |
| 9 | `project_assignments` | *Future Logical Design* | Deferred with the optional `Project Manager` role to avoid premature per-project RBAC cross-joins; retained schema-ready for v2. |
| 10 | `cloud_accounts` | **Active (Core)** | Registers billing sources (`CSV_ONLY`, `SYNTHETIC`; `LIVE_API` mode reserved for Future Enhancements). |
| 11 | `allocation_rules` | **Active (Core)** | Priority-ordered cost matching rules (`DIRECT`, `SHARED_SPLIT`). |
| 12 | `allocation_rule_targets` | **Active (Core)** | Target project split percentages summing `<= 100.00%` under `SELECT ... FOR UPDATE`. |
| 13 | `exchange_rates` | **Active (Core)** | Global + org FX rates (`effective_date`, `expires_at`, deterministic lookup). |
| 14 | `ingestion_batches` | **Active (Core)** | Tracks CSV/synthetic import runs, row counts, `restatement_mode`, and `blob_uri`. |
| 15 | `ingestion_row_errors` | **Active (Core)** | Captures invalid CSV lines and `DIMENSION_AGGREGATED` cross-batch conflict diagnostics. |
| 16 | `cost_records` | **Active (Core)** | Normalized signed billing ledger lines, `line_identity_hash`, `content_hash`, FX snapshot. |
| 17 | `cost_allocations` | **Active (Core)** | 1:N signed project allocations, sign-aware rounding, dynamic unallocated residuals. |
| 18 | `budgets` | **Active (Core)** | Monthly org/team/project spending limits evaluated by `proc_evaluate_budgets`. |
| 19 | `alerts` | **Active (Core)** | Budget breach (`WARNING`/`CRITICAL`) & deterministic `ANOMALY_SPIKE`/`IDLE_RESOURCE` alerts. |
| 20 | `cost_recommendations` *(renamed from `ai_recommendations`)* | **Active (Core — Re-Scoped)** | Persists **deterministic, explainable Cost Intelligence findings** (`rationale_json` + savings math; zero LLM dependency). |
| 21 | `audit_logs` | **Active (Core)** | Immutable security & governance audit trail (`REVOKE UPDATE/DELETE` + trigger). |
| 22 | `job_execution_logs` | *Future Logical Design* | Deferred with external daemon/APScheduler worker infrastructure; initial imports log directly in `ingestion_batches` + structured stdout logs. |
| 23 | `pbi_tenant_principals` | *Future Logical Design* | Deferred with automated multi-tenant Power BI DB role provisioning; Initial Release connects Power BI via a dedicated read-only `pbi_reader` role scoped strictly to reporting views (`view_pbi_*`). |

*(19 Active Core Tables cleanly satisfy and exceed the mandatory university `>= 5 related tables` requirement while eliminating non-essential infrastructure bloat.)*

### 7.2 3NF Normalization & Controlled Financial Snapshot Documentation
1. **First Normal Form (1NF):** Every table enforces an explicit atomic primary key (`UUID` or `BIGSERIAL`). Repeating cost splits live in `cost_allocations` (never comma-separated project columns), and scalar attributes remain atomic (`tags_json`, `details_json`, and `rationale_json` hold strictly variable cloud metadata/explanation trees).
2. **Second Normal Form (2NF):** Every non-key column depends on the complete primary key across join entities (`organization_memberships`, `allocation_rule_targets`, `cost_allocations`).
3. **Third Normal Form (3NF) & Removed Transitive Dependencies:**
   - `cost_records` does **not** store `provider` (determined by `cloud_account_id -> cloud_accounts.provider`).
   - `cost_allocations` does **not** store `allocated_currency` (determined by `cost_record_id -> cost_records.converted_currency`).
   - `budgets` and `cost_recommendations` do **not** store `currency` (determined by `organization_id -> organizations.default_currency`).
   - Derived monthly spend totals and unallocated residuals are computed dynamically in SQL views and `proc_evaluate_budgets`, never stored as redundant summary columns.
4. **Explicitly Documented Controlled Denormalization Exception (`cost_records` FX Snapshot):** `cost_records` persists `converted_cost_amount`, `converted_currency`, `exchange_rate`, `exchange_rate_date`, and `exchange_rate_source` alongside `exchange_rate_id` for financial immutability and sub-second `SUM(converted_cost_amount)` queries, validated unconditionally on every write by database trigger `trg_validate_cost_record_fx_snapshot` (`ROUND(original_cost_amount * exchange_rate, 4)`).

### 7.3 Initial Release Core Schema Specifications (Tables 1–19, `PLANNED`)
All tenant-owned tables enforce `UNIQUE(id, organization_id)` on parent entities and composite `FOREIGN KEY (..., organization_id)` on child entities to guarantee cross-tenant referential integrity at the PostgreSQL layer:

- **Identity & Org (`1–5`):**
  - `1. organizations` (`id PK`, `name`, `slug UNIQUE`, `default_currency CHAR(3) DEFAULT 'INR'`, `is_active`, timestamps).
  - `2. users` (`id PK`, `email UNIQUE`, `hashed_password` Argon2id, `full_name`, `is_active`, `created_at`).
  - `3. refresh_tokens` (`id PK`, `user_id FK -> users(id) ON DELETE CASCADE`, `token_hash UNIQUE`, `token_family`, `is_revoked`, `expires_at`, `created_at`).
  - `4. password_reset_tokens` (`id PK`, `user_id FK -> users(id) ON DELETE CASCADE`, `token_hash UNIQUE`, `expires_at`, `used_at`, `created_at`).
  - `5. organization_memberships` (`id PK`, `organization_id FK`, `user_id FK`, `role CHECK IN ('SYSTEM_ADMIN', 'FINOPS_MANAGER', 'VIEWER')`, `UNIQUE(organization_id, user_id)`).
- **FinOps Structure & Config (`6–10`):**
  - `6. teams` (`id PK`, `organization_id`, `name`, `cost_center_code`, `UNIQUE(id, organization_id)`, `UNIQUE(organization_id, name)`).
  - `7. projects` (`id PK`, `organization_id`, `team_id`, `name`, `description`, `is_archived`, `UNIQUE(id, organization_id)`, `UNIQUE(organization_id, name)`, composite FK `-> teams ON DELETE RESTRICT`).
  - `8. cloud_accounts` (`id PK`, `organization_id`, `provider CHECK IN ('AWS','AZURE')`, `connection_mode CHECK IN ('CSV_ONLY','SYNTHETIC','LIVE_API')` [Initial Release supports `CSV_ONLY`/`SYNTHETIC`], `account_name`, `account_identifier`, `is_active`, `UNIQUE(id, organization_id)`).
  - `9. allocation_rules` (`id PK`, `organization_id`, `priority`, `rule_name`, `rule_type CHECK IN ('DIRECT','SHARED_SPLIT')`, match criteria for provider/account/tag/service/resource, `is_active`, `UNIQUE(id, organization_id)`, composite FK on optional account `-> cloud_accounts ON DELETE RESTRICT`).
  - `10. allocation_rule_targets` (`id PK`, `organization_id`, `allocation_rule_id`, `project_id`, `allocation_percentage CHECK (>0 AND <=100)`, `UNIQUE(allocation_rule_id, project_id, organization_id)`, trigger `trg_validate_rule_targets_sum` under parent lock enforcing `SUM <= 100.00`).
- **Currency, Imports & Cost Ledger (`11–16`):**
  - `11. exchange_rates` (`id PK`, `organization_id NULL`, `base_currency`, `target_currency`, `rate CHECK (>0)`, `effective_date`, `expires_at CHECK (IS NULL OR >= effective_date)`, `source`, `source_priority`, `is_synthetic`, `UNIQUE(id, base_currency, target_currency)`, partial unique priority/source indexes, immutability guard `trg_protect_referenced_fx_rates`).
  - `12. ingestion_batches` (`id PK`, `organization_id`, `cloud_account_id`, `source_type CHECK IN ('CSV_UPLOAD','SYNTHETIC_DATASET','LIVE_API')`, `dedup_confidence CHECK IN ('PROVIDER_ID_EXACT','DIMENSION_AGGREGATED')`, `restatement_mode CHECK IN ('PRESERVE_EXISTING','REPLACE_EXISTING_DIMENSIONS')`, `file_name`, `blob_uri`, `status CHECK IN ('PENDING','PROCESSING','COMPLETED','FAILED')`, row counters incl. `conflict_skipped_rows`, `error_message`, timestamps, `UNIQUE(id, organization_id)`).
  - `13. ingestion_row_errors` (`id BIGSERIAL PK`, `organization_id`, `ingestion_batch_id`, `row_number`, `raw_snippet`, `error_message`, `created_at`, composite FK `-> ingestion_batches ON DELETE CASCADE`).
  - `14. cost_records` (`id BIGSERIAL PK`, `organization_id FK RESTRICT`, `cloud_account_id`, `ingestion_batch_id`, `billing_date`, `provider_line_item_id NULL`, `service_name`, `resource_id DEFAULT '__UNSPECIFIED_RESOURCE__'`, `resource_name`, `region DEFAULT 'GLOBAL'`, SKU/meter/usage/charge metadata, `usage_quantity`, **signed** `original_cost_amount`, `original_currency`, **signed** `converted_cost_amount`, `converted_currency`, `exchange_rate_id`, snapshot rate/date/source, `tags_json JSONB`, `line_identity_hash`, `content_hash`, timestamps, `UNIQUE(id, organization_id)`, composite FKs to `ingestion_batches`/`cloud_accounts` `ON DELETE RESTRICT` + currency-pair FK to `exchange_rates`, `UNIQUE(organization_id, cloud_account_id, billing_date, line_identity_hash)`, trigger `trg_validate_cost_record_fx_snapshot`, indexes `idx_cost_org_date`, `idx_cost_service`).
  - `15. cost_allocations` (`id BIGSERIAL PK`, `organization_id FK RESTRICT`, `cost_record_id`, `project_id`, `allocation_rule_id NULL`, `allocation_percentage CHECK (>0 AND <=100)`, **signed** `allocated_converted_amount`, `allocation_method CHECK IN ('TAG_DIRECT','RULE_DIRECT','RULE_SHARED_SPLIT','MANUAL')`, `UNIQUE(cost_record_id, project_id)`, rule-provenance `CHECK`, composite FKs, index `idx_alloc_org_proj`, sign-aware `trg_validate_cost_allocations_sum` under parent `FOR UPDATE`).
- **Budgets, Intelligence & Governance (`16–19`):**
  - `16. budgets` (`id PK`, `organization_id FK CASCADE`, `scope CHECK IN ('ORGANIZATION','TEAM','PROJECT')`, `team_id`, `project_id`, `name`, `amount CHECK (>0)`, `period CHECK IN ('MONTHLY','QUARTERLY')`, `alert_threshold_percent CHECK (1..200)`, `revision DEFAULT 1`, `is_active`, scope consistency `CHECK`, composite FKs, `UNIQUE(id, organization_id)`, `UNIQUE(organization_id, name)`).
  - `17. alerts` (`id PK`, `organization_id FK CASCADE`, `scope`, `budget_id`, `team_id`, `project_id`, `period_start_date`, `severity CHECK IN ('INFO','WARNING','CRITICAL')`, `alert_type CHECK IN ('BUDGET_THRESHOLD','ANOMALY_SPIKE','IDLE_RESOURCE','TAG_HYGIENE')`, `threshold_percent_triggered`, `idempotency_key`, `title`, `message`, `rationale_json JSONB`, `is_acknowledged`, `acknowledged_by FK -> users(id) ON DELETE RESTRICT`, `created_at`, scope/budget/ack-state `CHECK`s, triggers `trg_validate_alert_budget_consistency` and transition-guarded `trg_validate_alert_acknowledger_membership`, unique index `uq_alerts_idempotency`).
  - `18. cost_recommendations` (`id PK`, `organization_id FK CASCADE`, `scope`, `team_id`, `project_id`, `rule_code VARCHAR(30)` [`INTEL-02`..`04`], `title`, `description`, `estimated_monthly_savings`, `rationale TEXT`, `rationale_json JSONB`, `analysis_window_days DEFAULT 30`, `is_advisory_only BOOLEAN DEFAULT TRUE CHECK (is_advisory_only = TRUE)`, timestamps, scope `CHECK` & composite FKs).
  - `19. audit_logs` (`id BIGSERIAL PK`, `organization_id FK RESTRICT NULL`, `user_id FK -> users(id) ON DELETE SET NULL`, `action`, `resource_type`, `resource_id`, `ip_address`, `user_agent`, `details_json JSONB`, `created_at`, `REVOKE UPDATE, DELETE, TRUNCATE` + `trg_audit_logs_immutable` + `trg_validate_audit_log_actor`).

### 7.4 Database Roles, Privileges & Tenant Isolation Posture (`PLANNED` / `UNVERIFIED`)
- **Primary Initial-Release Enforcement:** Backend FastAPI dependencies validate JWT + active `organization_memberships` and append `WHERE organization_id = :active_org_id` to every SQLAlchemy query, backed by PostgreSQL composite `(id, organization_id)` FKs preventing cross-tenant object associations.
- **Least-Privilege Roles (`PLANNED` / `UNVERIFIED`):**
  - `app_user` (`NOSUPERUSER NOBYPASSRLS`): Used by FastAPI connection pool; `UPDATE/DELETE/TRUNCATE` revoked on `audit_logs`.
  - `pbi_reader` (`LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`): Dedicated read-only role for Power BI Desktop granted `SELECT` **exclusively on the four `view_pbi_*` reporting views** (all direct `SELECT` access to all 19 base tables and `view_monthly_cost_summary` explicitly revoked!). *In Future Enhancements (multi-org hosting), `pbi_tenant_principals` + `pbi_org_<slug>` (`current_user` filtering) replaces single-org `pbi_reader`.*
  - `db_admin` / Azure `azure_pg_admin`: Migration and view owner only (never used by FastAPI runtime pools).
- **Optional PostgreSQL RLS Compatibility Note (`PLANNED` / `UNVERIFIED`):** Where Layer 2 SQL isolation tests (`database/tests/002_tenant_isolation.sql`) implement PostgreSQL `ENABLE`/`FORCE ROW LEVEL SECURITY` using `SET LOCAL app.organization_id`, two documented realities apply strictly:
  1. Custom GUC `SET LOCAL app.organization_id` is **application-established tenant context** (effective against missing `WHERE` bugs, not compromised `app_user` DB credentials or stacked-SQL vulnerabilities).
  2. Managed PostgreSQL (`azure_pg_admin`) permissions around creating secondary `BYPASSRLS` roles and `FORCE ROW LEVEL SECURITY` on table owners (affecting owner-rights `view_pbi_*` views unless granted explicit owner `SELECT` policy or scoped appropriately) **must be verified against the target PostgreSQL 16 instance before relying on owner-rights RLS bypass**. No RLS control is claimed active until executed and verified.

### 7.5 Views, Stored Procedure, Triggers, Transaction Demo & Reproducible SQL Tree
- **Application View (`view_monthly_cost_summary`):** Combines `allocated_rows` CTE (`cost_allocations JOIN cost_records JOIN projects JOIN teams`) with `unallocated_per_record` CTE (`HAVING converted_cost_amount - COALESCE(SUM(allocated_converted_amount), 0.0000) <> 0`) so both positive unallocated costs and negative unallocated credits appear accurately.
- **Power BI Reporting Views (`view_pbi_monthly_cost_summary`, `view_pbi_daily_cost_details`, `view_pbi_budget_status`, `view_pbi_org_dimensions`):** Include `UNION ALL` CTEs in `view_pbi_daily_cost_details` so partially allocated records emit separate `'Unallocated Spend'` remainder rows and `SUM(spend_amount)` reconciles exactly with `SUM(cost_records.converted_cost_amount)`. Granted exclusively to `pbi_reader` over TLS.
- **Stored Procedure (`proc_evaluate_budgets(p_org_id)`):** Evaluates active monthly budgets across `ORGANIZATION`, `TEAM`, and `PROJECT` scopes in UTC windows and inserts deduplicated alerts (`ON CONFLICT DO NOTHING`).
- **Transaction Script:** Explicit `BEGIN ... SELECT ... FOR UPDATE ... DELETE/INSERT cost_allocations (TRUNC sign-aware rounding) ... COMMIT` alongside an automated `ROLLBACK` demonstration triggered when an invalid split (`> 100%` or mismatched sign) trips `trg_validate_cost_allocations_sum`.
- **Reproducible Layer 2 Repository Files (`PLANNED`):**
  `database/migrations/001_initial_schema.sql`, `database/seeds/001_demo_data.sql` (seeding 2 orgs to prove multi-tenant schema & SQL isolation!), `database/queries/001_joins_and_aggregates.sql`, `database/queries/002_views.sql`, `database/queries/003_transactions.sql`, `database/queries/004_stored_procedures_and_triggers.sql`, `database/tests/001_constraints.sql`, `database/tests/002_tenant_isolation.sql`, `database/tests/003_allocation_integrity.sql`.

### 7.6 Representative Layer 1 SQL Design Patterns (`PLANNED` — Implemented in `database/*.sql`)
*Representative design specifications preserved for standalone Layer 1 completeness (to be materialized in Milestone 2; not yet executed):*

```sql
-- 1. Application Monthly Cost View (joins + GROUP BY + HAVING preserving signed residuals)
CREATE OR REPLACE VIEW view_monthly_cost_summary AS
WITH allocated_rows AS (
    SELECT cr.organization_id,
           DATE_TRUNC('month', cr.billing_date)::DATE AS billing_month,
           t.name AS team_name, p.name AS project_name,
           ca.allocated_converted_amount AS spend_amount,
           cr.converted_currency AS currency
    FROM cost_allocations ca
    JOIN cost_records cr ON cr.id = ca.cost_record_id
    JOIN projects p ON p.id = ca.project_id
    JOIN teams t ON t.id = p.team_id
),
unallocated_per_record AS (
    SELECT cr.organization_id,
           DATE_TRUNC('month', cr.billing_date)::DATE AS billing_month,
           'Unallocated'::TEXT AS team_name, 'Unallocated'::TEXT AS project_name,
           (cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000)) AS spend_amount,
           cr.converted_currency AS currency
    FROM cost_records cr
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY cr.id, cr.organization_id, DATE_TRUNC('month', cr.billing_date),
             cr.converted_cost_amount, cr.converted_currency
    HAVING (cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000)) <> 0
)
SELECT organization_id, billing_month, team_name, project_name,
       SUM(spend_amount) AS total_spend, currency
FROM (SELECT * FROM allocated_rows UNION ALL SELECT * FROM unallocated_per_record) combined
GROUP BY organization_id, billing_month, team_name, project_name, currency;

-- 2. Power BI Sanitized Daily Detail View (exact reconciliation; pbi_reader SELECT only)
CREATE OR REPLACE VIEW view_pbi_daily_cost_details AS
WITH allocated_costs AS (
    SELECT cr.organization_id, cr.billing_date, cloud.provider, cr.service_name,
           cr.region, t.name AS team_name, p.name AS project_name,
           ca.allocation_method, ca.allocated_converted_amount AS spend_amount,
           cr.converted_currency AS currency
    FROM cost_allocations ca
    JOIN cost_records cr ON cr.id = ca.cost_record_id
    JOIN cloud_accounts cloud ON cloud.id = cr.cloud_account_id
    JOIN projects p ON p.id = ca.project_id
    JOIN teams t ON t.id = p.team_id
),
unallocated_residuals AS (
    SELECT cr.organization_id, cr.billing_date, cloud.provider, cr.service_name,
           cr.region, 'Unallocated'::TEXT AS team_name, 'Unallocated'::TEXT AS project_name,
           'UNALLOCATED'::TEXT AS allocation_method,
           (cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000)) AS spend_amount,
           cr.converted_currency AS currency
    FROM cost_records cr
    JOIN cloud_accounts cloud ON cloud.id = cr.cloud_account_id
    LEFT JOIN cost_allocations ca ON ca.cost_record_id = cr.id
    GROUP BY cr.id, cr.organization_id, cr.billing_date, cloud.provider, cr.service_name,
             cr.region, cr.converted_cost_amount, cr.converted_currency
    HAVING (cr.converted_cost_amount - COALESCE(SUM(ca.allocated_converted_amount), 0.0000)) <> 0
)
SELECT * FROM allocated_costs UNION ALL SELECT * FROM unallocated_residuals;

-- 3. Stored Procedure Signature & Immutable Audit Trigger Specification
-- proc_evaluate_budgets(p_org_id UUID) evaluates active MONTHLY/QUARTERLY budgets
-- across [month_start, next_month_start) UTC windows and inserts WARNING/CRITICAL alerts
-- with ON CONFLICT (idempotency_key) DO NOTHING.
-- trg_validate_cost_allocations_sum acquires FOR UPDATE on parent cost_records(id)
-- and blocks >100% splits or sign-parity violations; trg_audit_logs_immutable raises
-- EXCEPTION on any UPDATE or DELETE against audit_logs.

-- 4. Explicit ACID Transaction Pattern (Manual / Automated Split Mutation)
BEGIN;
  SELECT id, converted_cost_amount FROM cost_records
  WHERE id = :cost_record_id AND organization_id = :active_org_id FOR UPDATE;
  DELETE FROM cost_allocations WHERE cost_record_id = :cost_record_id;
  INSERT INTO cost_allocations (...) VALUES (...); -- largest-remainder TRUNC(..., 4)
COMMIT; -- Any trigger/CHECK failure executes ROLLBACK cleanly with zero partial splits
```

---

## 8. Azure Cloud Services, DP-900 Classification, Pricing & Cost Protection

### 8.1 DP-900 Data Structure & Sensitivity Classification
Aligned directly with academic DP-900 criteria:

| DP-900 Structure Category | Elements in Cloud Cost Allocation Auditor | Storage / Transport Location | Security & Handling Controls (`PLANNED`) |
|---|---|---|---|
| **Structured Data** | Normalized relational billing lines (`cost_records`), organizations, users, memberships, teams, projects, cloud accounts, allocation rules/splits, monthly budgets, alerts, FX rates, audit records (`19` core PostgreSQL tables). | PostgreSQL 16 (Local / Azure Database for PostgreSQL Flexible Server) | 3NF schema, composite `(id, organization_id)` FKs, `CHECK` constraints, SQLAlchemy parameterized queries, `audit_logs` immutability. |
| **Semi-Structured Data** | Key-value cloud resource tag maps (`cost_records.tags_json` `JSONB`), audit metadata (`audit_logs.details_json` `JSONB`), deterministic Cost Intelligence explanations (`rationale_json`, thresholds), import batch metadata (`ingestion_batches`), and structured JSON application stdout logs. | PostgreSQL `JSONB` columns & application log stdout | Schema-validated on ingest, indexed where needed, zero secrets/credentials logged. |
| **Unstructured Data** | Raw uploaded CSV billing files (prior to relational parsing), exported financial audit reports (PDF/CSV blobs), and project documentation artifacts. | Local storage adapter (Dev) / **Azure Blob Storage** (Deployed) | Private containers, TLS 1.3 transport, 50 MB size cap, MIME + header check, CSV formula-injection neutralization (`'`), time-limited download access. |

### 8.2 Azure Cloud Services & Data Flow (`PLANNED` / `UNVERIFIED`)
> *Honesty Rule: No Azure service is currently provisioned, configured, or tested. Cloud integration remains `PLANNED` until executed in Milestone 10.*

1. **Azure Database for PostgreSQL — Flexible Server (`PG 16`):** Hosts the 19-table relational database, views, stored procedures, triggers, and automated daily backups. Enforces TLS (`sslmode=require`) and firewall rules denying `0.0.0.0` ("Allow any Azure service").
2. **Azure App Service / Linux Web App (`PLANNED` Web Host):** Hosts the FastAPI modular monolith API (and static React/TS production build or separate static host) communicating with PostgreSQL via outbound static IP / VNet rules.
3. **Azure Blob Storage (`PLANNED` Object Store):** Stores uploaded raw CSV files (`uploads/{org_id}/{batch_id}.csv`) and generated financial report exports (`exports/{org_id}/...`) via Azure SDK + Managed Identity or Blob SAS secrets.
4. **Azure Key Vault (`PLANNED` Secrets Store):** Stores `DATABASE_URL`, `JWT_SECRET`, and storage secrets in deployed Azure environments using Managed Identity (`DefaultAzureCredential`), avoiding plaintext secrets in App Settings or Git (`.env` used strictly in local non-production development).
5. **Power BI Desktop — Import Mode (`University BI Deliverable`):** Author connects on demand from Windows desktop over TLS (`sslmode=require`) + temporary `/32` client firewall rule, imports `view_pbi_*` tables via `pbi_reader` into Power BI VertiPaq in-memory model, removes `/32` rule, and saves standalone `.pbix` for offline grading.

### 8.3 Pricing, Free-Tier, Azure for Students & Power BI Licensing (`UNVERIFIED` Regional Rates)

| Service / License | Official Policy / Free-Tier Context (Verified from Microsoft Docs Concepts) | Live Regional Cost & Offer Eligibility Status | Official Sources to Check Before Provisioning |
|---|---|---|---|
| **Azure for Students** | Eligible full-time students receive a **\$100 USD credit (12 months)** without a credit card plus limited free allotments on select services where eligible; credits deplete if paid tiers or overages run continuously. | **`UNVERIFIED`** for your specific account/region — verify eligibility & active credit balance in **Azure Education Hub**. | `https://azure.microsoft.com/en-us/free/students/` & Azure Portal -> Education Hub |
| **Azure Database for PostgreSQL Flexible Server** | **NOT permanently free.** Azure Free Account includes a 12-month limited offer (`750 hrs/mo` of Burstable `Standard_B1ms`, `32 GB` storage, `32 GB` backup storage). Beyond 12 months, above caps, or on unsupported student/PAYG SKUs, compute & storage consume credit / Pay-As-You-Go fees continuously while running. | **`UNVERIFIED`** regional price (`INR`/`USD`) & student free-service inclusion. | `https://azure.microsoft.com/en-us/pricing/details/postgresql/flexible-server/` & Azure Pricing Calculator |
| **Azure App Service (Linux)** | Free `F1` tier is typically listed under Always-Free (strict `1 hr/day` compute, `1 GB` disk, no custom VNet Integration); `B1 Basic` is a paid tier. | **`UNVERIFIED`** regional SKU rate & VNet feature eligibility. | `https://azure.microsoft.com/en-us/pricing/details/app-service/linux/` |
| **Azure Blob Storage** | Standard LRS small volume (`5 GB` Hot/Cool + `20k` read / `10k` write ops/mo) listed in Azure Free Account 12-month/free structures; overages are metered Pay-As-You-Go. | **`UNVERIFIED`** exact regional LRS per-GB & operation rates. | `https://azure.microsoft.com/en-us/pricing/details/storage/blobs/` |
| **Azure Key Vault** | Standard secret operations include modest free-account allowance (`10k` ops/mo in documentation); standard operations are metered per 10k calls afterward. | **`UNVERIFIED`** regional operation fee & offer match. | `https://azure.microsoft.com/en-us/pricing/details/key-vault/` |
| **Microsoft Power BI** | **Power BI Desktop** (Windows local authoring & local `.pbix` viewing) is **free**; sharing/collaborating in cloud **Power BI Service** workspaces requires paid **Power BI Pro** (per-user) or **Microsoft Fabric F64+ / Premium capacity** (`Free` cloud users cannot share/view Pro-shared workspaces without Premium/Fabric capacity). | **`UNVERIFIED`** exact local currency Pro price — avoided completely in `v1.9.0` by using local `.pbix` Import Mode! | `https://powerbi.microsoft.com/en-us/pricing/` & Microsoft Learn Power BI Licensing Docs |

### 8.4 Cost Protection, Resource Shutdown & Cleanup Procedures (`MANDATORY`)
1. **Isolated Resource Group:** Provision all cloud resources strictly inside one dedicated group (`rg-finops-auditor-demo`) so clean tear-down takes one command.
2. **Stop PostgreSQL Flexible Server When Idle:** Unlike serverless scale-to-zero, Flexible Server bills compute whenever running. Run `az postgres flexible-server stop --resource-group rg-finops-auditor-demo --name finops-pg-demo` between development/grading sessions (minimal storage billing still applies unless decommissioned).
3. **Azure Budget & Credit Alerts:** Immediately upon account creation, configure **Azure Cost Management Alerts** at `\$10`, `\$25`, and `\$50` thresholds targeting your student email in the Azure Portal.
4. **Full Post-Demo Teardown:** Once university demonstration completes (preserving `.pbix` in Import Mode + local SQL backup), run `az group delete --name rg-finops-auditor-demo --yes --no-wait` and verify zero active meters in Azure Portal.

---

## 9. Security Architecture, Threat Model & Security Checklist

### 9.1 Security Design Baseline (`PLANNED` / `UNVERIFIED`)
Every required security control is preserved cleanly without over-claiming untested controls:
- **Authentication & Passwords:** `Argon2id` password hashing (`argon2-cffi`), short-lived signed JWT access tokens (`15–30 min`), refresh tokens stored as SHA-256 hashes with reuse family revocation, explicit `POST /api/v1/auth/logout` revocation, single-use `password_reset_tokens` (15-min expiry), and `POST /api/v1/auth/login` rate limiting.
- **Authorization & Tenant Isolation:** Backend FastAPI dependencies validate JWT, `users.is_active`, `organization_memberships.role` (`SYSTEM_ADMIN | FINOPS_MANAGER | VIEWER`), and strict `WHERE organization_id = :active_org_id` scoping on every SQL query alongside composite PostgreSQL FKs.
- **Input Validation & Injection Defenses:** Pydantic strict schemas on all API payloads; SQLAlchemy 2.0 parameterized queries via `asyncpg` binary prepared statements preventing stacked/arbitrary SQL injection; server-side file upload validation (extension/MIME allowlist `text/csv`, `application/vnd.ms-excel`, header validation, max 50 MB limit); XSS mitigation via React JSX escaping, strict prohibition of `dangerouslySetInnerHTML`, HTTP security headers (`Strict-Transport-Security`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, restrictive `Content-Security-Policy`), and CSV export formula-injection prefixing (`'` before `=`, `+`, `-`, `@`, `\t`, `\r`).
- **Network, Transport & Secrets:** HTTPS/TLS 1.3 enforced on deployed traffic; TLS (`sslmode=require`) required for Azure PostgreSQL; zero `0.0.0.0` Azure DB firewall access (`/32` temporary rule only for Power BI refresh); zero secrets in Git (`.env.example` only; `.env` local dev; Azure Key Vault in deployment); sanitized error responses omitting stack traces/SQL internals.
- **Audit Logs:** Governance & security actions append immutably to `audit_logs` (`REVOKE UPDATE, DELETE, TRUNCATE` + `trg_audit_logs_immutable`), viewable strictly by `SYSTEM_ADMIN`.

### 9.2 STRIDE Threat Model (`PLANNED`)
| Threat Category | Attack Scenario | Planned Countermeasure (`v1.9.0`) |
|---|---|---|
| **Spoofing** | Credential brute-force or token replay | `Argon2id` hashing, login rate limit (`HTTP 429`), short-lived JWT + hashed refresh token family revocation. |
| **Tampering** | Altering cost amounts, FX math, or `audit_logs` | Trigger-validated FX snapshots (`trg_validate_cost_record_fx_snapshot`), `REVOKE UPDATE/DELETE` + trigger on `audit_logs`, parameterized queries. |
| **Repudiation** | Admin denies deleting rules, modifying budgets, or exporting data | Immutable `audit_logs` capturing `user_id`, `organization_id`, `action`, `resource_type`, `resource_id`, `ip_address`, `details_json`, `created_at`. |
| **Information Disclosure** | Unauthorized role views audit logs; Power BI reads raw `users` table; cross-org query | Backend 3-role RBAC checks, org-scoped `WHERE` + composite FKs (plus tested SQL RLS isolation script), `pbi_reader` `REVOKE ALL` on base tables (`view_pbi_*` only), TLS + `/32` DB firewall. |
| **Denial of Service** | Uploading giant/malformed CSVs to exhaust memory | Strict 50 MB size limit, MIME/header validation, streaming chunked parsing (`<= 1,000` rows/commit), `ingestion_row_errors` line cap. |
| **Elevation of Privilege** | `VIEWER` or `FINOPS_MANAGER` invokes user creation or audit logs | FastAPI `require_role(...)` guard enforcing `SYSTEM_ADMIN` -> `HTTP 403 Forbidden`. |

### 9.3 Security Controls Verification Checklist (`PLANNED` / `UNVERIFIED`)
> *Do NOT mark any box below until built and verified with recorded test evidence:*
- [ ] `Argon2id` password hashing, refresh revocation on logout/reset, and brute-force rate limiting tested (`UNVERIFIED`).
- [ ] Backend RBAC enforced across all endpoints (`SYSTEM_ADMIN` vs `FINOPS_MANAGER` vs `VIEWER` returning `HTTP 403` on unauthorized calls) (`UNVERIFIED`).
- [ ] Cross-tenant negative SQL isolation test (`Org Alpha` vs `Org Beta` across `cost_records`, `budgets`, `audit_logs`) passed (`UNVERIFIED`).
- [ ] Parameterized SQLAlchemy queries verified; zero raw SQL string interpolation (`UNVERIFIED`).
- [ ] Upload validation (`>50MB`, non-CSV MIME, malformed rows logged to `ingestion_row_errors`) and CSV formula sanitization (`=CMD(...)`) tested (`UNVERIFIED`).
- [ ] `audit_logs` immutability (`UPDATE`/`DELETE` failure for `app_user` + trigger) verified (`UNVERIFIED`).
- [ ] Power BI `pbi_reader` role denied direct access to base tables and `view_monthly_cost_summary` (`UNVERIFIED`).
- [ ] HTTPS/TLS, restricted Azure PostgreSQL firewall (zero `0.0.0.0`), Key Vault secret resolution, and security HTTP headers verified when deployed (`UNVERIFIED`).

---

## 10. Complete REST API Specification (`/api/v1`, `PLANNED`)

Every endpoint enforces JSON request/response envelopes, Pydantic validation, server-verified authenticated `organization_id` binding from the caller's verified JWT + active `organization_memberships` (never trusting client-supplied org headers; except Public routes), and explicit RBAC dependencies:

| # | Method & Path | Purpose | Required Role | Request Data | Expected Response | Validation & Error Behavior |
|---|---|---|---|---|---|---|
| 1 | `POST /api/v1/auth/login` | Authenticate user & issue tokens | Public | `{ email, password }` | `200 OK`: `{ access_token, token_type, user, organization, refresh_cookie/token }` | `401` invalid credentials / inactive user (`is_active=false`); `429` rate limit exceeded; `422` malformed email/empty password. |
| 2 | `POST /api/v1/auth/refresh` | Rotate refresh token pair | Public (valid refresh token) | Cookie or `{ refresh_token }` | `200 OK`: `{ access_token, refresh_token }` | `401` expired/revoked/reused token (revokes entire token family). |
| 3 | `POST /api/v1/auth/logout` | Revoke active refresh session | Authenticated (All 3 roles) | Active token / `{ refresh_token }` | `200 OK`: `{ message: "Logged out" }` + `audit_logs` | `401` missing/invalid access JWT. |
| 4 | `GET /api/v1/auth/me` | Return current user profile, org & role | Authenticated (All 3 roles) | Bearer JWT | `200 OK`: `{ user, organization, role }` | `401` invalid JWT or deactivated user. |
| 5 | `POST /api/v1/auth/password-reset/request` | Generate single-use 15-min reset token | Public | `{ email }` | `202 Accepted`: `{ message, demo_reset_token? (dev only) }` | Uniform response (prevents email enumeration); `422` invalid email; `429` rate limit. |
| 6 | `POST /api/v1/auth/password-reset/confirm` | Reset password & revoke active sessions | Public | `{ token, new_password }` | `200 OK`: `{ message: "Password updated" }` | `400/401` expired or already-used token; `422` weak password (`<10` chars). |
| 7 | `GET /api/v1/users` | List organization users & roles | `SYSTEM_ADMIN` | Query: `page, page_size, is_active` | `200 OK`: `{ items: [...], total }` | `403` for `FINOPS_MANAGER`/`VIEWER`. |
| 8 | `POST /api/v1/users` | Provision new user into organization | `SYSTEM_ADMIN` | `{ email, full_name, password, role }` | `201 Created`: `{ user, role }` + `audit_logs` | `403` non-admin; `409` duplicate email; `422` invalid role. |
| 9 | `PATCH /api/v1/users/{user_id}` | Update user role or activate/deactivate | `SYSTEM_ADMIN` | `{ role?, is_active?, full_name? }` | `200 OK`: updated user + `audit_logs` | `403` non-admin; `400` self-deactivation/last-admin removal blocked; `404` unknown user in org. |
| 10 | `GET /api/v1/organization` | View organization metadata & currency | All 3 roles | Bearer JWT | `200 OK`: `{ id, name, slug, default_currency }` | `401` unauthenticated. |
| 11 | `PATCH /api/v1/organization` | Update organization display name/settings | `SYSTEM_ADMIN` | `{ name }` | `200 OK`: updated organization + `audit_logs` | `403` non-admin; `422` blank name (`default_currency` immutable once cost records/budgets exist -> `409`). |
| 12 | `GET /api/v1/teams` | List teams in organization | All 3 roles | Query: `page, page_size` | `200 OK`: `{ items: [...] }` | `401` unauthenticated. |
| 13 | `POST /api/v1/teams` | Create new team | `SYSTEM_ADMIN` | `{ name, cost_center_code? }` | `201 Created`: team object | `403` non-admin; `409` duplicate team name in org. |
| 14 | `PATCH /api/v1/teams/{team_id}` | Rename or update team cost center | `SYSTEM_ADMIN` | `{ name?, cost_center_code? }` | `200 OK`: updated team | `404` team outside active org; `409` duplicate name. |
| 15 | `GET /api/v1/projects` | List projects (`include_archived?`) | All 3 roles | Query: `team_id?, include_archived?` | `200 OK`: `{ items: [...] }` | `401` unauthenticated. |
| 16 | `POST /api/v1/projects` | Create project under team | `SYSTEM_ADMIN` | `{ team_id, name, description? }` | `201 Created`: project object | `403` non-admin; `404/400` invalid `team_id` in org; `409` duplicate project name. |
| 17 | `PATCH /api/v1/projects/{project_id}` | Update metadata or archive project (`is_archived`) | `SYSTEM_ADMIN` | `{ name?, description?, is_archived? }` | `200 OK`: updated project | `404` project outside active org; `409` duplicate name. |
| 18 | `GET /api/v1/cloud-accounts` | List billing source accounts (`AWS`/`AZURE`) | All 3 roles | Query: `is_active?` | `200 OK`: `{ items: [...] }` | `401` unauthenticated. |
| 19 | `POST /api/v1/cloud-accounts` | Register CSV or synthetic cloud source | `SYSTEM_ADMIN` | `{ provider, connection_mode, account_name, account_identifier }` | `201 Created`: account object + `audit_logs` | `403` non-admin; `422` unsupported provider (`GCP`) or unenabled `LIVE_API`; `409` duplicate identifier. |
| 20 | `POST /api/v1/imports/csv` | Upload, validate & import billing CSV | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Multipart form: `cloud_account_id`, `file`, `restatement_mode?` | `201 Created` (or `202`): batch summary `{ id, status, total_rows, ingested_rows, revised_rows, duplicate_rows, conflict_skipped_rows, unallocated_rows }` | `403` `VIEWER`; `400` invalid MIME/CSV headers; `413` `>50MB`; `409` invalid mode/conflict. Stored CSV written cleanly + rollback on DB error. |
| 21 | `POST /api/v1/imports/synthetic` | Generate & import 90-day synthetic dataset | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ cloud_account_id?, scenario_seed? }` | `201 Created`: batch summary + `audit_logs` | `403` `VIEWER`; `404` invalid `cloud_account_id`. |
| 22 | `GET /api/v1/imports/batches` | List import batches & processing telemetry | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Query: `page, page_size, status?` | `200 OK`: `{ items: [...] }` | `403` `VIEWER`. |
| 23 | `GET /api/v1/imports/batches/{batch_id}/errors` | View row errors & dimension conflicts | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Path: `batch_id` | `200 OK`: `{ items: [{ row_number, raw_snippet, error_message }] }` | `403` `VIEWER`; `404` unknown batch in org. |
| 24 | `GET /api/v1/costs` | Paginated billing records & signed amounts | All 3 roles | Query: `start_date, end_date, provider?, service?, project_id?, allocated?, page, page_size` | `200 OK`: `{ items: [...], total }` (provider joined from `cloud_accounts`) | `422` inverted date range (`start_date > end_date`). |
| 25 | `GET /api/v1/costs/unallocated` | Inspect unallocated / partially allocated lines | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Query: `start_date?, end_date?, page, page_size` | `200 OK`: `{ items: [{ cost_record_id, converted_cost_amount, allocated_sum, residual_amount, ... }] }` | `403` `VIEWER` (sees aggregate unallocated total via `/analytics/summary`, not raw unallocated lines). |
| 26 | `GET /api/v1/allocations/rules` | List priority-ordered allocation rules | All 3 roles | Query: `is_active?` | `200 OK`: `{ items: [...targets] }` | `401` unauthenticated. |
| 27 | `POST /api/v1/allocations/rules` | Create direct or shared-split rule + targets | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ rule_name, rule_type, priority, match_*, targets: [{ project_id, pct }] }` | `201 Created`: rule + targets + `audit_logs` | `403` `VIEWER`; `422` target sum `>100.00%` or `DIRECT` rule without single `100%` target; `404` cross-org `project_id`. |
| 28 | `PATCH /api/v1/allocations/rules/{rule_id}` | Update rule criteria/targets or deactivate | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ priority?, is_active?, targets? }` | `200 OK`: updated rule (`FOR UPDATE` locked) | `403` `VIEWER`; `422` invalid target sum; `404` unknown rule. |
| 29 | `POST /api/v1/allocations/apply` | Run tag + rule engine on unallocated/scope | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ start_date?, end_date?, overwrite_automated? }` | `200 OK`: `{ allocated_count, remaining_unallocated_count }` | `403` `VIEWER`; atomic per-batch `ORDER BY id ASC FOR UPDATE`. |
| 30 | `PUT /api/v1/costs/{cost_record_id}/allocations` | Manual transaction split across projects | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ splits: [{ project_id, allocation_percentage }] }` | `200 OK`: computed signed amounts (`TRUNC` rounded) + remaining unallocated | `403` `VIEWER`; `422` sum `>100%`, sign/sum trigger violation, or invalid `project_id` -> full `ROLLBACK`. |
| 31 | `GET /api/v1/budgets` | List monthly budgets & live spend % | All 3 roles | Query: `scope?, period?, is_active?` | `200 OK`: `{ items: [{ ...budget, currency, current_spend, utilization_percent }] }` | `401` unauthenticated. |
| 32 | `POST /api/v1/budgets` | Create monthly org/team/project budget | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ name, scope, team_id?, project_id?, amount, alert_threshold_percent }` | `201 Created`: budget + `audit_logs` | `403` `VIEWER`; `422` mismatched scope vs `team_id`/`project_id` or `amount <= 0`; `409` duplicate name. |
| 33 | `PATCH /api/v1/budgets/{budget_id}` | Update budget limit/threshold (`revision += 1`) | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ amount?, alert_threshold_percent?, is_active? }` | `200 OK`: updated budget + `audit_logs` | `403` `VIEWER`; `404` unknown budget; `422` invalid amount/threshold. |
| 34 | `DELETE /api/v1/budgets/{budget_id}` | Deactivate/remove unused budget | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Path: `budget_id` | `200 OK`: `{ status: "deactivated" }` | `403` `VIEWER`; historical alert-referenced budgets soft-deactivate (`is_active=false`) respecting `ON DELETE RESTRICT`. |
| 35 | `POST /api/v1/budgets/evaluate` | Execute `proc_evaluate_budgets` check | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{}` | `200 OK`: `{ budgets_checked, alerts_generated }` | `403` `VIEWER`. |
| 36 | `GET /api/v1/alerts` | List budget & anomaly alerts | All 3 roles | Query: `is_acknowledged?, severity?, page, page_size` | `200 OK`: `{ items: [...], total }` | `401` unauthenticated. |
| 37 | `GET /api/v1/alerts/unread-count` | Return count of unacknowledged alerts | All 3 roles | Bearer JWT | `200 OK`: `{ unread_count }` | `401` unauthenticated. |
| 38 | `PATCH /api/v1/alerts/{alert_id}/acknowledge` | Mark alert acknowledged with actor trace | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{}` | `200 OK`: `{ id, is_acknowledged: true, acknowledged_by }` | `403` `VIEWER`; `404` alert outside org. |
| 39 | `GET /api/v1/intelligence/anomalies` | List `ANOMALY_SPIKE` alerts & math rationales | All 3 roles | Query: `start_date?, end_date?, service?` | `200 OK`: `{ items: [{ ..., rationale_json }] }` | `401` unauthenticated. |
| 40 | `GET /api/v1/intelligence/recommendations` | List deterministic savings recommendations | All 3 roles | Query: `rule_code?, scope?` | `200 OK`: `{ items: [{ rule_code, title, estimated_monthly_savings, rationale, rationale_json, is_advisory_only: true }] }` | `401` unauthenticated. |
| 41 | `POST /api/v1/intelligence/analyze` | Execute deterministic `INTEL-01`–`04` rules | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ lookback_days?: 30 }` | `200 OK`: `{ anomalies_detected, recommendations_created }` | `403` `VIEWER`; `422` invalid window (`<7` or `>180`). |
| 42 | `GET /api/v1/analytics/summary` | KPI totals (allocated, net unallocated, top driver) | All 3 roles | Query: `start_date, end_date` | `200 OK`: `{ currency, total_spend, allocated_spend, unallocated_spend, budget_utilization_avg }` | `422` invalid dates. |
| 43 | `GET /api/v1/analytics/trends` | Daily/monthly time-series spend trend | All 3 roles | Query: `granularity: daily|monthly, start_date, end_date` | `200 OK`: `{ series: [{ period, total_spend }] }` | `422` invalid granularity. |
| 44 | `GET /api/v1/analytics/breakdown` | Group spend by service, team, project, provider | All 3 roles | Query: `group_by: service|team|project|provider, start_date, end_date` | `200 OK`: `{ items: [{ key, spend, share_percent }] }` | `422` invalid `group_by`. |
| 45 | `GET /api/v1/reports/export` | Generate sanitized CSV or PDF cost report | All 3 roles | Query: `format: csv|pdf, start_date, end_date` | `200 OK`: File download (`text/csv` formula-sanitized or `application/pdf`) + `audit_logs` | `422` invalid format/date range. |
| 46 | `GET /api/v1/audit-logs` | Inspect immutable governance audit logs | `SYSTEM_ADMIN` | Query: `action?, start_date?, end_date?, page, page_size` | `200 OK`: `{ items: [...], total }` | `403` `FINOPS_MANAGER`/`VIEWER`. |
| 47 | `GET /api/v1/health` | Service + PostgreSQL liveness check | Public | None | `200 OK`: `{ status: "ok", database: "connected" }` | `503 Service Unavailable` if DB ping fails (omits secrets/traces). |
| 48 | `GET /api/v1/exchange-rates` | List configured FX rates (global & org-specific) | All 3 roles | Query: `base_currency?, target_currency?, active_on?` | `200 OK`: `{ items: [...] }` | `401` unauthenticated; `422` invalid ISO-4217 code. |
| 49 | `POST /api/v1/exchange-rates` | Create immutable FX rate window | `SYSTEM_ADMIN` | `{ base_currency, target_currency, rate, effective_date, expires_at?, source }` | `201 Created`: rate object + `audit_logs` | `403` non-admin; `422` `rate <= 0` or `expires_at < effective_date`; `409` duplicate active window (existing referenced rates protected by `trg_protect_referenced_fx_rates`). |
| 50 | `POST /api/v1/costs/revalue-fx` | Recompute converted amounts & reconcile splits | `SYSTEM_ADMIN` | `{ start_date, end_date, target_currency? }` | `200 OK`: `{ records_revalued, allocations_reconciled, budgets_evaluated }` + `audit_logs` | `403` non-admin; `422` missing FX rate coverage -> full `ROLLBACK`; updates snapshot columns atomically & preserves manual split percentages + calls `proc_evaluate_budgets`. |

---

## 11. Architectural Trade-Offs

### 11.1 Primary Trade-Off: Modular Monolith vs. Microservices
| Dimension | Modular Monolith (**Chosen for v1.9.0**) | Microservices Architecture (Rejected for Initial Release) |
|---|---|---|
| **Development Velocity** | Single FastAPI Python codebase + typed schemas; shared DB transaction session across cost ingestion, allocation, and budget evaluation. | Requires separate repos/packages, gRPC/REST internal contracts, distributed tracing, and boilerplate API gateways. |
| **Deployment Simplicity** | Single backend service (`uvicorn` / Azure App Service) + PostgreSQL 16 + static SPA bundle. Easy local startup and live university demo. | Requires orchestrating 5+ services, broker queues (RabbitMQ/Kafka), Kubernetes/Container Apps mesh, and cross-service networking. |
| **Operational Overhead** | Zero message-broker maintenance, single centralized stdout log stream, straightforward `.env` config, runs safely inside modest student credits. | High memory/compute cost exceeding student credits; frequent failure modes from service discovery or broker desync. |
| **Debugging & Testing** | Full-stack integration tests (`pytest` + single FastAPI `TestClient` + local PG 16) verify CSV -> DB -> Allocation -> Budget -> Alert atomically in one debugger. | Bugs span network hops requiring distributed correlation IDs, eventual consistency retries, and complex contract mocks. |
| **Internal Boundaries & Future Migration Path** | Code organized into isolated service packages (`app/modules/{auth,costs,allocations,budgets,intelligence,audit}`) calling explicit Python service interfaces—meaning high-volume modules (e.g., live cloud sync workers) can extract into standalone workers/services in `v2` without rewriting domain logic. | Upfront decomposition premature before domain boundaries or load bottlenecks even exist. |

### 11.2 Secondary Trade-Offs
- **Power BI Import Mode vs. DirectQuery / Embedded:** Import Mode guarantees offline `.pbix` examiner replay without live DB firewall exposure, zero Power BI Embedded licensing charges, and sub-second DAX slicing; trade-off is point-in-time refresh freshness (sufficient for daily billing cycles).
- **Single Primary Organization UX vs. Full Multi-Org Runtime Infrastructure:** Seeding 1 primary org in the web workflow eliminates multi-org signup/email invite tokens/per-org DB credential automation for a solo developer while retaining full `organization_id` FKs + multi-org SQL test coverage for future SaaS expansion.
- **Deterministic Explainable Cost Intelligence vs. Generative AI / ML:** Zero API quota failures, zero vendor data-leak concerns, 100% deterministic unit tests, and exact mathematical auditability (`baseline -> current -> delta -> savings`).

---

## 12. 12-Milestone Implementation Plan (`PLANNED`)

*Implementation begins only after explicit Layer 1 approval of `v1.9.0`. Milestones follow strictly sequential dependencies:*

| # | Milestone Name | Objective | Concrete Deliverables | Dependencies | Acceptance Criteria | Required Completion Evidence |
|---|---|---|---|---|---|---|
| **1** | **Final Specification & Repo Setup** | Lock approved Layer 1 spec & scaffold workspace. | Approved `v1.9.0` docs; `backend/`, `frontend/`, `database/`, `.env.example`, Docker Compose + native PG setup guide. | User Layer 1 sign-off | Clean repo tree matching planned modular structure; zero secrets committed. | Git commit hash + verified `git status` & `.env.example` check. |
| **2** | **Local PostgreSQL & Database Implementation** | Deliver & verify complete 3NF RDBMS layer (`19` core tables). | `database/migrations/001_initial_schema.sql`, `001_demo_data.sql` (`2` orgs), `queries/001..004.sql`, `tests/001..003.sql`. | Milestone 1 | All 19 tables, FKs, checks, indexes, views, triggers, `proc_evaluate_budgets`, and transactions run cleanly on PG 16. | Recorded `SELECT version();` + verbatim `psql` execution logs passing all constraint, isolation & allocation SQL tests. |
| **3** | **FastAPI Backend & Database Integration** | Build FastAPI modular core & SQLAlchemy async layer. | FastAPI app skeleton, `asyncpg` session factory, Alembic wiring, `GET /api/v1/health`, structured error/logging middleware. | Milestone 2 | App connects to local PG 16; `/health` returns `200`; Alembic checks match schema. | Automated integration test output for `/health` + startup log. |
| **4** | **Auth, 3-Role RBAC & Security Foundation** | Implement `Argon2id`, JWT/refresh rotation & backend RBAC. | Auth endpoints (`/login`, `/refresh`, `/logout`, `/me`, `/password-reset/*`), user CRUD, security headers, `audit_logs` append helper. | Milestone 3 | `SYSTEM_ADMIN`/`FINOPS_MANAGER`/`VIEWER` enforced server-side; `audit_logs` rejects app `UPDATE`/`DELETE`. | Passing `pytest` suite covering login, deactivation, reset replay rejection, `403` RBAC matrix & audit immutability. |
| **5** | **React Frontend & Core Dashboard Shell** | Build responsive SPA shell, auth flow & navigation. | Vite + React + TS + Tailwind + Recharts app, login view, role-gated nav, admin user panel, health/error handling. | Milestone 4 | User logs in, sees role-appropriate navigation, views API errors gracefully without raw stack traces. | Playwright/Vitest/build pass (`npm run build`) + verified login screenshot/DOM test. |
| **6** | **Module 1: Cloud Cost Tracking** | Implement CSV/synthetic ingestion & cost dashboards. | CSV parser/validator, Blob/local file store, `PROVIDER_ID_EXACT`/`DIMENSION_AGGREGATED` dedup, FX conversion, `/costs` & `/analytics/*` UI. | Milestones 3, 4, 5 | Imports 1k–50k CSV rows + signed credits without duplicates; rejects conflicting partials; renders monthly Recharts trends. | Passing `pytest` dedup/signed/FX tests + sample batch report + UI screenshot/checks. |
| **7** | **Module 2: Cost Allocation** | Implement rules engine, shared splits & unallocated workflow. | Rules/targets API & UI, `/allocations/apply`, `PUT /costs/{id}/allocations` (`FOR UPDATE` + signed `TRUNC` rounding), unallocated view. | Milestone 6 | Shared percentage splits reconcile to 4 decimals; manual & automated splits prevent >100% or sign mismatch via DB rollback. | Passing concurrency/rounding `pytest` + live verification showing zero cent discrepancy (`allocated + unallocated = total`). |
| **8** | **Module 3: Budget Management** | Implement monthly budgets, overrun checks & in-app alerts. | Budgets CRUD, `proc_evaluate_budgets` wiring, `/alerts` unread counter, acknowledge workflow, dashboard utilization bars. | Milestone 7 | Org/Team/Project budgets calculate UTC monthly net spend (with credits); breach generates single idempotent alert (`WARNING`/`CRITICAL`). | Passing budget & alert idempotency `pytest` + DB check confirming ack preserved across re-runs. |
| **9** | **Module 4: Cost Intelligence** | Implement deterministic explainable anomaly & savings engine. | `INTEL-01`–`INTEL-04` analyzers persisting `rationale_json` into `alerts` & `cost_recommendations`, UI insight cards + sanitized CSV/PDF export. | Milestones 6, 8 | Synthetic Day-45 spike, weekend idle compute & untagged drivers detected with accurate plain-English numerical explanations; CSV formula-sanitized. | Passing deterministic analyzer unit/integration tests + verified exported CSV escaping leading `=`, `+`, `-`, `@`. |
| **10** | **Azure Deployment & Blob Storage Integration** | Verify cloud pricing/offers, deploy DB & Blob Storage cleanly. | Verified pricing checklist, Azure PG Flexible Server + Blob container + Web App/Key Vault provisioning + post-demo teardown runbook. | Milestones 1–9 (or local parity complete) | App connects over TLS to Azure PG + Azure Blob Storage cleanly without `0.0.0.0` firewall access. | Verified live URL/health log + Azure Blob artifact check + Portal budget alert screenshot (or documented fallback if offline grading chosen). |
| **11** | **Power BI Reporting (`.pbix` Deliverable)** | Build offline university `.pbix` analytical workbook. | Signed `view_pbi_*` views queried via `pbi_reader` in Import Mode; Executive Overview, Team/Project Splits, Budget Variance, Tag Hygiene pages. | Milestones 2, 7, 8 | `.pbix` refreshes cleanly via TLS `/32` rule, totals match React dashboard exactly, `pbi_reader` denied base tables. | `.pbix` file in repo + negative SQL privilege check (`permission denied` on `cost_records`/`users`). |
| **12** | **End-to-End Testing, Security Audit & Demo Pack** | Full regression, security check & final academic presentation. | Full `pytest` + SQL test suite report, GitHub Actions CI green, `README` runbook, recorded verification logs, live demo walkthrough. | Milestones 1–11 | Zero failing tests; all `v1.9.0` traceability rows backed by observed command outputs (`SELECT version()`, `pytest`, `psql`). | Complete CI test summary log, security checklist sign-off with attached evidence links, live academic demo readiness. |

---

## 13. Final Layer 1 Validation & Approval Gate (`PLANNED` / `UNVERIFIED`)

Before marking Layer 1 complete and starting Milestone 1 / Milestone 2 implementation:
- [ ] **SaaS Simplicity & Clarity:** Confirmed 1 primary organization in runtime UI (multi-tenant schema-ready with 2-org SQL isolation tests), **3 roles** (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`), no premature payment/SaaS billing bloat.
- [ ] **4 Core Modules Aligned:** Cost Tracking, Cost Allocation (signed splits + largest-remainder rounding), Budget Management (monthly budgets + `proc_evaluate_budgets` + alerts), and Deterministic Explainable Cost Intelligence (`INTEL-01`–`INTEL-04`) match across FRs, DB schema, API specs, and milestones.
- [ ] **University RDBMS & DP-900 Criteria Intact:** `19` core normalized 3NF tables (`4` future tables documented cleanly without deletion), views (`HAVING ... <> 0`), stored procedure, triggers, explicit transaction commit/rollback scripts, DP-900 Structured/Semi-Structured/Unstructured mapping, and verified Power BI Import Mode model.
- [ ] **Honest Security & Pricing Posture:** `PLANNED` / `UNVERIFIED` preserved across unbuilt controls (RLS, HTTPS, Azure pricing/offers, `pytest` runs) and shutdown procedures documented cleanly.

*End of System Design Document `v1.9.0`.*
