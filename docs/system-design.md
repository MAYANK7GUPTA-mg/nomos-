# Cloud Cost Allocation Auditor (Nomos) — System Design Document (Layer 1 & v2.1.0 Evolution)

**Status:** UPDATED DESIGN SPECIFICATION (`v2.1.0`) — Preserves Core `v2.0.0` Baseline & Documents Implemented Upgrades  
**Project:** Cloud Cost Allocation Auditor (**Nomos — Cloud Governance Engine**)  
**Scope:** Solo Third-Semester University Main Project / Multi-Workspace Modular FinOps SaaS Architecture  
**Version:** 2.1.0 — Implemented Architecture Alignment & Multi-Workspace Evolution  
**Date:** 2026-11-28  
**Preserved Baseline Archive:** [`docs/system-design-v2.0.0.md`](file:///C:/Users/mayan/OneDrive/Desktop/cloud-cost-allocation-auditor/docs/system-design-v2.0.0.md) (`v2.0.0` untouched snapshot)  
**Baseline Continuity:** Preserves 100% of the core RDBMS 3NF architecture, database integrity triggers, stored procedure (`proc_evaluate_budgets`), deterministic `INTEL-01`–`INTEL-04` engine, Power BI reporting isolation, and security rigor from `v2.0.0`, while incorporating the implemented `v2.1.0` multi-workspace tenancy (`INDIVIDUAL` / `ORGANIZATION`), OAuth 2.0 SSO, invitation onboarding, ingestion batch deletion, project management, live in-app notification bar/audio feedback, dynamic currency reporting, and Nomos Aurora UI upgrades.

> [!IMPORTANT]
> **Implementation Status Matrix (Verified `v2.1.0` vs. Remaining `PLANNED` Targets):**
> - **Implemented & Locally Verified (`FastAPI` + `PostgreSQL 16` + `React/Vite/Vitest`):** Modular monolith backend (`app/modules/*`), SQLAlchemy 2.0 schema + `database/migrations/001_initial_schema.sql` + `backend/migrations/001_workspaces_and_invitations.sql`, Google/Microsoft OAuth 2.0 SSO, `INDIVIDUAL` + `ORGANIZATION` workspace switching & member invitations, CSV ingestion & batch removal (`DELETE /costs/ingest/batches/{batch_id}`), project create/rename (`POST`/`PATCH /projects`), allocation rule & manual TRUNC split engine, monthly budget stored-procedure evaluation, inline top-bar Bell notification banner + sound/vibration feedback, currency-aware `INTEL-01`–`INTEL-04` intelligence analytics, and comprehensive `pytest` + `vitest` test coverage.
> - **Still `PLANNED / UNVERIFIED`:** Production cloud provisioning (Azure App Service/PG Flexible Server or Cloudflare Pages + Cloudflare Tunnel deployment) and external Power BI Desktop `.pbix` packaging (`Milestone 10–12` deliverables).

---

## 1. Project Overview & Executive Summary

### 1.1 Executive Summary
Modern software engineering organizations deploy infrastructure across heterogeneous multi-cloud environments (predominantly Microsoft Azure and Amazon Web Services). As microservices, serverless components, ephemeral pipelines, and container clusters proliferate, cloud expenditures fracture across disjointed organizational units. Without automated cost attribution, real-time visibility, and proactive financial governance, engineering teams experience severe bill shock, unallocated shared infrastructure expenses, and undetected monthly budget overruns.

**Cloud Cost Allocation Auditor** is an open, secure, and demonstrable FinOps web application designed specifically to be **realistically implementable, testable, and demonstrable by a solo university student** while strictly fulfilling all academic RDBMS, Cloud/DP-900, Power BI Analytics, and SaaS architecture standards.

The application ingests cloud billing line items from standard CSV exports and deterministic synthetic fixtures, normalizes monetary spend across cloud providers and currencies, allocates shared and direct infrastructure costs to projects using deterministic rules and mathematical rounding reconciliation, monitors monthly spending against hierarchical budgets, alerts stakeholders to threshold breaches and cost spikes, and provides transparent, explainable, cost-based heuristics for infrastructure optimization—all without requiring expensive third-party enterprise tools, fragile external LLMs, or complex distributed microservices.

---

## 2. Problem Statement

1. **Attribution Deficit & Untagged Infrastructure:** Cloud provider invoices aggregate expenses at the account or subscription level, obscuring which team, project, or service drove a cost surge. Shared infrastructure—such as Kubernetes nodes, NAT gateways, container registries, and shared databases—frequently lacks tags, leaving significant portions of cloud bills unallocated.
2. **Reporting Lag & Delayed Feedback:** Native cloud billing reporting operates with a 24–48 hour ingestion latency. Disconnected spreadsheets and monthly manual reconciliations discover budget overruns weeks after the billing cycle has concluded.
3. **Rigid & Costly Tooling:** Enterprise FinOps platforms (e.g., CloudHealth, Apptio) are prohibitively expensive for mid-sized organizations, academic departments, and student environments. Software teams require a self-contained, auditable system with transparent attribution logic.
4. **Safety in Optimization & Heuristics:** Automated script-driven resource termination or black-box resizing poses unacceptable operational risk. Engineers require actionable, advisory-only cost intelligence backed by auditable data provenance and clear mathematical heuristics, rather than destructive automated scripts.
5. **Billing Data vs. Utilization Confusion:** A critical pitfall in cloud financial management is confusing *invoiced billing quantities* (e.g., provisioned VM hours, allocated gigabytes, data transfer volumes) with *real-time runtime utilization* (actual CPU load, physical RAM pressure, disk IOPS). This system enforces a strict boundary: it analyzes financial billing records and provisioned SKU tiers, **never** falsely claiming that billing meters represent physical hardware utilization metrics.

---

## 3. Objectives & Scope Boundary

### 3.1 Core Objectives
- **Single-Student Achievability:** Constrain the technical architecture to a clean, maintainable **Modular Monolith** running a single backend process, a PostgreSQL 16 database, and a React SPA web interface, eliminating operational fragility.
- **Academic RDBMS Rigor:** Deliver a fully normalized Third Normal Form (3NF) relational schema exceeding university requirements (19 active core tables), complete with primary/foreign keys, composite tenant constraints, database-level triggers, stored procedures, multi-table views, explicit ACID transactions, and index optimizations.
- **DP-900 & Cloud Alignment:** Clearly classify and manage Structured, Semi-Structured, and Unstructured data across Azure Database for PostgreSQL Flexible Server, PostgreSQL JSONB, and Azure Blob Storage, backed by strict cloud cost-protection and teardown procedures.
- **Power BI Analytics:** Provide an offline-gradable Power BI Desktop report (`.pbix`) in **Import Mode**, connecting via a dedicated least-privilege database role to sanitized reporting views, guaranteeing complete tenant isolation without paid cloud workspace licenses.

### 3.2 Initial Release (`v1.9.0`) vs. Future Enhancements (`v2+`)

To prevent scope creep and guarantee high software quality, the project draws an explicit boundary between what is implemented and demonstrated for the Initial Release versus what is deferred:

| Capability Area | Initial Release (`v1.9.0` Mandatory Baseline) | Future Enhancements (`v2+` Deferred Roadmap) |
|---|---|---|
| **Client Interface** | **Responsive Web Application (React + TypeScript + Vite + Recharts)** | Native Windows Desktop App (Tauri + Rust system tray / toast notifications). |
| **Tenancy Model** | **Single primary organization in runtime UI**, backed by full `organization_id` foreign keys & composite tenant constraints in DB, with a 2nd seeded organization in SQL test scripts to prove cross-tenant isolation. | Self-serve multi-tenant organization onboarding wizard, organization switcher dropdown, and automated dynamic per-org DB role provisioning (`pbi_tenant_principals`). |
| **RBAC Roles** | **3 Backend-Enforced Roles:** `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`. | Granular per-project delegation (`Project Manager` role + `project_assignments` ACL table). |
| **Architecture Style** | **Modular Monolith** (single FastAPI service + PostgreSQL 16 + static SPA). | Extracted microservices, distributed worker queues, Redis cache, or Kafka brokers. |
| **Billing Ingestion** | **CSV File Uploads (AWS & Azure formats up to 50 MB)** + **Deterministic 90-Day Synthetic Dataset Generator** (`connection_mode IN ('CSV_ONLY', 'SYNTHETIC')`). | Live continuous polling of AWS Cost Explorer API / Azure Cost Management API (`LIVE_API` connection mode deferred to v2). |
| **Cost Allocation** | Direct tag matching, priority-ordered direct rules, shared percentage splits, manual splits, sign-aware largest-remainder rounding (`TRUNC(..., 4)`), dynamic unallocated residuals (`HAVING ... <> 0`), enforced by deferred constraint trigger on final transaction state. | Multi-level hierarchical cascading allocation trees, machine-learning-assisted tag clustering. |
| **Budget Management** | **Monthly Budgets** at Organization, Team, and Project scopes (`period = 'MONTHLY'` exclusively); UTC evaluation via stored procedure `proc_evaluate_budgets`; in-app threshold alerts. | **Quarterly Budgets**, annual multi-year financial forecasting, automated budget auto-scaling. |
| **Cost Intelligence** | **Deterministic & Explainable Rules (`INTEL-01`–`INTEL-04`)** persisting mathematical rationales (`rationale_json`) and cost-based heuristics (non-production off-hours patterns & steady-state commitment evaluation). | Generative AI integration, Azure OpenAI Copilot, natural language querying. |
| **Analytics & Power BI** | **Power BI Desktop (Import Mode)** connecting over TLS via dedicated `pbi_reader` role restricted strictly to 4 sanitized reporting views filtered to the primary demonstration organization (`slug = 'primary-org'`). | Dynamic multi-tenant role generation (`pbi_tenant_principals` + `pbi_org_<slug>`), Power BI Service cloud publishing / Pro workspace sharing. |
| **Alert Notifications** | **In-app Alert Center** (`alerts` table) with unread badge counter, severity tiers, and actor-attributed acknowledgement. *(Extended in `v2.1.0` with an inline header Notifications popover, dismissible mini-banner near the bell, and Web Audio/vibration release feedback.)* | External transactional email (Azure Communication Services), SMS, Slack, or Microsoft Teams webhooks. |
| **Commercial SaaS** | Single institutional / educational deployment (no commercial billing). | Stripe / Razorpay payment gateways, seat quotas, SaaS subscription plans, trial timers. |

> [!NOTE]
> **`v2.1.0` Implemented Evolutions Beyond Initial `v1.9.0`/`v2.0.0` Baseline:**  
> While retaining every foundational RDBMS and FinOps concept above, **`v2.1.0`** promoted two `v2+` capabilities cleanly into the implemented codebase without altering core ledger semantics: (1) **Dual `INDIVIDUAL` & `ORGANIZATION` workspaces with workspace switching and tokenized email invitations** (`backend/migrations/001_workspaces_and_invitations.sql`, extending RBAC roles with `OWNER` and `ADMIN` alongside `SYSTEM_ADMIN`, `FINOPS_MANAGER`, and `VIEWER`); and (2) **Google & Microsoft OAuth 2.0 SSO** alongside `Argon2id` local login. Full details of all `v2.1.0` additions are documented in Section 16A below.

---

## 4. Target User Roles & 3-Role RBAC Matrix

The system implements strict **Role-Based Access Control (RBAC)** enforced on the backend by FastAPI dependency injection. The frontend route guards improve user experience, but authorization decisions are executed solely by server-side middleware verifying the caller's authenticated identity and organization membership.

### 4.1 Role Definitions
1. **`SYSTEM_ADMIN` (System Administrator):**
   - Holds overarching technical and administrative authority for the organization.
   - Manages organization profile settings, exchange rates, currency revaluations, team structures, project registries, and cloud account sources.
   - Provisions new user accounts, updates user roles, and toggles user deactivation (`is_active = FALSE`).
   - Has exclusive access to inspect the immutable security audit log (`audit_logs`).
2. **`FINOPS_MANAGER` (FinOps Manager):**
   - Manages daily financial governance, cost ingestion, and budget operations.
   - Uploads billing CSV files, triggers synthetic demo data generation, and inspects import batch diagnostics.
   - Configures priority-ranked cost allocation rules (`allocation_rules`, `allocation_rule_targets`) and executes manual cost allocations.
   - Creates and updates monthly budgets, triggers budget evaluation procedures, and acknowledges active alerts.
   - Executes deterministic Cost Intelligence analysis runs and reviews advisory findings.
3. **`VIEWER` (Read-Only Viewer):**
   - Business stakeholder, executive, or team member requiring visibility into cloud spending.
   - Has read-only access to organization-wide cost dashboards, monthly spend trends, team and project breakdowns, active budget utilization bars, and Cost Intelligence recommendations.
   - Views aggregate unallocated spend totals on summary dashboards, but is restricted from viewing raw unallocated billing line items (`/costs/unallocated`) or modifying allocations.
   - Can download formula-sanitized CSV and PDF financial summary reports.

### 4.2 Comprehensive RBAC Permission Matrix

| Functional Capability / API Scope | `SYSTEM_ADMIN` | `FINOPS_MANAGER` | `VIEWER` |
|---|:---:|:---:|:---:|
| **Manage Organization Profile & Currency** | ✅ | ❌ | ❌ |
| **Manage Exchange Rates & Trigger FX Revaluation** | ✅ | ❌ (Read-only) | ❌ (Read-only) |
| **Create, Deactivate & Manage User Accounts** | ✅ | ❌ | ❌ |
| **Create & Manage Teams and Projects** | ✅ | ❌ (Read-only) | ❌ (Read-only) |
| **Register & Manage Cloud Account Sources** | ✅ | ❌ (Read-only) | ❌ (Read-only) |
| **Upload Billing CSVs & Trigger Synthetic Ingestion** | ✅ | ✅ | ❌ |
| **Inspect Import Batches & Row-Level Error Logs** | ✅ | ✅ | ❌ |
| **View Cost Records & High-Level Spend Dashboards** | ✅ | ✅ | ✅ (Read-only) |
| **Inspect Raw Unallocated Billing Lines (`/costs/unallocated`)** | ✅ | ✅ | ❌ (Forbidden) |
| **Configure Allocation Rules & Target Split Percentages** | ✅ | ✅ | ❌ |
| **Execute Manual / Shared Cost Allocations (`PUT /costs/{id}`)** | ✅ | ✅ | ❌ |
| **Create, Update & Deactivate Monthly Budgets** | ✅ | ✅ | ❌ |
| **Trigger Budget Evaluation Stored Procedure** | ✅ | ✅ | ❌ |
| **View Active Budget Alerts & Utilization Status** | ✅ | ✅ | ✅ (Read-only) |
| **Acknowledge Active Alerts (`PATCH /alerts/{id}`)** | ✅ | ✅ | ❌ |
| **Trigger Cost Intelligence Analysis (`POST /intelligence/analyze`)**| ✅ | ✅ | ❌ |
| **View Cost Intelligence Insights & Advisory Cards** | ✅ | ✅ | ✅ (Read-only) |
| **Export Sanitized Financial Reports (CSV / PDF)** | ✅ | ✅ | ✅ |
| **Inspect Immutable Security Audit Logs (`audit_logs`)** | ✅ | ❌ (Forbidden) | ❌ (Forbidden) |
| **Direct Modification of Live Cloud Infrastructure** | 🚫 *Forbidden* | 🚫 *Forbidden* | 🚫 *Forbidden* |

---

## 5. Functional Requirements (FR)

### 5.1 Module 1: Cloud Cost Tracking
- **FR-1.1 (Multi-Format Billing Ingestion):** Ingest billing line items from AWS Cost and Usage Reports (CUR), Azure Cost Management CSV exports, or a canonical billing template (up to 50 MB), validating MIME type, file size, UTF-8 encoding, and required headers before database parsing.
- **FR-1.2 (Deterministic Synthetic Dataset Generator):** Provide a built-in Python generator and API endpoint that populates 90 days of realistic multi-cloud billing lines simulating seasonal usage, Day-45 spending spikes, idle resources, shared infrastructure, untagged services, and signed negative billing lines.
- **FR-1.3 (Deduplication & Revision Integrity):** Implement a two-tiered deduplication strategy:
  - *Tier 1 (`PROVIDER_ID_EXACT`):* Exact line deduplication based on provider-supplied unique line item IDs (`provider_line_item_id`).
  - *Tier 2 (`DIMENSION_AGGREGATED`):* Canonical dimension hashing for CSVs lacking line IDs (`service | resource_id | region | sku | usage_type | charge_type | currency`).
  - *Cross-Batch Protection:* Under default `restatement_mode = 'PRESERVE_EXISTING'`, conflicting re-uploads of aggregated dimensions from a different batch are rejected into `ingestion_row_errors` (`DIMENSION_AGGREGATED_CROSS_BATCH_CONFLICT`) rather than silently corrupting existing aggregates.
- **FR-1.4 (Signed Billing Amount Support):** Fully support negative billing amounts in `cost_records` (`original_cost_amount` and `converted_cost_amount`) representing cloud provider promotional credits, refunds, enterprise discounts, and billing adjustments.
- **FR-1.5 (Deterministic Currency Conversion & Snapshot Immutability):** Convert foreign billing currencies to the organization's default reporting currency (`default_currency`, e.g., INR or USD) using deterministic rate selection from `exchange_rates`:
  1. *Priority 1:* Active organization-specific exchange rate override (`organization_id = :active_org_id`).
  2. *Priority 2:* Active global platform rate (`organization_id IS NULL`) when no valid organization override exists.
  3. *Deterministic Resolution:* When multiple rates match, select the row with `effective_date <= billing_date AND (expires_at IS NULL OR expires_at >= billing_date)`, ordered by `(organization_id IS NOT NULL) DESC`, `effective_date DESC`, `source_priority ASC`, `id DESC LIMIT 1`.
  4. *Same-Currency & Missing Exchange Rate Handling:* **The system never silently falls back to an implicit column default of 1.000000.** Even when `original_currency = converted_currency` (e.g. USD -> USD or INR -> INR), the ingestion engine requires an explicit identity exchange rate record in `exchange_rates` (`rate = 1.000000`, `source = 'SYSTEM_IDENTITY'`, `source_priority = 1`) and populates `cost_records.exchange_rate_id` accordingly. If no active cross-currency or identity rate exists for the currency pair on `billing_date`, the import fails the affected row with diagnostic code `MISSING_EXCHANGE_RATE`, recording the failure in `ingestion_row_errors` and aborting or skipping that line.
  5. *Prevention of Duplicate Effective-Date Rates:* Enforced at the schema level via partial unique indexes on `(base_currency, target_currency, effective_date, source_priority)`.
  6. *Snapshot Immutability:* Point-in-time snapshot columns (`exchange_rate_id`, `exchange_rate`, `exchange_rate_date`, `exchange_rate_source`, `converted_cost_amount`) are permanently recorded in `cost_records` and verified by database trigger `trg_validate_cost_record_fx_snapshot`, ensuring `converted_currency` strictly equals `organizations.default_currency`.
- **FR-1.6 (Cost Analytics & Trends):** Provide interactive multi-dimensional filtering and time-series aggregation by date range, cloud provider, service name, region, team, project, and allocation status.

### 5.2 Module 2: Cost Allocation
- **FR-2.1 (Direct Tag-Based Allocation):** Automatically match resource tags (`cost_records.tags_json`) containing recognized keys (`Project`, `CostCenter`) directly to registered projects at 100% allocation.
- **FR-2.2 (Priority-Ordered Allocation Rules):** Support configurable rules (`allocation_rules`) evaluated in ascending priority order matching on cloud provider, account, service pattern, resource pattern, or tag key/value pairs.
- **FR-2.3 (Shared Cost Percentage Splits):** Allow an allocation rule to divide costs across multiple projects in `allocation_rule_targets` (e.g., 60% Core API, 40% Data Pipeline for a shared Kubernetes cluster), enforcing `SUM(allocation_percentage) <= 100.00%`.
- **FR-2.4 (Manual Allocation & Remediation):** Permit authorized users (`SYSTEM_ADMIN`, `FINOPS_MANAGER`) to manually assign or split unallocated billing records across projects.
- **FR-2.5 (Signed Allocation Rounding Reconciliation & Deferred Validation):** Enforce sign-aware largest-remainder rounding using PostgreSQL 4-decimal truncation toward zero (`TRUNC((converted_cost_amount * pct) / 100.0, 4)`) and distributing the signed remainder step (`+/- 0.0001`) by descending remainder magnitude and project ID tie-breaker. Database consistency across multi-row inserts, updates, and deletes is enforced at commit time via a PostgreSQL deferred constraint trigger (`trg_validate_cost_allocations_sum`), locking the parent `cost_records` row and validating that total allocations sum to `<= 100.00%` with correct sign bounds.
- **FR-2.6 (Dynamic Unallocated Residuals):** Dynamically compute and expose unallocated residuals `(converted_cost_amount - SUM(allocated_converted_amount))` in summary dashboards and Power BI reporting views (`HAVING ... <> 0`), ensuring no positive charges or negative credits are lost.

### 5.3 Module 3: Budget Management
- **FR-3.1 (Hierarchical Monthly Budgets):** Support spending limits configured exclusively for `MONTHLY` periods at `ORGANIZATION`, `TEAM`, or `PROJECT` scope in the organization's default currency (`organizations.default_currency`), with configurable warning thresholds (default 80%). The initial release database constraint restricts `period = 'MONTHLY'` exclusively; quarterly budgets are removed from active release and deferred to v2.
- **FR-3.2 (UTC-Bounded Stored Procedure Evaluation):** Execute budget evaluations via stored procedure `proc_evaluate_budgets(p_org_id)` using strict UTC month boundaries (`[month_start, next_month_start)`):
  - `ORGANIZATION` scope sums net converted spend across all allocated and unallocated `cost_records`.
  - `TEAM` and `PROJECT` scopes sum net allocated spend from `cost_allocations`.
  - Compares net monthly spend against budget limits in the organization's default currency.
- **FR-3.3 (Deduplicated In-App Alert Generation):** Generate `WARNING` alerts when spend reaches the alert threshold, and `CRITICAL` alerts when spend reaches or exceeds 100%. Prevent duplicate alerts using deterministic idempotency keys (`BUDGET:<budget_id>:<period_start>:REV<revision>:<tier>`).
- **FR-3.4 (Alert Acknowledgement Workflow):** Allow authorized users (`SYSTEM_ADMIN`, `FINOPS_MANAGER`) to acknowledge active alerts. Trigger validation ensures the acknowledger holds an active membership, preserving attribution permanently.

### 5.4 Module 4: Cost Intelligence (Deterministic & Explainable)
- **FR-4.1 (Statistical Spend Spike Detection — `INTEL-01`):** Evaluate daily service-level spending over a rolling 14-day trailing window. Trigger an `ANOMALY_SPIKE` alert when current-day spend exceeds `rolling_mean + (2.5 * stddev)` or increases by more than 50% over the 7-day rolling average, persisting exact mathematical metrics in `rationale_json`.
- **FR-4.2 (Non-Production Off-Hours Cost-Pattern Analysis — `INTEL-02`):** Analyze billing lines over a 30-day window to identify non-production tagged resources (`Env=dev`, `Env=test`) incurring continuous 24/7 charges over weekend days (Saturday/Sunday UTC), or resources billed with low usage quantities (`usage_quantity <= 0.01` over >= 7 days). Computes estimated off-hours shutdown savings potentials based on observed billing hours. **Strict Boundary:** The system reports these as *estimated potential savings*, not guaranteed savings, and explicitly states that identical weekend billing does not prove a resource is idle (workload batch jobs or automated tasks may run), requiring application-owner operational review.
- **FR-4.3 (Tag Hygiene & Unallocated Reduction — `INTEL-03`):** Scan billing records to identify top untagged cost drivers and unallocated spend pools exceeding 5% of monthly expenditure, providing specific rule configuration suggestions.
- **FR-4.4 (Workload Commitment & Rightsizing Heuristic Candidates — `INTEL-04`):** Detect compute and database SKUs running with low spending variance (coefficient of variation `stddev / mean < 0.10` over >= 25 active days in a month). Presents these resources as *candidates for financial evaluation* regarding cloud provider commitment discounts (Reserved Instances / Savings Plans). **Strict Boundary:** The system explicitly clarifies that stable billing costs do not prove a workload is oversized, and actual workload hardware utilization telemetry (CPU load, memory pressure, disk IOPS) is required before recommending physical SKU downscaling.
- **FR-4.5 (Strict Advisory-Only Guardrail):** Enforce database-level constraint `is_advisory_only = TRUE` on all recommendations in `cost_recommendations`. The system possesses zero write access or credentials to terminate or resize cloud infrastructure.
- **FR-4.6 (No Hardware Metric Conflation):** Explicitly label all heuristics as *cost-based and billing-tier patterns*. The documentation, API responses, and UI cards must never claim that billing meters represent physical hardware CPU, RAM, or disk utilization.

---

## 6. Non-Functional Requirements (NFR)

- **NFR-01 (Single-Student Maintainability):** The codebase must be structured as a Modular Monolith with zero distributed message brokers, external cache layers, or complex multi-container orchestration required for basic local execution.
- **NFR-02 (API Performance Target):** Summary analytics and dashboard endpoints must achieve p95 response times under 1.0 second for datasets up to 100,000 billing records using composite PostgreSQL indexes.
- **NFR-03 (Batch Ingestion Scalability):** The ingestion pipeline must reliably parse, validate, deduplicate, and allocate billing files up to 50,000 rows in bounded transactional chunks (<= 1,000 rows per transaction) within standard HTTP timeout limits (<= 60 seconds).
- **NFR-04 (Cryptographic Security):** User passwords must be hashed using `Argon2id` via `argon2-cffi`. Session tokens must use signed HMAC-SHA256 JWTs with short lifetimes (15–30 minutes), and refresh tokens must be hashed (SHA-256) with automatic family reuse revocation.
- **NFR-05 (Export & Input Safety):** All CSV exports must neutralize spreadsheet formula injection vulnerabilities (`=`, `+`, `-`, `@`, `\t`, `\r`) without corrupting legitimate signed negative financial values. All SQL queries must use parameterized SQLAlchemy prepared statements.
- **NFR-06 (Database Reproducibility & Portability):** The complete database schema, constraints, views, stored procedures, triggers, seed data, and verification tests must execute cleanly from reproducible, standalone SQL scripts against standard PostgreSQL 16 (on Docker Compose or native OS installations).

---

## 7. Verified Technology Stack & Local Setup Options

### 7.1 Approved Technology Stack

| Architecture Layer | Technology Selected | Justification & Student Feasibility |
|---|---|---|
| **Web Frontend** | **React 18 + TypeScript + Vite + Recharts** | Industry-standard SPA stack; strong typing; rapid development with Vite; Recharts provides native responsive financial visualization components without heavy dependencies. |
| **Backend API** | **Python 3.11+ + FastAPI** | High-performance asynchronous framework; native OpenAPI/Swagger documentation generation; Pydantic v2 strict input validation; rich ecosystem for financial arithmetic (`decimal`). |
| **Database ORM & Driver** | **SQLAlchemy 2.0 (asyncio) + asyncpg** | Robust async I/O; explicit transaction management; binary prepared statements preventing SQL injection; strict typed schema definitions. |
| **Relational Database** | **PostgreSQL 16 (Local) -> Azure Database for PostgreSQL Flexible Server** | Enterprise-grade ACID compliance; advanced window functions; JSONB support; robust trigger execution; identical feature parity between local development and Azure production. |
| **Object Storage** | **Local Disk Storage Adapter (Dev) -> Azure Blob Storage (Prod)** | Clean storage abstraction interface (`StorageService`); raw uploaded CSVs and exported PDF/CSV reports are kept outside PostgreSQL. |
| **Secrets Management** | **`.env` files (Local Dev) -> Azure Key Vault (Production)** | Pydantic `BaseSettings` validated on startup; `.env.example` committed with dummy keys; zero credentials in source control; production resolves secrets via Managed Identity. |
| **BI & Analytics** | **Power BI Desktop (Import Mode)** | Industry-standard analytics tool; runs locally on Windows; connects over TLS via read-only `pbi_reader` role to sanitized views; zero ongoing cloud capacity costs. |
| **Ingestion Modes** | **`CSV_ONLY` & `SYNTHETIC` Exclusively** | Initial release strictly supports CSV uploads and 90-day synthetic demo datasets. `LIVE_API` connection mode (direct AWS/Azure API polling) is explicitly deferred to v2 to avoid external cloud API credentials and costs. |
| **Security Libraries** | **`argon2-cffi`, `PyJWT`, `passlib`** | State-of-the-art password hashing (Argon2id); secure cryptographic token creation and validation. |

### 7.2 Database Roles & Local Development Setup

#### 7.2.1 Multi-Tier Database Roles & Separation of Responsibilities
To adhere strictly to least-privilege security principles, the system separates database administration from application runtime and analytical reporting across four distinct roles:
1. **`finops_admin` (Migration & Administration Login Role):**
   - Possesses `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`.
   - Used for schema migrations, seed scripts, and DDL within the application schema. It is not a bootstrap administrator and cannot create roles or databases.
   - Owns the core tables, procedures, and triggers in schema `public`.
2. **`app_user` (FastAPI Application Runtime Login Role):**
   - Possesses `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS`.
   - **This is the actual connection role used by the FastAPI backend connection pool** (`DATABASE_URL=postgresql+asyncpg://app_user:...@localhost:5432/finops_db`).
   - Granted strictly the minimal operational DML privileges required for system operation: `SELECT, INSERT, UPDATE, DELETE` on operational entities, `SELECT, INSERT` on `audit_logs` (`UPDATE/DELETE/TRUNCATE` strictly revoked), sequence `USAGE`, and `SELECT` on application view `view_monthly_cost_summary` (which uses `security_invoker = true`).
   - Cannot create objects (`REVOKE CREATE ON SCHEMA public`), drop tables, or alter database definitions.
3. **`pbi_view_owner` (Power BI Reporting View Owner Role — Non-Login):**
   - Defined as `NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`.
   - Created specifically to own the four sanitized Power BI reporting views (`view_pbi_*`). Under PostgreSQL definer semantics (standard owner-rights execution), queries against these views run under `pbi_view_owner` permissions.
   - Granted narrowly scoped `SELECT` access strictly on the 7 underlying tables needed by the reporting views (`organizations`, `teams`, `projects`, `cloud_accounts`, `cost_records`, `cost_allocations`, `budgets`).
   - Possesses zero access to sensitive tables (`users`, `password_reset_tokens`, `refresh_tokens`, `audit_logs`).
   - Being `NOLOGIN`, no external client or attacker can authenticate directly as this role.
4. **`pbi_reader` (Power BI Reporting Login Role):**
   - Possesses `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS`.
   - Used exclusively by Power BI Desktop to import data models over TLS.
   - Granted `SELECT` access strictly and exclusively on the four sanitized reporting views.
   - Has NO membership in `pbi_view_owner`, `app_user`, or `finops_admin`.
   - Possesses zero access to any base tables or application views.

#### 7.2.2 Local Development Setup Options

To ensure that university examiners and developers can evaluate the project regardless of workstation configuration (especially if Docker Desktop or WSL2 is unavailable or restricted):

1. **Option A — Docker Compose (Recommended):**
   - PostgreSQL 16 is initialized by a dedicated bootstrap superuser (`POSTGRES_USER=postgres` or a separately named `bootstrap_admin`), never by `finops_admin`. The bootstrap credential is local-only, stored in `.env`, excluded from Git, and used only for first-time database/role provisioning.
   - An idempotent bootstrap SQL script, executed by the bootstrap superuser, creates `finops_db` and the four least-privilege roles (`finops_admin`, `app_user`, `pbi_view_owner`, `pbi_reader`) with the attributes defined in §14.2. `finops_admin` is `LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`; it is not a bootstrap or superuser account.
   - Run `docker compose up -d postgres`, then execute `database/bootstrap/001_roles_and_database.sql` as the bootstrap administrator.
   - Run schema migrations and seeds using `finops_admin`: `psql -U finops_admin -d finops_db -f database/migrations/001_initial_schema.sql`, then `psql -U finops_admin -d finops_db -f database/seeds/001_demo_data.sql`. The migration file creates application objects only; it does not create privileged roles.
   - FastAPI connects via `.env`: `DATABASE_URL=postgresql+asyncpg://app_user:local_app_password@localhost:5432/finops_db`.
2. **Option B — Native OS PostgreSQL 16 Installer (Supported Fallback):**
   - Standard installer for Windows, macOS (Homebrew), or Ubuntu/Debian (`apt-get install postgresql-16`).
   - Use the local PostgreSQL administrator only to run the same bootstrap script; then run migrations and seeds as `finops_admin`. The application still connects only as `app_user`.
     ```powershell
     # Windows PowerShell Native Setup
     # Run the same bootstrap SQL used by Docker as the local PostgreSQL administrator:
     psql -U postgres -d postgres -f database/bootstrap/001_roles_and_database.sql
     # Then run application DDL and seed data with the restricted migration role:
     psql -U finops_admin -d finops_db -f database/migrations/001_initial_schema.sql
     psql -U finops_admin -d finops_db -f database/seeds/001_demo_data.sql
     ```
   - Set `DATABASE_URL=postgresql+asyncpg://app_user:local_app_password@localhost:5432/finops_db` in `.env`.

---

## 8. High-Level Architecture & Modular Monolith Design

The application is structured as a cohesive **Modular Monolith**. Rather than introducing distributed microservices with network hops, eventual consistency challenges, and message broker maintenance, the system isolates functional concerns into clean internal modules residing within a single Python codebase.

### 8.1 Architectural Block Diagram

```text
+-------------------------------------------------------------------------------+
|                             CLIENT TIER                                       |
|                                                                               |
|  +-------------------------------------------------------------------------+  |
|  |           React + TypeScript Single-Page Application (Vite)             |  |
|  |   - Recharts Visualizations (Spend Trends, Allocations, Budgets)        |  |
|  |   - Role-Gated Navigation & UI Views (Admin, FinOps, Viewer)            |  |
|  |   - CSV File Upload with Immediate Header & MIME Validation             |  |
|  |   - In-App Alert Center & Recommendation Review Cards                   |  |
|  +-------------------------------------------------------------------------+  |
+--------------------------------------|----------------------------------------+
                                       | HTTPS (TLS 1.2 / TLS 1.3)
                                       | Authorization: Bearer <JWT>
                                       v
+-------------------------------------------------------------------------------+
|                       FASTAPI BACKEND (MODULAR MONOLITH)                      |
|                                                                               |
|  +-------------------+  +-------------------+  +---------------------------+  |
|  |    auth / rbac    |  |  teams_projects   |  |   imports / tracking      |  |
|  |  - Argon2id       |  |  - Org hierarchy  |  |  - CSV streaming parser   |  |
|  |  - JWT & Refresh  |  |  - Team structure |  |  - Synthetic generator    |  |
|  |  - 3-Role Guard   |  |  - Project catalog|  |  - Dedup & validation     |  |
|  +-------------------+  +-------------------+  +---------------------------+  |
|  +-------------------+  +-------------------+  +---------------------------+  |
|  |    allocations    |  |  budgets / alerts |  |    cost_intelligence      |  |
|  |  - Rule engine    |  |  - proc_evaluate  |  |  - INTEL-01 Spike detect  |  |
|  |  - Shared splits  |  |  - Monthly bounds |  |  - INTEL-02 Idle dev/test |  |
|  |  - TRUNC rounding |  |  - Idempotent ack |  |  - INTEL-03 Tag hygiene   |  |
|  +-------------------+  +-------------------+  +---------------------------+  |
|  +-------------------+  +-------------------+  +---------------------------+  |
|  |   reports_export  |  |  audit_service    |  |    health_service         |  |
|  |  - Sanitized CSV  |  |  - Immutable logs |  |  - DB pool ping (SELECT 1)|  |
|  |  - PDF summary    |  |  - Actor check    |  |  - System status envelope |  |
|  +-------------------+  +-------------------+  +---------------------------+  |
+--------------------------|---------------------------------|------------------+
                           |                                 |
         Parameterized SQL | (asyncpg)         File Streams  | (Local / Azure Blob)
                           v                                 v
+---------------------------------------------+   +-----------------------------+
|        DATABASE TIER (POSTGRESQL 16)        |   |     OBJECT STORAGE TIER     |
|                                             |   |                             |
|  - 19 Active Core Tables (3NF Schema)       |   |  - Raw Uploaded CSV Files   |
|  - 4 Future Logical Tables                  |   |  - Synthetic Demo Datasets  |
|  - Composite Tenant Keys (org_id, id)       |   |  - Generated Report Exports |
|  - Triggers & proc_evaluate_budgets         |   +-----------------------------+
|  - 4 Power BI Reporting Views (view_pbi_*)  |
+---------------------------------------------+
                           ^
                           | TLS (sslmode=require) + Narrow /32 Firewall Rule
                           | Read-only SELECT on view_pbi_* views
+--------------------------|------------------+
|              ANALYTICS DELIVERABLE          |
|                                             |
|        Power BI Desktop (Import Mode)       |
|        - Standalone local .pbix workbook    |
|        - Dedicated pbi_reader role          |
+---------------------------------------------+
```

---

## 9. Component Architecture & Responsibilities

1. **Frontend Presentation Layer (`frontend/`):**
   - Responsive web dashboard built with React 18, TypeScript, Tailwind CSS, and Recharts.
   - Manages user sessions via short-lived JWT access tokens stored in memory and HTTP-only refresh cookies.
   - Dynamic role-gated UI rendering: hides administrative actions (user management, cloud accounts, rule editing) from `VIEWER` users while displaying financial summaries.
   - Client-side pre-validation: inspects CSV file headers, size limits, and date ranges prior to submission.
2. **Backend API Core (`backend/app/`):**
   - Implements FastAPI REST endpoints organized into discrete routers under `/api/v1`.
   - Injects database sessions via SQLAlchemy 2.0 `async_sessionmaker` with strict transaction lifecycle management (`commit` on success, `rollback` on exception).
   - Global exception middleware transforms all unhandled database exceptions into standardized, sanitized JSON error responses, preventing SQL leakages.
3. **Internal Domain Service Modules (`backend/app/modules/`):**
   - `auth`: Manages user credentials, Argon2id verification, JWT creation, refresh token rotation, and password reset workflows.
   - `costs`: Ingests and normalizes multi-cloud billing CSVs, executes synthetic data generation, applies Tier 1 / Tier 2 deduplication, and calculates FX snapshots.
   - `allocations`: Evaluates priority allocation rules, executes transactional manual and shared splits under `SELECT ... FOR UPDATE` locking, and applies largest-remainder rounding.
   - `budgets`: Manages budget CRUD, triggers stored procedure `proc_evaluate_budgets`, and handles alert lifecycle and acknowledgements.
   - `intelligence`: Executes deterministic Python/SQL heuristic analyzers (`INTEL-01` to `INTEL-04`), generating transparent numerical findings and savings estimates.
   - `reports`: Produces formula-sanitized CSV exports and PDF summary documents.
   - `audit`: Provides a centralized append-only interface for governance logging to `audit_logs`.
4. **Relational Database (`PostgreSQL 16`):**
   - The authoritative system of record. Enforces data integrity, 3NF normalization, foreign key cascading or restriction rules, check constraints, composite tenant indexes, and audit immutability.
   - Contains business logic that must execute atomically at the database layer (stored procedure budget evaluation, allocation sum triggers, FX snapshot validation).
5. **Object Storage Service:**
   - Abstracted storage interface (`StorageService`) with two interchangeable drivers:
     - `LocalStorageService`: Stores files in a local directory (`data/uploads/`) for zero-cost offline development.
     - `AzureBlobStorageService`: Streams raw files to private Azure Blob Storage containers in production.
6. **Power BI Reporting Engine:**
   - Offline-capable analytical workbook (`.pbix`) utilizing VertiPaq in-memory compression.
   - Connects exclusively over TLS to PostgreSQL reporting views via least-privilege database role `pbi_reader`.

---

## 10. Data Flow & Core Workflows

### 10.1 Cloud Cost Tracking Workflow
The ingestion pipeline processes billing records from uploaded CSV files or the synthetic data generator:

```mermaid
sequenceDiagram
    autonumber
    actor User as FinOps Manager / Admin
    participant UI as React Web App
    participant API as FastAPI Ingestion Router
    participant Store as Object Store (Blob / Disk)
    participant Engine as Cost Tracking Engine
    participant DB as PostgreSQL 16 DB

    User->>UI: Selects & uploads billing CSV (AWS/Azure format)
    UI->>UI: Client pre-checks: MIME type, file size (<=50MB), required headers
    UI->>API: POST /api/v1/imports/csv (Multipart form)
    API->>API: Server-side validation (MIME, UTF-8 decoding, schema headers)
    API->>Store: Stream raw file to storage (generates blob_uri)
    API->>DB: INSERT INTO ingestion_batches (status='PROCESSING', blob_uri)
    API->>Engine: Stream CSV rows in chunks (<= 1,000 rows/chunk)
    loop For each chunk
        Engine->>Engine: Normalize: missing resource_id -> '__UNSPECIFIED_RESOURCE__', region -> 'GLOBAL'
        Engine->>DB: Query active FX rate with deterministic priority:<br/>1. Org-specific override: organization_id = :org_id<br/>2. Global rate: organization_id IS NULL<br/>ORDER BY (org_id IS NOT NULL) DESC, effective_date DESC, source_priority ASC, id DESC LIMIT 1
        alt FX Rate Found
            Engine->>Engine: Compute converted_cost_amount = ROUND(original * rate, 4)
        else Missing FX Rate (No active rate on billing_date)
            Engine->>DB: Fail row with MISSING_EXCHANGE_RATE error, log to ingestion_row_errors (never default to 1.0)
        end
        Engine->>Engine: Calculate line_identity_hash & content_hash
        alt Tier 1: Provider-Supplied Line ID (PROVIDER_ID_EXACT)
            Engine->>DB: Upsert cost_records ON CONFLICT (org_id, cloud_account_id, billing_date, line_identity_hash)
        else Tier 2: Dimension Aggregated (DIMENSION_AGGREGATED)
            alt restatement_mode = 'PRESERVE_EXISTING' (Default)
                Engine->>DB: Check existing dimension tuple from different batch
                opt Conflicting record found
                    Engine->>DB: Increment conflict_skipped_rows, log to ingestion_row_errors
                end
                Engine->>DB: Insert non-conflicting records
            else restatement_mode = 'REPLACE_EXISTING_DIMENSIONS'
                Engine->>DB: Overwrite existing dimension records with audit log entry
            end
        end
    end
    API->>DB: UPDATE ingestion_batches (status='COMPLETED', row counters)
    API-->>UI: HTTP 201 Created { batch_id, total_rows, ingested_rows, conflict_skipped_rows }
    UI->>User: Displays import summary & immediate dashboard trend updates
```

### 10.2 Cost Allocation Workflow
Costs are attributed to projects using direct tag matching, automated priority rules, or manual splits:

```mermaid
sequenceDiagram
    autonumber
    actor User as FinOps Manager
    participant UI as React Web App
    participant API as FastAPI Allocation Router
    participant Engine as Allocation Engine
    participant DB as PostgreSQL 16 DB

    User->>UI: Navigates to Allocations & triggers rule run (or manual split)
    UI->>API: POST /api/v1/allocations/apply (or PUT /costs/{id}/allocations)
    API->>DB: BEGIN TRANSACTION
    API->>DB: SELECT id, converted_cost_amount FROM cost_records WHERE ... ORDER BY id ASC FOR UPDATE
    Note over API,DB: Locks parent records to serialize concurrent allocation mutations

    alt Automated Rule Execution
        Engine->>DB: Query active allocation_rules ORDER BY priority ASC
        loop For each unallocated cost_record
            Engine->>Engine: Evaluate rules: match provider, account, service, resource, or tag
            opt Rule Match Found
                Engine->>DB: Query allocation_rule_targets for matched rule
                Engine->>Engine: Compute signed TRUNC((converted_amount * pct) / 100.0, 4)
                Engine->>Engine: Distribute residual remainder (+/- 0.0001) by largest fractional remainder
                Engine->>DB: INSERT INTO cost_allocations (...)
            end
        end
    else Manual Split Execution
        User->>UI: Submits manual project percentage split (e.g., 60% Proj A, 40% Proj B)
        API->>DB: DELETE FROM cost_allocations WHERE cost_record_id = :id
        Engine->>Engine: Compute signed TRUNC amounts & allocate residual steps
        Engine->>DB: INSERT INTO cost_allocations (allocation_method='MANUAL', ...)
    end

    Note over DB: Trigger trg_validate_cost_allocations_sum validates:<br/>1. SUM(pct) <= 100.00%<br/>2. Sign matches parent record<br/>3. |SUM(allocated)| <= |converted_cost_amount|
    API->>DB: COMMIT TRANSACTION
    API-->>UI: HTTP 200 OK { allocated_count, remaining_unallocated_count }
    UI->>User: Renders updated project allocation breakdown & residual unallocated balance
```

### 10.3 Budget Management Workflow
Monthly budgets monitor spending and trigger alerts atomically in UTC:

```mermaid
sequenceDiagram
    autonumber
    actor System as Scheduled Job / FinOps Manager
    participant API as FastAPI Budget Router
    participant DB as PostgreSQL 16 DB (proc_evaluate_budgets)
    participant UI as React Web App

    System->>API: Post-import trigger or POST /api/v1/budgets/evaluate
    API->>DB: CALL proc_evaluate_budgets(:organization_id)
    Note over DB: Standardizes evaluation to UTC month bounds [month_start, next_month_start)
    loop For each active budget in organization
        alt Scope = 'ORGANIZATION'
            DB->>DB: SUM(cr.converted_cost_amount) across all allocated + unallocated records
        else Scope = 'TEAM'
            DB->>DB: SUM(ca.allocated_converted_amount) for projects belonging to target team
        else Scope = 'PROJECT'
            DB->>DB: SUM(ca.allocated_converted_amount) for target project
        end
        DB->>DB: Compute utilization_percent = (current_spend / budget.amount) * 100.0
        opt utilization_percent >= alert_threshold_percent
            DB->>DB: Determine tier: 'WARNING' (>= threshold) or 'CRITICAL' (>= 100%)
            DB->>DB: Generate idempotency_key = 'BUDGET:' || id || ':' || month_start || ':REV' || rev || ':' || tier
            DB->>DB: INSERT INTO alerts (...) ON CONFLICT (org_id, idempotency_key) DO NOTHING
        end
    end
    API-->>System: HTTP 200 OK { budgets_evaluated, alerts_generated }
    UI->>API: GET /api/v1/alerts/unread-count
    API-->>UI: { unread_count: N }
    UI->>System: Displays visual alert badge in dashboard navigation
```

### 10.4 Cost Intelligence Workflow (Deterministic & Explainable)
Rather than introducing non-deterministic LLM queries, Cost Intelligence runs purely deterministic Python/SQL heuristic analyzers:

1. **`INTEL-01` (Spend Spike Analyzer):**
   - Evaluates trailing 14-day daily spend per service.
   - Calculates baseline mean $\mu$ and sample standard deviation $\sigma$.
   - Triggers `ANOMALY_SPIKE` if current day spend $S_{today} > \mu + 2.5\sigma$ **OR** $S_{today} > 1.50 \times \bar{S}_{7d}$.
   - Stores exact values in `rationale_json`: `{"baseline_mean": 120.50, "stddev": 14.20, "today_spend": 210.00, "z_score": 6.30, "percentage_increase": 74.2}`.
2. **`INTEL-02` (Non-Production Off-Hours Cost-Pattern Analysis):**
   - Scans 30 days of billing records for non-production resources (`Env=dev`, `Env=test`, `Env=staging`).
   - Compares Saturday/Sunday UTC spend to Monday–Friday average spend to detect 24/7 continuous billing patterns.
   - If non-production resources incur constant charges over weekends, computes estimated potential savings: `estimated_monthly_savings = daily_spend * 8` (modeling potential reduction across 8 weekend days per month).
   - Also flags resources billed with low usage quantities (`usage_quantity <= 0.01` over >= 7 days).
   - **Crucial Boundaries, Evidence & Limitations:**
     - *Estimates, Not Guaranteed:* Potential savings are advisory estimates based solely on invoiced billing meters; actual realization depends on cloud minimum commit hours and licensing terms.
     - *No Idle Conflation:* The system reports *"Identical weekend billing pattern observed on non-production tagged resource"*, **never claiming this proves the underlying hardware is idle** (as off-hours automated integration pipelines, staging batches, or scheduled backups may legitimately run).
     - *Operational Requirement:* Infrastructure shutdown or scheduling requires explicit review by application owners to verify dependencies before modification.
3. **`INTEL-03` (Tag Hygiene & Attribution Gap Analyzer):**
   - Aggregates unallocated and untagged billing records (`tags_json IS NULL OR '{}'`).
   - If untagged spend exceeds 5% of total organization spend, generates a recommendation ranking the top 3 untagged services and proposing specific tag-matching rules.
4. **`INTEL-04` (Steady-State Workload Commitment & Rightsizing Heuristic Candidates):**
   - Identifies compute or database SKUs with >= 25 active billing days in a month and low spending variance (coefficient of variation $CV = \frac{\sigma}{\mu} < 0.10$).
   - Presents these resources as *candidates for financial evaluation* regarding cloud provider commitment plans (1-year or 3-year Reserved Instances or Savings Plans).
   - **Crucial Boundaries, Evidence & Limitations:**
     - *Financial Evaluation Only:* Stable billing expenditure indicates consistent financial baseline spend, **not proof that a workload is oversized or underutilized**.
     - *Utilization Data Prerequisite:* Recommending physical machine rightsizing (e.g., downscaling from `Standard_D4s_v5` to `Standard_D2s_v5`) **strictly requires physical runtime utilization telemetry** (in-guest CPU percentiles, memory working set, and disk IOPS). Because billing lines report only provisioned meter units, the system restricts its recommendation to commitment discount evaluation, advising engineers to review physical utilization metrics in the native cloud monitoring portal prior to modifying instance sizes.

---

## 11. Database Design & Entity-Relationship (ER) Model

### 11.1 High-Level ER Diagram

```text
+-----------------------+         1:N         +-----------------------+         1:N         +-----------------------+
|     organizations     |--------------------<|         teams         |--------------------<|        projects       |
+-----------------------+                     +-----------------------+                     +-----------------------+
  |  |  |  |  |   |                             |                                             |         |
  |  |  |  |  |   +-> pbi_tenant_principals*    |                                             |         |
  |  |  |  |  +-----> organization_invitations* |                                             |         v
  |  |  |  |                                    |                                             | +---------------------+
  |  |  |  +--------> allocation_rules ---------+---> allocation_rule_targets --------------->+ | project_assignments*|
  |  |  |                                                                                     | +---------------------+
  |  |  +-----------> exchange_rates                                                          |
  |  |                                                                                        |
  |  +-> users <----> organization_memberships                                                |
  |       |           (refresh_tokens,                                                        |
  |       |            password_reset_tokens)                                                 |
  |       |                                                                                   |
  | 1:N   v 1:N                                                                               |
  |  +------------------+                     +-----------------------+                       |
  +->|    audit_logs    |                     |        budgets        |                       |
     +------------------+                     +-----------------------+                       |
                                                |                                             v
+-----------------------+         1:N           |         1:N         +-----------------------+
|     cloud_accounts    |-----------------------+--------------------<|    cost_allocations   |
+-----------------------+                       |                     +-----------------------+
  |                                             v                                             ^
  | 1:N                               +-----------------------+                               |
  +--> ingestion_batches ------------<|      cost_records     |-------------------------------+
         |            |               +-----------------------+
         | 1:N        +-> job_execution_logs*   |
         v                                      v
       ingestion_row_errors             alerts / cost_recommendations

* Asterisk (*) indicates Deferred Future Logical Entity (4 deferred: pbi_tenant_principals, 
  organization_invitations, project_assignments, job_execution_logs). 19 tables are Active Core.
```

---

## 12. Detailed Database Table Specifications

The database schema accounts for **all 23 tables** from the project design. **19 tables are Active Core Tables** implemented for the Initial Release, and **4 tables are Deferred Future Tables** preserved in the logical schema design.

### 12.0 Multi-Tenancy Schema Model & Constraint Classification

Multi-tenant data isolation is structured across distinct architectural table categories rather than an oversimplified blanket rule:

1. **Strict Tenant-Owned Relational Tables (12 Core Tables):**
   - Tables: `teams`, `projects`, `cloud_accounts`, `allocation_rules`, `allocation_rule_targets`, `ingestion_batches`, `ingestion_row_errors`, `cost_records`, `cost_allocations`, `budgets`, `alerts`, `cost_recommendations`.
   - *Key Model:* Mandatory, non-null `organization_id` foreign key referencing `organizations(id) ON DELETE ...`.
   - *Composite Constraint:* Enforce `UNIQUE(id, organization_id)` on parent entities.
   - *Composite Foreign Keys:* Inter-table relationships strictly reference `(parent_id, organization_id)` (e.g. `cost_allocations` referencing `cost_records(id, organization_id)` and `projects(id, organization_id)`), guaranteeing at the database engine level that child records cannot reference parent records belonging to a different tenant.
2. **Tenant Membership & Access Join Tables (1 Core Table):**
   - `organization_memberships`: Maps `users` (global) to `organizations` (tenant). Enforces composite unique key `UNIQUE(organization_id, user_id)` and `UNIQUE(id, organization_id)`.
3. **Hybrid Tenant/Global Tables (Documented Exceptions — 2 Core Tables):**
   - `exchange_rates`: `organization_id` is nullable. `NULL` represents global platform benchmark rates; non-null represents tenant-specific overrides. Enforces composite key `UNIQUE(id, base_currency, target_currency)` referenced by `cost_records`, alongside partial unique indexes `uq_fx_global_prio` and `uq_fx_org_prio`.
   - `audit_logs`: `organization_id` is nullable. `NULL` represents global or unauthenticated platform events (e.g. system startup, unauthenticated password recovery attempts); non-null represents tenant-scoped user actions. References `organizations(id)` via single-column foreign key.
4. **Global Identity & Session Tables (Documented Exceptions — 4 Core Tables):**
   - `organizations`: Root tenant anchor (PK `id`).
   - `users`: Global authentication credentials and identity profiles (PK `id`, `UNIQUE(email)`).
   - `refresh_tokens` & `password_reset_tokens`: User credential tokens, referencing `users(id) ON DELETE CASCADE`.

---

### 12.1 Identity, Organizations & Authentication Tables (Tables 1–5 Core; Table 6 Deferred)

#### 1. `organizations` (Active Core)
Primary multi-tenant anchor. An organization represents an enterprise, university department, or business unit.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `name`: VARCHAR(100), NOT NULL.
- `slug`: VARCHAR(100), UNIQUE, NOT NULL (Alphanumeric and hyphens only).
- `default_currency`: VARCHAR(3), NOT NULL DEFAULT 'INR' (Check: `LENGTH(default_currency) = 3`). *(Locked once budgets or cost records exist to preserve financial integrity).*
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE (Enables soft-deactivation preserving historical billing and audit records).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- `updated_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 2. `users` (Active Core)
Global user credentials and authentication profiles.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `email`: VARCHAR(255), UNIQUE, NOT NULL (Lowercased and validated).
- `hashed_password`: VARCHAR(255), NOT NULL (Argon2id PHC cryptographic hash string).
- `full_name`: VARCHAR(150), NOT NULL.
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE (Soft deactivation blocks login and revokes active sessions).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 3. `refresh_tokens` (Active Core)
Manages long-lived session tokens with cryptographic hashing and automatic reuse detection.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `user_id`: UUID, NOT NULL, FK -> `users(id)` ON DELETE CASCADE.
- `token_hash`: VARCHAR(64), UNIQUE, NOT NULL (SHA-256 hash of plaintext refresh token).
- `token_family`: UUID, NOT NULL (Tracks refresh token lineage for automatic family revocation on reuse).
- `is_revoked`: BOOLEAN, NOT NULL DEFAULT FALSE.
- `expires_at`: TIMESTAMPTZ, NOT NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 4. `password_reset_tokens` (Active Core)
Manages single-use account recovery tokens.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `user_id`: UUID, NOT NULL, FK -> `users(id)` ON DELETE CASCADE.
- `token_hash`: VARCHAR(64), UNIQUE, NOT NULL (SHA-256 hash of single-use token).
- `expires_at`: TIMESTAMPTZ, NOT NULL (15-minute expiration).
- `used_at`: TIMESTAMPTZ, NULL (Timestamp when consumed; prevents replay).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.

#### 5. `organization_memberships` (Active Core)
Associates users with organizations and assigns one of the 3 backend-enforced RBAC roles.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `user_id`: UUID, NOT NULL, FK -> `users(id)` ON DELETE CASCADE.
- `role`: VARCHAR(30), NOT NULL (Check: `role IN ('SYSTEM_ADMIN', 'FINOPS_MANAGER', 'VIEWER')`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:* `UNIQUE(organization_id, user_id)`, `UNIQUE(id, organization_id)`.

#### 6. `organization_invitations` (Future Logical Design — Deferred)
Tracks pending member invitations via email tokens.
- *Status:* Deferred in Initial Release (users provisioned directly by `SYSTEM_ADMIN` via `/api/v1/users`).
- *Schema:* `id` (UUID PK), `organization_id` (UUID FK), `invited_by_user_id` (UUID FK), `email` (VARCHAR 255), `role` (VARCHAR 30), `token_hash` (VARCHAR 64 UNIQUE), `status` (VARCHAR 20 DEFAULT 'PENDING'), `expires_at` (TIMESTAMPTZ), `accepted_at` (TIMESTAMPTZ), `created_at` (TIMESTAMPTZ).
- *Constraints:* `UNIQUE(id, organization_id)`.

---

### 12.2 Structure & Allocation Configuration Tables (Tables 7–8, 10–12 Core; Table 9 Deferred)

#### 7. `teams` (Active Core)
Organizational cost centers and departmental divisions.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `name`: VARCHAR(100), NOT NULL.
- `cost_center_code`: VARCHAR(50), NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:* `UNIQUE(organization_id, name)`, `UNIQUE(id, organization_id)`.

#### 8. `projects` (Active Core)
Target initiatives, products, or workloads to which cloud costs are attributed.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL.
- `team_id`: UUID, NOT NULL.
- `name`: VARCHAR(100), NOT NULL.
- `description`: TEXT, NULL.
- `is_archived`: BOOLEAN, NOT NULL DEFAULT FALSE (Archiving hides project from new rules without breaking historical allocations).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, name)`
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE RESTRICT`.

#### 9. `project_assignments` (Future Logical Design — Deferred)
Assigns project managers to specific projects for scoped visibility.
- *Status:* Deferred with the optional `Project Manager` role; Initial Release uses 3 clean roles (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`).
- *Schema:* `id` (UUID PK), `organization_id` (UUID), `project_id` (UUID), `user_id` (UUID), `created_at` (TIMESTAMPTZ). Composite FKs to `projects` and `organization_memberships`.
- *Constraints:* `UNIQUE(id, organization_id)`.

#### 10. `cloud_accounts` (Active Core)
Billing sources (AWS accounts, Azure subscriptions, CSV sources, and synthetic data containers).
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `provider`: VARCHAR(20), NOT NULL (Check: `provider IN ('AWS', 'AZURE')` — GCP unsupported in v1).
- `connection_mode`: VARCHAR(20), NOT NULL (Check: `connection_mode IN ('CSV_ONLY', 'SYNTHETIC')`). *(Initial Release strictly supports `CSV_ONLY` and `SYNTHETIC`; live cloud API billing sync `LIVE_API` is explicitly deferred to v2).*
- `account_name`: VARCHAR(100), NOT NULL.
- `account_identifier`: VARCHAR(100), NOT NULL (e.g., 12-digit AWS Account ID or Azure Subscription UUID).
- `auth_credentials_vault_ref`: VARCHAR(255), NULL (Key Vault reference for production; never stores plaintext credentials).
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE (Deactivation stops new imports; historical records preserved via `ON DELETE RESTRICT`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, provider, account_identifier)`
  - `UNIQUE(id, organization_id)`.

#### 11. `allocation_rules` (Active Core)
Priority-ordered rules that match billing records and assign costs to projects.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `priority`: INTEGER, NOT NULL DEFAULT 100 (Check: `priority > 0`; evaluated in ascending order).
- `rule_name`: VARCHAR(100), NOT NULL.
- `rule_type`: VARCHAR(20), NOT NULL DEFAULT 'DIRECT' (Check: `rule_type IN ('DIRECT', 'SHARED_SPLIT')`).
- `match_provider`: VARCHAR(20), NULL (Check: `match_provider IN ('AWS', 'AZURE', 'ALL')`).
- `match_cloud_account_id`: UUID, NULL.
- `match_tag_key`: VARCHAR(50), NULL.
- `match_tag_value`: VARCHAR(100), NULL.
- `match_service_pattern`: VARCHAR(100), NULL (SQL LIKE/regex pattern, e.g., `%Kubernetes%`, `%AmazonEC2%`).
- `match_resource_pattern`: VARCHAR(150), NULL.
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, rule_name)`
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (match_cloud_account_id, organization_id) REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT`.

#### 12. `allocation_rule_targets` (Active Core)
Target project splits for each allocation rule.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL.
- `allocation_rule_id`: UUID, NOT NULL.
- `project_id`: UUID, NOT NULL.
- `allocation_percentage`: NUMERIC(5, 2), NOT NULL (Check: `allocation_percentage > 0.00 AND allocation_percentage <= 100.00`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints & Triggers:*
  - `UNIQUE(allocation_rule_id, project_id)`
  - `UNIQUE(allocation_rule_id, project_id, organization_id)`
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (allocation_rule_id, organization_id) REFERENCES allocation_rules(id, organization_id) ON DELETE CASCADE`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
  - *Trigger `trg_validate_rule_targets_sum`:* Under parent `SELECT ... FOR UPDATE` lock, validates that `SUM(allocation_percentage) <= 100.00%` per rule (`DIRECT` rules require exactly one target of 100.00%; `SHARED_SPLIT` rules allow multiple targets summing up to 100.00%, leaving any remainder unallocated).

---

### 12.3 Currency, Ingestion & Cost Ledger Tables (Tables 13–17 Core)

#### 13. `exchange_rates` (Active Core)
Foreign exchange rate tables containing platform global rates (`organization_id IS NULL`) and organization-specific overrides (`organization_id IS NOT NULL`).
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `base_currency`: VARCHAR(3), NOT NULL (Check: `LENGTH(base_currency) = 3`).
- `target_currency`: VARCHAR(3), NOT NULL (Check: `LENGTH(target_currency) = 3`).
- `rate`: NUMERIC(12, 6), NOT NULL (Check: `rate > 0`).
- `effective_date`: DATE, NOT NULL.
- `expires_at`: DATE, NULL (Check: `expires_at IS NULL OR expires_at >= effective_date`).
- `source`: VARCHAR(50), NOT NULL (e.g., `'MANUAL_ORG_CONFIG'`, `'STATIC_PARITY'`, `'SYNTHETIC_DEMO'`).
- `source_priority`: INTEGER, NOT NULL DEFAULT 100 (Lower number = higher priority, e.g. 10 = manual override, 50 = verified reference, 100 = static parity).
- `is_synthetic`: BOOLEAN, NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints, Indexes & Deterministic Selection Rules:*
  - `UNIQUE(id, base_currency, target_currency)` (Referenced by `cost_records` composite FK)
  - `UNIQUE INDEX uq_fx_global_prio ON exchange_rates (base_currency, target_currency, effective_date, source_priority) WHERE organization_id IS NULL` (Prevents duplicate global effective-date rates)
  - `UNIQUE INDEX uq_fx_org_prio ON exchange_rates (organization_id, base_currency, target_currency, effective_date, source_priority) WHERE organization_id IS NOT NULL` (Prevents duplicate organization effective-date overrides)
  - *Same-Currency Identity Conversion:* When `original_currency = converted_currency` (e.g. `USD -> USD` or `INR -> INR`), the platform does NOT rely on an implicit column default or silent 1.0 fallback. Instead, the database is seeded with deterministic system identity exchange rates (`base_currency = target_currency`, `rate = 1.000000`, `source = 'SYSTEM_IDENTITY'`, `source_priority = 1`, `effective_date = '2000-01-01'`). The ingestion engine explicitly resolves this identity rate, references its `exchange_rate_id`, snapshots `exchange_rate = 1.000000`, and validates the snapshot via `trg_validate_cost_record_fx_snapshot`. If the identity rate is missing from `exchange_rates`, ingestion fails with `MISSING_EXCHANGE_RATE`.
  - *Deterministic Selection Priority:* During billing ingestion or revaluation on `:billing_date`, rates are resolved strictly by:
    1. Active organization override: `organization_id = :active_org_id AND effective_date <= :billing_date AND (expires_at IS NULL OR expires_at >= :billing_date)`.
    2. Active global rate: `organization_id IS NULL AND effective_date <= :billing_date AND (expires_at IS NULL OR expires_at >= :billing_date)`.
    3. Deterministic order: `ORDER BY (organization_id IS NOT NULL) DESC, effective_date DESC, source_priority ASC, id DESC LIMIT 1`.
  - *Missing Rate Protocol:* **The system never defaults silently to 1.000000.** If no active exchange rate is available for a currency pair, the ingestion pipeline aborts the affected record with error `MISSING_EXCHANGE_RATE` and records the diagnostic failure in `ingestion_row_errors`.
  - *Trigger `trg_protect_referenced_fx_rates`:* Blocks modifying `base_currency`, `target_currency`, `rate`, `effective_date`, or setting `expires_at < MAX(billing_date)` for rates actively referenced by historical `cost_records`.

#### 14. `ingestion_batches` (Active Core)
Tracks billing ingestion jobs, execution telemetry, row diagnostics, and storage references.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `cloud_account_id`: UUID, NULL.
- `source_type`: VARCHAR(30), NOT NULL (Check: `source_type IN ('CSV_UPLOAD', 'SYNTHETIC_DATASET')`). *(Initial release strictly supports CSV uploads and synthetic datasets; `LIVE_API` is deferred to v2).*
- `dedup_confidence`: VARCHAR(30), NOT NULL DEFAULT 'PROVIDER_ID_EXACT' (Check: `dedup_confidence IN ('PROVIDER_ID_EXACT', 'DIMENSION_AGGREGATED')`).
- `restatement_mode`: VARCHAR(30), NOT NULL DEFAULT 'PRESERVE_EXISTING' (Check: `restatement_mode IN ('PRESERVE_EXISTING', 'REPLACE_EXISTING_DIMENSIONS')`).
- `file_name`: VARCHAR(255), NULL.
- `blob_uri`: TEXT, NULL (Storage reference to raw CSV in Blob Storage / local disk).
- `status`: VARCHAR(30), NOT NULL DEFAULT 'PENDING' (Check: `status IN ('PENDING', 'PROCESSING', 'COMPLETED', 'FAILED')`).
- `total_rows`: INTEGER, NOT NULL DEFAULT 0.
- `ingested_rows`: INTEGER, NOT NULL DEFAULT 0.
- `revised_rows`: INTEGER, NOT NULL DEFAULT 0.
- `duplicate_rows`: INTEGER, NOT NULL DEFAULT 0.
- `conflict_skipped_rows`: INTEGER, NOT NULL DEFAULT 0 (Counts conflicting cross-batch dimension lines skipped under `PRESERVE_EXISTING`).
- `unallocated_rows`: INTEGER, NOT NULL DEFAULT 0.
- `error_message`: TEXT, NULL.
- `started_at`: TIMESTAMPTZ, NULL.
- `completed_at`: TIMESTAMPTZ, NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (cloud_account_id, organization_id) REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT`.

#### 15. `ingestion_row_errors` (Active Core)
Captures line-level CSV syntax errors, validation failures, and cross-batch dimension conflict diagnostics.
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `ingestion_batch_id`: UUID, NOT NULL.
- `row_number`: INTEGER, NOT NULL.
- `raw_snippet`: TEXT, NULL (Truncated, sanitized snippet of the offending row).
- `error_message`: TEXT, NOT NULL.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (ingestion_batch_id, organization_id) REFERENCES ingestion_batches(id, organization_id) ON DELETE CASCADE`.

#### 16. `cost_records` (Active Core)
Normalized cloud billing ledger lines. Does not store redundant `provider` (derived from `cloud_account_id -> cloud_accounts.provider`).
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE RESTRICT (Preserves financial history).
- `cloud_account_id`: UUID, NOT NULL.
- `ingestion_batch_id`: UUID, NOT NULL.
- `billing_date`: DATE, NOT NULL.
- `provider_line_item_id`: VARCHAR(255), NULL.
- `service_name`: VARCHAR(100), NOT NULL.
- `resource_id`: VARCHAR(255), NOT NULL DEFAULT '__UNSPECIFIED_RESOURCE__' (Normalized sentinel for untagged/account charges).
- `resource_name`: VARCHAR(255), NULL.
- `region`: VARCHAR(50), NOT NULL DEFAULT 'GLOBAL'.
- `sku_id`: VARCHAR(120), NULL.
- `meter_name`: VARCHAR(150), NULL.
- `usage_type`: VARCHAR(150), NULL.
- `charge_type`: VARCHAR(50), NULL.
- `pricing_unit`: VARCHAR(50), NULL.
- `usage_quantity`: NUMERIC(18, 6), NOT NULL DEFAULT 0.000000 (Invoiced billing meter quantity; **not physical hardware utilization**).
- `original_cost_amount`: NUMERIC(18, 4), NOT NULL (Signed: positive for charges; negative for credits, refunds, discounts).
- `original_currency`: VARCHAR(3), NOT NULL.
- `converted_cost_amount`: NUMERIC(18, 4), NOT NULL (Signed controlled ledger snapshot: `ROUND(original * exchange_rate, 4)`).
- `converted_currency`: VARCHAR(3), NOT NULL (Matches `organizations.default_currency`).
- `exchange_rate_id`: UUID, NOT NULL.
- `exchange_rate`: NUMERIC(12, 6), NOT NULL (Check: `exchange_rate > 0`). *(Column default 1.000000 removed; requires explicit FX rate resolution for all records).*
- `exchange_rate_date`: DATE, NOT NULL.
- `exchange_rate_source`: VARCHAR(50), NOT NULL. *(Default 'STATIC_PARITY' removed; must be explicitly populated from the selected exchange_rates.source during ingestion).*
- `tags_json`: JSONB, NULL (Semi-structured resource tag map).
- `line_identity_hash`: VARCHAR(64), NOT NULL (Canonical SHA-256 deduplication hash).
- `content_hash`: VARCHAR(64), NOT NULL (Expanded SHA-256 financial and dimension checksum).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- `updated_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints, Triggers & Indexes:*
  - `UNIQUE(id, organization_id)`
  - `FOREIGN KEY (ingestion_batch_id, organization_id) REFERENCES ingestion_batches(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (cloud_account_id, organization_id) REFERENCES cloud_accounts(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (exchange_rate_id, original_currency, converted_currency) REFERENCES exchange_rates(id, base_currency, target_currency) ON DELETE RESTRICT`
  - `UNIQUE(organization_id, cloud_account_id, billing_date, line_identity_hash)` (Deduplication upsert key)
  - *Trigger `trg_validate_cost_record_fx_snapshot`:* Enforces that `converted_cost_amount = ROUND(original_cost_amount * exchange_rate, 4)`, rate/date/source match referenced `exchange_rates`, `converted_currency` matches `organizations.default_currency`, and `effective_date <= billing_date AND (expires_at IS NULL OR >= billing_date)`.
  - `INDEX idx_cost_org_date ON cost_records (organization_id, billing_date)`
  - `INDEX idx_cost_service ON cost_records (organization_id, service_name)`.

#### 17. `cost_allocations` (Active Core)
Associates cost records with projects (1:N shared-cost splits, rounding reconciliation, and manual assignments). Reporting currency is derived from `cost_records.converted_currency` (3NF compliant).
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE RESTRICT.
- `cost_record_id`: BIGINT, NOT NULL.
- `project_id`: UUID, NOT NULL.
- `allocation_rule_id`: UUID, NULL.
- `allocation_percentage`: NUMERIC(5, 2), NOT NULL (Check: `allocation_percentage > 0.00 AND allocation_percentage <= 100.00`).
- `allocated_converted_amount`: NUMERIC(18, 4), NOT NULL (Signed amount matching parent record sign).
- `allocation_method`: VARCHAR(30), NOT NULL (Check: `allocation_method IN ('TAG_DIRECT', 'RULE_DIRECT', 'RULE_SHARED_SPLIT', 'MANUAL')`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints, Triggers & Indexes:*
  - `UNIQUE(cost_record_id, project_id)`
  - `UNIQUE(id, organization_id)`
  - `CHECK ((allocation_method IN ('RULE_DIRECT', 'RULE_SHARED_SPLIT') AND allocation_rule_id IS NOT NULL) OR (allocation_method IN ('TAG_DIRECT', 'MANUAL') AND allocation_rule_id IS NULL))`
  - `FOREIGN KEY (cost_record_id, organization_id) REFERENCES cost_records(id, organization_id) ON DELETE CASCADE`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (allocation_rule_id, project_id, organization_id) REFERENCES allocation_rule_targets(allocation_rule_id, project_id, organization_id) ON DELETE RESTRICT`
  - *Constraint Trigger `trg_validate_cost_allocations_sum`:* Implemented as a PostgreSQL **`CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED FOR EACH ROW`**. By deferring execution until statement/transaction completion, it reliably validates multi-row batch inserts (e.g. inserting 60% and 40% splits together), multi-row percentage updates (preventing false violation errors during row-by-row execution), and deletes. The trigger acquires a `SELECT ... FOR UPDATE` lock on the parent `cost_records` row to serialize concurrent allocation requests and validates the final committed state:
    - `SUM(allocation_percentage) <= 100.00%` per `cost_record_id`.
    - For positive cost: `MIN(allocated_converted_amount) >= 0.0000` AND `SUM(allocated_converted_amount) <= converted_cost_amount`.
    - For negative credit: `MAX(allocated_converted_amount) <= 0.0000` AND `SUM(allocated_converted_amount) >= converted_cost_amount`.
  - `INDEX idx_alloc_org_proj ON cost_allocations (organization_id, project_id, cost_record_id)`.

---

### 12.4 Budgets, Intelligence, Telemetry & Governance Tables (Tables 18–19, 20 [Re-Scoped], 21 Core; Tables 22–23 Deferred)

#### 18. `budgets` (Active Core)
Monthly spending limits at Organization, Team, or Project scope. Reporting currency is strictly derived from `organizations.default_currency` (3NF compliant).
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `scope`: VARCHAR(20), NOT NULL (Check: `scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')`).
- `team_id`: UUID, NULL.
- `project_id`: UUID, NULL.
- `name`: VARCHAR(100), NOT NULL.
- `amount`: NUMERIC(14, 2), NOT NULL (Check: `amount > 0`).
- `period`: VARCHAR(20), NOT NULL DEFAULT 'MONTHLY' (Check: `period = 'MONTHLY'`). *(The initial release strictly supports `MONTHLY` budgets; quarterly budgets are removed from active constraints and deferred to v2).*
- `alert_threshold_percent`: INTEGER, NOT NULL DEFAULT 80 (Check: `alert_threshold_percent BETWEEN 1 AND 200`).
- `revision`: INTEGER, NOT NULL DEFAULT 1 (Incremented on amount/threshold edits).
- `is_active`: BOOLEAN, NOT NULL DEFAULT TRUE.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(organization_id, name)`
  - `UNIQUE(id, organization_id)`
  - `CHECK ((scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL))`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE CASCADE`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE CASCADE`.

#### 19. `alerts` (Active Core)
Budget threshold breaches and deterministic anomaly spike alerts.
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `scope`: VARCHAR(20), NOT NULL DEFAULT 'ORGANIZATION' (Check: `scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')`).
- `budget_id`: UUID, NULL.
- `team_id`: UUID, NULL.
- `project_id`: UUID, NULL.
- `period_start_date`: DATE, NOT NULL.
- `severity`: VARCHAR(20), NOT NULL (Check: `severity IN ('INFO', 'WARNING', 'CRITICAL')`).
- `alert_type`: VARCHAR(50), NOT NULL (Check: `alert_type IN ('BUDGET_THRESHOLD', 'ANOMALY_SPIKE', 'IDLE_RESOURCE', 'TAG_HYGIENE')`).
- `threshold_percent_triggered`: INTEGER, NULL.
- `idempotency_key`: VARCHAR(150), NULL (Deterministic key preventing duplicate alerts).
- `title`: VARCHAR(200), NOT NULL.
- `message`: TEXT, NOT NULL.
- `rationale_json`: JSONB, NULL (Semi-structured calculation telemetry).
- `is_acknowledged`: BOOLEAN, NOT NULL DEFAULT FALSE.
- `acknowledged_by`: UUID, NULL, FK -> `users(id)` ON DELETE RESTRICT.
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints, Triggers & Indexes:*
  - `UNIQUE(id, organization_id)`
  - `CHECK ((is_acknowledged = FALSE AND acknowledged_by IS NULL) OR (is_acknowledged = TRUE AND acknowledged_by IS NOT NULL))`
  - `CHECK ((scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL))`
  - `CHECK ((alert_type = 'BUDGET_THRESHOLD' AND budget_id IS NOT NULL) OR (alert_type <> 'BUDGET_THRESHOLD' AND budget_id IS NULL))`
  - `FOREIGN KEY (budget_id, organization_id) REFERENCES budgets(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
  - *Trigger `trg_validate_alert_budget_consistency`:* Enforces that referenced budget has matching scope and team/project IDs.
  - *Trigger `trg_validate_alert_acknowledger_membership`:* Validates on acknowledgement that `acknowledged_by` holds an active membership with role `IN ('SYSTEM_ADMIN', 'FINOPS_MANAGER')`.
  - `UNIQUE INDEX uq_alerts_idempotency ON alerts (organization_id, idempotency_key) WHERE idempotency_key IS NOT NULL`
  - `INDEX idx_alerts_budget_period ON alerts (organization_id, budget_id, period_start_date, severity)`
  - `INDEX idx_alerts_scope_proj ON alerts (organization_id, scope, project_id)`.

#### 20. `cost_recommendations` (Active Core — Re-Scoped from `ai_recommendations`)
Auditable cost optimization recommendations generated by deterministic rule analyzers: `INTEL-02` (non-production off-hours cost patterns), `INTEL-03` (tag hygiene), and `INTEL-04` (steady-state commitment candidates). Currency is derived from `organizations.default_currency` (3NF compliant).
- `id`: UUID, PRIMARY KEY DEFAULT gen_random_uuid().
- `organization_id`: UUID, NOT NULL, FK -> `organizations(id)` ON DELETE CASCADE.
- `scope`: VARCHAR(20), NOT NULL DEFAULT 'ORGANIZATION' (Check: `scope IN ('ORGANIZATION', 'TEAM', 'PROJECT')`).
- `team_id`: UUID, NULL.
- `project_id`: UUID, NULL.
- `rule_code`: VARCHAR(30), NOT NULL (Check: `rule_code IN ('INTEL-02', 'INTEL-03', 'INTEL-04')`).
- `title`: VARCHAR(200), NOT NULL.
- `description`: TEXT, NOT NULL.
- `estimated_monthly_savings`: NUMERIC(14, 2), NOT NULL DEFAULT 0.00 (Estimated potential savings, not guaranteed).
- `rationale`: TEXT, NOT NULL (Human-readable explanation detailing billing evidence and operational limitations).
- `rationale_json`: JSONB, NULL (Exact mathematical variables, billed hours, and thresholds).
- `analysis_window_days`: INTEGER, NOT NULL DEFAULT 30.
- `is_advisory_only`: BOOLEAN, NOT NULL DEFAULT TRUE (Check: `is_advisory_only = TRUE`).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Constraints:*
  - `UNIQUE(id, organization_id)`
  - `CHECK ((scope = 'ORGANIZATION' AND team_id IS NULL AND project_id IS NULL) OR (scope = 'TEAM' AND team_id IS NOT NULL AND project_id IS NULL) OR (scope = 'PROJECT' AND team_id IS NULL AND project_id IS NOT NULL))`
  - `FOREIGN KEY (team_id, organization_id) REFERENCES teams(id, organization_id) ON DELETE RESTRICT`
  - `FOREIGN KEY (project_id, organization_id) REFERENCES projects(id, organization_id) ON DELETE RESTRICT`
  - `INDEX idx_cost_recs_scope_proj ON cost_recommendations (organization_id, scope, project_id)`.

#### 21. `audit_logs` (Active Core)
Immutable security and administrative audit trail.
- `id`: BIGSERIAL, PRIMARY KEY.
- `organization_id`: UUID, NULL, FK -> `organizations(id)` ON DELETE RESTRICT.
- `user_id`: UUID, NULL, FK -> `users(id)` ON DELETE SET NULL.
- `action`: VARCHAR(100), NOT NULL (e.g., `USER_LOGIN`, `USER_CREATE`, `BUDGET_UPDATE`, `ALLOCATION_RUN`, `FX_REVALUATION`, `REPORT_EXPORT`).
- `resource_type`: VARCHAR(50), NOT NULL.
- `resource_id`: VARCHAR(100), NULL.
- `ip_address`: VARCHAR(45), NULL.
- `user_agent`: VARCHAR(255), NULL.
- `details_json`: JSONB, NULL (Semi-structured governance metadata).
- `created_at`: TIMESTAMPTZ, NOT NULL DEFAULT CURRENT_TIMESTAMP.
- *Security Controls & Triggers:*
  - `REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM PUBLIC, app_user`
  - *Trigger `trg_audit_logs_immutable`:* Rejects any attempt to `UPDATE` or `DELETE` existing audit records.
  - *Trigger `trg_validate_audit_log_actor`:* Verifies on `INSERT` that `(user_id, organization_id)` represents a valid member when both are populated.

#### 22. `job_execution_logs` (Future Logical Design — Deferred)
Detailed background worker queue telemetry and crash recovery logging.
- *Status:* Deferred with the external worker daemon; Initial Release logs batch execution directly in `ingestion_batches` and structured JSON logs.
- *Schema:* `id` (BIGSERIAL PK), `organization_id` (UUID NULL FK), `job_name` (VARCHAR 100), `status` (VARCHAR 20), `started_at` (TIMESTAMPTZ), `finished_at` (TIMESTAMPTZ), `duration_ms` (INTEGER), `error_summary` (TEXT).

#### 23. `pbi_tenant_principals` (Future Logical Design — Deferred)
Catalog mapping PostgreSQL login roles (`pbi_org_<slug>`) strictly 1:1 to organizations for automated dynamic multi-tenant Power BI role generation.
- *Status:* Deferred in Initial Release; Power BI Desktop connects via a dedicated read-only role `pbi_reader` restricted exclusively to reporting views `view_pbi_*` over TLS.
- *Schema:* `db_role_name` (VARCHAR 63 PK), `organization_id` (UUID UNIQUE FK), `created_at` (TIMESTAMPTZ).

---

## 13. 3NF Normalization & Controlled Snapshot Documentation

### 13.1 Normal Forms Compliance
1. **First Normal Form (1NF):** Every table has an explicit atomic primary key (`UUID` or `BIGSERIAL`). All column values are atomic. Repeating cost allocations are structured as distinct rows in `cost_allocations` rather than delimited strings. Variable metadata is stored in structured `JSONB` columns without multi-valued scalar attributes.
2. **Second Normal Form (2NF):** Every non-key column is fully functionally dependent on the complete primary key across all entities, including join tables (`organization_memberships`, `allocation_rule_targets`, `cost_allocations`).
3. **Third Normal Form (3NF) & Removed Transitive Dependencies:**
   - `cost_records.provider` was **removed**: it is determined transitively by `cloud_account_id -> cloud_accounts.provider`.
   - `cost_allocations.allocated_currency` was **removed**: it is determined transitively by `cost_record_id -> cost_records.converted_currency`.
   - `budgets.currency` and `cost_recommendations.currency` were **removed**: they are determined transitively by `organization_id -> organizations.default_currency`.
   - Summary spend aggregates and unallocated residuals are **never** stored as redundant columns; they are computed dynamically via SQL views and stored procedures.

### 13.2 Controlled Financial Snapshot Exception (Documentation of Justification)
The table `cost_records` intentionally preserves:
- `converted_cost_amount`
- `converted_currency`
- `exchange_rate`
- `exchange_rate_date`
- `exchange_rate_source`

**Justification for Controlled Denormalization:** In financial accounting and cloud cost allocation, an ingested billing record represents an immutable legal transaction. Once converted, the historical spend figure must remain permanently fixed as of the transaction date—even if future exchange rates fluctuate or past exchange rates are modified. Calculating converted currency on-the-fly via dynamic joins to `exchange_rates` would cause historical spend reports to change retrospectively, violating accounting immutability and degrading query performance on multi-thousand-row aggregates. To guarantee mathematical integrity, database trigger `trg_validate_cost_record_fx_snapshot` strictly validates every write against `exchange_rates`, preventing any snapshot corruption.

---

## 14. Database Views, Stored Procedures, Triggers & ACID Transactions

The database implementation utilizes PostgreSQL 16 advanced features to enforce financial integrity, performant aggregation, and view execution security.

### 14.1 Database View 1: Application Monthly Cost Summary (`app_user` Invoker-Rights)
Combines allocated project spending with unallocated residual balances, ensuring that positive unallocated costs and negative unallocated credits/adjustments are preserved cleanly:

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

-- Privileges: Invoker rights evaluated against calling role (app_user)
-- Because view_monthly_cost_summary uses security_invoker = true, PostgreSQL evaluates
-- table permissions against the executing role (app_user). The application runtime role
-- app_user holds SELECT on cost_records, cost_allocations, projects, and teams, allowing
-- this view to execute cleanly without needing table ownership or superuser bypass rights.
REVOKE ALL ON view_monthly_cost_summary FROM PUBLIC;
GRANT SELECT ON view_monthly_cost_summary TO app_user;
```

---

### 14.2 Database Views 2–5: Power BI Reporting Views (`pbi_reader`)
Power BI Desktop connects to dedicated reporting views that provide sanitized aggregated spend data while preventing access to base tables containing passwords or audit records.

> [!IMPORTANT]
> **Tenant Isolation via Primary Demonstration Organization Filter:**
> In a multi-tenant database where Power BI Desktop connects using a shared service account (`pbi_reader`), PostgreSQL's `security_barrier = true` option alone does **not** provide tenant isolation. `security_barrier` only prevents user-defined functions and query optimizer pushdowns from inspecting rows prior to view filtering (mitigating side-channel data leakage); it does **not** filter rows by tenant unless an explicit tenant predicate is present.
> 
> To guarantee strict tenant isolation for academic demonstration and grading, all Power BI reporting views explicitly restrict data to the **Primary Demonstration Organization** (`slug = 'primary-org'`). The reporting role `pbi_reader` is granted `SELECT` access strictly to these four views, with all direct access to base tables and the un-isolated application view `view_monthly_cost_summary` revoked.

```sql
-- View 2: Power BI Monthly Cost Summary (Standalone View Filtered to Primary Demo Organization)
-- Note: Defined directly against base tables (WITHOUT security_invoker) so pbi_reader executes under
-- view owner (pbi_view_owner) permissions and does NOT require or obtain SELECT privileges on underlying base tables.
CREATE OR REPLACE VIEW view_pbi_monthly_cost_summary
WITH (security_barrier = true) AS
WITH primary_org AS (
    SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
),
allocated_rows AS (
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
    JOIN primary_org po ON ca.organization_id = po.id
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
    JOIN primary_org po ON cr.organization_id = po.id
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

-- View 3: Power BI Daily Cost Details (Reconciles allocated and unallocated daily spend for Primary Org)
CREATE OR REPLACE VIEW view_pbi_daily_cost_details
WITH (security_barrier = true) AS
WITH primary_org AS (
    SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
),
allocated_daily AS (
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
    JOIN projects p ON ca.project_id = p.id
    JOIN teams t ON p.team_id = t.id
    JOIN primary_org po ON cr.organization_id = po.id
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
    JOIN primary_org po ON cr.organization_id = po.id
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

-- View 4: Power BI Budget Status (Filtered strictly to Primary Demo Organization)
CREATE OR REPLACE VIEW view_pbi_budget_status
WITH (security_barrier = true) AS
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
WHERE b.is_active = TRUE
  AND b.organization_id = (
      SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
  );

-- View 5: Power BI Organizational Dimensions (Filtered strictly to Primary Demo Organization)
CREATE OR REPLACE VIEW view_pbi_org_dimensions
WITH (security_barrier = true) AS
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
LEFT JOIN teams t ON t.organization_id = o.id
LEFT JOIN projects p ON p.team_id = t.id
WHERE o.id = (
    SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE
);

-- =============================================================================
-- Multi-Tier Database Role & Privilege Security Model (PLANNED / UNVERIFIED)
-- =============================================================================
-- Execution boundary:
-- A) database/bootstrap/001_roles_and_database.sql runs as the bootstrap administrator and
--    creates finops_db plus all four roles. It also applies database-wide/default privileges
--    that only the bootstrap administrator can configure.
-- B) The application schema migration runs as finops_admin. The role-privilege SQL below
--    documents grants; CREATE ROLE statements are intentionally absent because finops_admin
--    has NOCREATEROLE. Role-specific ALTER DEFAULT PRIVILEGES must be executed by that role.

-- 1. finops_admin is provisioned by the one-time bootstrap script as a
-- restricted login. This migration runs AS finops_admin; it does not create roles.
-- Bootstrap administrator executes these statements before migrations:
--   CREATE ROLE finops_admin LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS;
--   GRANT CONNECT ON DATABASE finops_db TO finops_admin;
--   GRANT USAGE, CREATE ON SCHEMA public TO finops_admin;
-- The database/schema ownership transfer to finops_admin is performed by the
-- bootstrap administrator. All application objects are then created by finops_admin.

-- 2. Application Runtime role (app_user)
-- Provisioned by database/bootstrap/001_roles_and_database.sql as a restricted role.
-- This migration must not CREATE ROLE; finops_admin has NOCREATEROLE.

GRANT CONNECT ON DATABASE finops_db TO app_user;
GRANT USAGE ON SCHEMA public TO app_user;
REVOKE CREATE ON SCHEMA public FROM app_user;

-- Grant operational DML privileges on application tables to app_user
GRANT SELECT, INSERT, UPDATE, DELETE ON 
    organizations, organization_memberships, users, refresh_tokens, password_reset_tokens,
    teams, projects, cloud_accounts, allocation_rules, allocation_rule_targets,
    exchange_rates, ingestion_batches, ingestion_row_errors, cost_records,
    cost_allocations, budgets, alerts, cost_recommendations 
TO app_user;

-- Audit logs: append-only for app_user (immutability enforced by trigger & permissions)
GRANT SELECT, INSERT ON audit_logs TO app_user;
REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM app_user;

-- Sequences & Routines (Functions + Stored Procedures such as proc_evaluate_budgets) for app_user
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO app_user;
GRANT EXECUTE ON ALL ROUTINES IN SCHEMA public TO app_user;

-- 3. Dedicated non-login Power BI reporting view-owner role (pbi_view_owner)
-- Provisioned by database/bootstrap/001_roles_and_database.sql; remains NOLOGIN.

GRANT USAGE ON SCHEMA public TO pbi_view_owner;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM pbi_view_owner;

-- Narrowly scoped SELECT access strictly on the 7 underlying tables needed by the 4 views
-- (Zero access granted to users, password_reset_tokens, refresh_tokens, audit_logs, etc.)
GRANT SELECT ON organizations, teams, projects, cloud_accounts, 
                cost_records, cost_allocations, budgets TO pbi_view_owner;

-- 4. Dedicated Power BI reporting login role (pbi_reader)
-- Provisioned by database/bootstrap/001_roles_and_database.sql.
-- Credentials are provisioned via Key Vault / local .env; never committed to Git.

REVOKE ALL ON DATABASE finops_db FROM pbi_reader;
GRANT CONNECT ON DATABASE finops_db TO pbi_reader;
GRANT USAGE ON SCHEMA public TO pbi_reader;
REVOKE CREATE ON SCHEMA public FROM pbi_reader;

-- Strict revocation of all base tables, sequences, routines, and invoker-views from pbi_reader
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM pbi_reader;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM pbi_reader;
REVOKE ALL ON ALL ROUTINES IN SCHEMA public FROM pbi_reader;
REVOKE ALL ON view_monthly_cost_summary FROM PUBLIC, pbi_reader;

-- 5. Explicitly revoke default PUBLIC privileges across database and schema objects
REVOKE ALL ON DATABASE finops_db FROM PUBLIC;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL ROUTINES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

-- 6. Define default privileges for object-creating roles.
-- Execute each ALTER DEFAULT PRIVILEGES block as the named role (or its authorized administrator).
-- The postgres block belongs in the bootstrap script; the finops_admin and pbi_view_owner blocks
-- belong in the corresponding role-owned migration/setup step. Configuring defaults for postgres
-- alone does NOT cover objects created by finops_admin.
-- Guarantees that future migrations executed by finops_admin or postgres do NOT grant PUBLIC, pbi_reader,
-- or broad table access to pbi_view_owner, while ensuring app_user retains runtime access.
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE finops_admin IN SCHEMA public GRANT EXECUTE ON ROUTINES TO app_user;

ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader, pbi_view_owner;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT USAGE, SELECT ON SEQUENCES TO app_user;
ALTER DEFAULT PRIVILEGES FOR ROLE postgres IN SCHEMA public GRANT EXECUTE ON ROUTINES TO app_user;

ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON TABLES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON ROUTINES FROM PUBLIC, pbi_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE pbi_view_owner IN SCHEMA public REVOKE ALL ON SEQUENCES FROM PUBLIC, pbi_reader;

-- Future Reporting Dependencies & Append-Only Tables Policy:
-- 1) If a future migration adds a reporting dependency needed by view_pbi_*, that migration
--    must explicitly run: GRANT SELECT ON <new_reporting_table> TO pbi_view_owner;
--    keeping sensitive non-reporting tables strictly inaccessible to pbi_view_owner.
-- 2) If a future migration adds an append-only table (like audit logs), it must explicitly
--    run: REVOKE UPDATE, DELETE, TRUNCATE ON <append_only_table> FROM app_user;

-- 7. Transfer view ownership using a controlled, temporary privilege handoff.
-- PostgreSQL requires the executing role to be a member of the new owner role,
-- and the new owner role must have CREATE on the containing schema at transfer time.
-- finops_admin is temporarily made a member of pbi_view_owner; CREATE is temporary.
GRANT pbi_view_owner TO finops_admin;
GRANT CREATE ON SCHEMA public TO pbi_view_owner;
ALTER VIEW view_pbi_monthly_cost_summary OWNER TO pbi_view_owner;
ALTER VIEW view_pbi_daily_cost_details OWNER TO pbi_view_owner;
ALTER VIEW view_pbi_budget_status OWNER TO pbi_view_owner;
ALTER VIEW view_pbi_org_dimensions OWNER TO pbi_view_owner;
REVOKE CREATE ON SCHEMA public FROM pbi_view_owner;
REVOKE pbi_view_owner FROM finops_admin;
-- pbi_view_owner remains NOLOGIN; finops_admin retains no membership after transfer.

-- 8. Grant SELECT strictly and exclusively on the four approved Power BI reporting views to pbi_reader
GRANT SELECT ON view_pbi_monthly_cost_summary, view_pbi_daily_cost_details, 
                view_pbi_budget_status, view_pbi_org_dimensions TO pbi_reader;
```

---

### 14.3 Stored Procedure: Multi-Scope Budget Health Check
Evaluates all active budgets within an organization against UTC month spending bounds:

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
    -- 1. Fetch organization reporting currency
    SELECT default_currency INTO v_org_currency
    FROM organizations
    WHERE id = p_org_id AND is_active = TRUE;

    IF v_org_currency IS NULL THEN
        RETURN;
    END IF;

    -- 2. Establish UTC date boundary
    v_utc_today := (CURRENT_TIMESTAMP AT TIME ZONE 'UTC')::DATE;

    -- 3. Iterate across all active monthly budgets (Quarterly budgets deferred to v2)
    FOR v_budget IN 
        SELECT b.id, b.name, b.scope, b.amount, b.team_id, b.project_id, 
               b.period, b.alert_threshold_percent, b.revision
        FROM budgets b
        WHERE b.organization_id = p_org_id 
          AND b.is_active = TRUE 
          AND b.period = 'MONTHLY'
    LOOP
        -- Determine monthly window [v_period_start, v_period_end)
        v_period_start := DATE_TRUNC('month', v_utc_today)::DATE;
        v_period_end := (v_period_start + INTERVAL '1 month')::DATE;

        -- Calculate spend strictly matching budget scope and UTC bounds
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

        -- Evaluate spend thresholds and insert deduplicated alerts
        v_target_severity := NULL;
        v_threshold_triggered := NULL;
        v_tier_key := NULL;
        IF v_budget.amount > 0 THEN
            v_ratio := (v_current_spend / v_budget.amount) * 100.0;

            -- Critical is an independent hard boundary at 100%, regardless of
            -- a configurable warning threshold (which may be set as high as 200%).
            IF v_ratio >= 100.0 THEN
                v_target_severity := 'CRITICAL';
                v_threshold_triggered := 100;
                v_tier_key := 'CRITICAL_100';
            ELSIF v_ratio >= v_budget.alert_threshold_percent THEN
                v_target_severity := 'WARNING';
                v_threshold_triggered := v_budget.alert_threshold_percent;
                v_tier_key := 'WARNING_' || v_budget.alert_threshold_percent;
            END IF;

            IF v_target_severity IS NOT NULL THEN

                -- Deterministic key incorporates budget revision (re-alerts if threshold changed)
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
        END IF;
    END LOOP;
END;
$$;
```

---

### 14.4 Database Triggers

#### Trigger 1: FX Snapshot Validation (`trg_validate_cost_record_fx_snapshot`)
```sql
CREATE OR REPLACE FUNCTION fn_validate_cost_record_fx_snapshot()
RETURNS TRIGGER AS $$
DECLARE
    v_fx RECORD;
    v_org_curr VARCHAR(3);
BEGIN
    -- Verify organization default currency matches converted currency
    SELECT default_currency INTO v_org_curr
    FROM organizations WHERE id = NEW.organization_id;

    IF v_org_curr IS NULL OR NEW.converted_currency <> v_org_curr THEN
        RAISE EXCEPTION 'converted_currency (%) must equal organization default_currency (%)', 
            NEW.converted_currency, v_org_curr;
    END IF;

    -- Lookup referenced exchange rate
    SELECT id, organization_id, rate, effective_date, expires_at, source, base_currency, target_currency
    INTO v_fx
    FROM exchange_rates
    WHERE id = NEW.exchange_rate_id
      AND base_currency = NEW.original_currency
      AND target_currency = NEW.converted_currency;

    IF v_fx.id IS NULL THEN
        RAISE EXCEPTION 'Referenced exchange_rate_id % does not match currency pair % -> %', 
            NEW.exchange_rate_id, NEW.original_currency, NEW.converted_currency;
    END IF;

    -- Validate tenant ownership (must be global or owned by same tenant)
    IF v_fx.organization_id IS NOT NULL AND v_fx.organization_id <> NEW.organization_id THEN
        RAISE EXCEPTION 'Cannot reference an exchange rate belonging to another organization';
    END IF;

    -- Validate effective date range
    IF v_fx.effective_date > NEW.billing_date OR (v_fx.expires_at IS NOT NULL AND v_fx.expires_at < NEW.billing_date) THEN
        RAISE EXCEPTION 'Exchange rate % is not active on billing_date %', v_fx.id, NEW.billing_date;
    END IF;

    -- Enforce exact snapshot equality
    IF NEW.exchange_rate <> v_fx.rate OR NEW.exchange_rate_date <> v_fx.effective_date OR NEW.exchange_rate_source <> v_fx.source THEN
        RAISE EXCEPTION 'Cost record FX snapshot fields do not match referenced rate record';
    END IF;

    -- Enforce exact same-currency identity conversion constraints
    IF NEW.original_currency = NEW.converted_currency THEN
        IF NEW.exchange_rate <> 1.000000 THEN
            RAISE EXCEPTION 'Same-currency conversion (% -> %) requires exchange_rate = 1.000000, got %',
                NEW.original_currency, NEW.converted_currency, NEW.exchange_rate;
        END IF;

        IF v_fx.source <> 'SYSTEM_IDENTITY' THEN
            RAISE EXCEPTION 'Same-currency conversion (% -> %) requires exchange_rates.source = ''SYSTEM_IDENTITY'', got %',
                NEW.original_currency, NEW.converted_currency, v_fx.source;
        END IF;
        IF v_fx.source_priority <> 1 THEN
            RAISE EXCEPTION 'Same-currency identity rate requires source_priority = 1, got %', v_fx.source_priority;
        END IF;

        IF v_fx.base_currency <> v_fx.target_currency OR v_fx.base_currency <> NEW.original_currency THEN
            RAISE EXCEPTION 'Referenced exchange rate % currency pair (% -> %) must match same-currency pair (% -> %)',
                v_fx.id, v_fx.base_currency, v_fx.target_currency, NEW.original_currency, NEW.converted_currency;
        END IF;

        IF NEW.exchange_rate_source <> 'SYSTEM_IDENTITY' THEN
            RAISE EXCEPTION 'Same-currency cost record requires exchange_rate_source = ''SYSTEM_IDENTITY'', got %',
                NEW.exchange_rate_source;
        END IF;
    END IF;

    -- Enforce exact signed arithmetic and rounding
    IF NEW.converted_cost_amount <> ROUND(NEW.original_cost_amount * NEW.exchange_rate, 4) THEN
        RAISE EXCEPTION 'converted_cost_amount (%) does not equal ROUND(original * rate, 4) = %',
            NEW.converted_cost_amount, ROUND(NEW.original_cost_amount * NEW.exchange_rate, 4);
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_validate_cost_record_fx_snapshot
BEFORE INSERT OR UPDATE ON cost_records
FOR EACH ROW
EXECUTE FUNCTION fn_validate_cost_record_fx_snapshot();
```

#### Trigger 2: Cost Allocation Sum, Proportionality and Sign Validation (`trg_validate_cost_allocations_sum`)

> [!IMPORTANT]
> **Why a Deferred Constraint Trigger is Required:**
> In PostgreSQL, a standard row-level trigger (`AFTER ... FOR EACH ROW`) fires immediately after each individual row modification within a multi-row statement. In shared-cost allocation workflows (e.g., updating a 60%/40% split or replacing multiple allocation rows), evaluating the sum per row causes false-positive constraint violations before subsequent rows in the batch are processed.
> 
> Redesigning this as a **PostgreSQL `CONSTRAINT TRIGGER ... DEFERRABLE INITIALLY DEFERRED FOR EACH ROW`** defers validation until transaction commit (or statement end). This allows multi-row updates and deletes to execute cleanly, while validating that the final state of all allocations for each affected parent `cost_record_id` satisfies the invariant.
> 
> **Mathematical Invariant & Percentage-to-Amount Consistency:**
> The trigger validates total percentages ($\sum \text{percentage} \le 100.00\%$), sign alignment with the parent cost record, and enforces the mathematical relationship:
> $$\sum \text{allocated\_converted\_amount} = \operatorname{ROUND}\left(\frac{\text{parent.converted\_cost\_amount} \times \sum \text{allocation\_percentage}}{100.0}, 4\right)$$
> This aggregate invariant holds universally:
> 1. **Full Allocations ($\sum = 100.00\%$):** Allocations reconcile exactly to `parent.converted_cost_amount`.
> 2. **Partial Allocations ($\sum < 100.00\%$):** Slices reconcile strictly to their proportional share (e.g., a 60.00% allocation on \$100.00 spend must total exactly \$60.0000; an erroneous \$55.0000 entry is rejected).
> 3. **Signed Negative Credits:** Slices on credit/refund records preserve negative signs and exact proportional magnitude without sign flipping.
> 4. **Complete Deallocation ($\sum = 0.00\%$):** When all allocation rows are deleted, the sum evaluates to 0.0000.
> 
> **Why Aggregate Validation is the Correct Database Boundary vs. Individual Rows:**
> An individual allocation row cannot be validated in isolation at the trigger level. When allocating across multiple targets where division yields infinite repeating decimals (e.g., three 33.33% splits or non-exact dollar splits), the largest-remainder rule distributes a residual step penny ($\pm 0.0001$) across targets based on global ranking of fractional remainders and deterministic project ID tie-breakers (`project_id ASC`). Evaluating an individual row in isolation cannot determine if that specific project was the legitimate recipient of the step penny without re-running the entire multi-target ranking algorithm.
> - *Transaction Split Engine Boundary (§14.5):* Calculates 4-decimal truncation toward zero (`TRUNC(..., 4)`), ranks remainders, and deterministically assigns the residual step pennies ($\pm 0.0001$) across targets.
> - *Database Trigger Boundary (§14.4):* Acts as an absolute, tamper-proof gatekeeper enforcing the aggregate percentage-to-amount invariant, percentage bounds, and signed limits across all sibling allocations for the parent record.
> 
> **Transaction-Level Deadlock Strategy & Multi-Parent UPDATE Validation:**
> If an UPDATE operation reassigns an allocation from one billing record to another (`OLD.cost_record_id <> NEW.cost_record_id`), both the previous parent record and the new parent record must be validated.
> - *Trigger-Level Defense-in-Depth:* Within the trigger, parent locks (`SELECT ... FOR UPDATE`) are acquired in consistent ascending ID order (`LEAST(OLD, NEW)` then `GREATEST(OLD, NEW)`) to avoid intra-row deadlocks.
> - *Application-Level Deadlock Prevention:* Per-row sorting in a deferred trigger alone *does not* eliminate deadlocks under concurrent multi-parent transactions, because PostgreSQL deferred triggers execute at commit in the order mutations were queued. If Transaction A updates Parent 1 then Parent 2, while concurrent Transaction B updates Parent 2 then Parent 1, the transactions will deadlock. Therefore, application transactions performing bulk reallocations or multi-parent splits **must identify all affected parent `cost_record_id` values upfront and lock them in strictly ascending order before issuing mutations**:
>   ```sql
>   SELECT id FROM cost_records WHERE id = ANY(:affected_parent_ids) ORDER BY id ASC FOR UPDATE;
>   ```

```sql
CREATE OR REPLACE FUNCTION fn_validate_cost_allocations_sum()
RETURNS TRIGGER AS $$
DECLARE
    v_record_ids BIGINT[];
    v_rec_id BIGINT;
    v_cost RECORD;
    v_sum_pct NUMERIC(7,2);
    v_sum_amt NUMERIC(18,4);
    v_min_amt NUMERIC(18,4);
    v_max_amt NUMERIC(18,4);
    v_expected_sum_amt NUMERIC(18,4);
BEGIN
    -- 1. Identify distinct affected parent cost_record IDs
    IF TG_OP = 'INSERT' THEN
        v_record_ids := ARRAY[NEW.cost_record_id];
    ELSIF TG_OP = 'DELETE' THEN
        v_record_ids := ARRAY[OLD.cost_record_id];
    ELSIF TG_OP = 'UPDATE' THEN
        IF NEW.cost_record_id = OLD.cost_record_id THEN
            v_record_ids := ARRAY[NEW.cost_record_id];
        ELSE
            -- Reassignment between different cost records: validate BOTH parent records.
            -- Acquire locks in strictly consistent ascending ID order to eliminate intra-row deadlocks.
            IF OLD.cost_record_id < NEW.cost_record_id THEN
                v_record_ids := ARRAY[OLD.cost_record_id, NEW.cost_record_id];
            ELSE
                v_record_ids := ARRAY[NEW.cost_record_id, OLD.cost_record_id];
            END IF;
        END IF;
    END IF;

    -- 2. Validate each affected parent cost record in the final transaction state
    FOREACH v_rec_id IN ARRAY v_record_ids
    LOOP
        IF v_rec_id IS NULL THEN
            CONTINUE;
        END IF;

        -- Acquire FOR UPDATE lock in strictly consistent ascending ID order
        SELECT id, converted_cost_amount INTO v_cost
        FROM cost_records
        WHERE id = v_rec_id
        FOR UPDATE;

        -- If parent record was deleted in this transaction, permit cascade
        IF v_cost.id IS NULL THEN
            CONTINUE;
        END IF;

        -- Aggregate all active allocations for this parent record in the final transaction state
        SELECT 
            COALESCE(SUM(allocation_percentage), 0.00),
            COALESCE(SUM(allocated_converted_amount), 0.0000),
            COALESCE(MIN(allocated_converted_amount), 0.0000),
            COALESCE(MAX(allocated_converted_amount), 0.0000)
        INTO v_sum_pct, v_sum_amt, v_min_amt, v_max_amt
        FROM cost_allocations
        WHERE cost_record_id = v_rec_id;

        -- Validate percentage total (cannot exceed 100.00%)
        IF v_sum_pct > 100.00 THEN
            RAISE EXCEPTION 'Total allocation percentage (%) exceeds 100.00%% for cost_record %', v_sum_pct, v_rec_id;
        END IF;

        -- Validate signed amount bounds and sign alignment with parent cost record
        IF v_cost.converted_cost_amount >= 0 THEN
            -- Positive billing record
            IF v_min_amt < 0.0000 THEN
                RAISE EXCEPTION 'Negative allocation amount not permitted for positive cost_record %', v_rec_id;
            END IF;
            IF v_sum_amt > v_cost.converted_cost_amount THEN
                RAISE EXCEPTION 'Allocated sum (%) exceeds converted_cost_amount (%) for cost_record %', v_sum_amt, v_cost.converted_cost_amount, v_rec_id;
            END IF;
        ELSE
            -- Negative billing record (credit / refund / discount)
            IF v_max_amt > 0.0000 THEN
                RAISE EXCEPTION 'Positive allocation amount not permitted for negative credit record %', v_rec_id;
            END IF;
            IF v_sum_amt < v_cost.converted_cost_amount THEN
                RAISE EXCEPTION 'Allocated credit magnitude (%) exceeds credit amount (%) for cost_record %', v_sum_amt, v_cost.converted_cost_amount, v_rec_id;
            END IF;
        END IF;

        -- Calculate mathematically expected aggregate amount proportional to percentage sum:
        -- ROUND(parent.converted_cost_amount * SUM(allocation_percentage) / 100, 4)
        v_expected_sum_amt := ROUND((v_cost.converted_cost_amount * v_sum_pct) / 100.0, 4);

        -- Enforce percentage-to-amount consistency across both full and partial allocations:
        IF v_sum_amt <> v_expected_sum_amt THEN
            RAISE EXCEPTION 'Allocated sum (%) does not match percentage-proportional expected amount (%) = ROUND(parent (%) * % / 100, 4) for cost_record %', 
                v_sum_amt, v_expected_sum_amt, v_cost.converted_cost_amount, v_sum_pct, v_rec_id;
        END IF;
    END LOOP;

    -- In PostgreSQL, return values of AFTER triggers are ignored; returning NULL is standard
    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

-- Defined as a DEFERRABLE INITIALLY DEFERRED CONSTRAINT TRIGGER to support multi-row atomic splits
CREATE CONSTRAINT TRIGGER trg_validate_cost_allocations_sum
AFTER INSERT OR UPDATE OR DELETE ON cost_allocations
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION fn_validate_cost_allocations_sum();
```

#### Trigger 2A: Allocation Rule Target Sum (`trg_validate_rule_targets_sum`)

The deferred constraint trigger validates the final target set at transaction commit. `DIRECT` rules must have exactly one 100% target; `SHARED_SPLIT` rules may allocate up to 100%, with any remainder intentionally unallocated.

```sql
CREATE OR REPLACE FUNCTION fn_validate_rule_targets_sum()
RETURNS TRIGGER AS $$
DECLARE
    v_rule_ids UUID[];
    v_rule_id UUID;
    v_rule_type VARCHAR(20);
    v_total NUMERIC(7,2);
    v_count INTEGER;
BEGIN
    -- Validate both parents if a target is reassigned between rules.
    IF TG_OP = 'DELETE' THEN
        v_rule_ids := ARRAY[OLD.allocation_rule_id];
    ELSIF TG_OP = 'UPDATE' AND OLD.allocation_rule_id IS DISTINCT FROM NEW.allocation_rule_id THEN
        IF OLD.allocation_rule_id < NEW.allocation_rule_id THEN
            v_rule_ids := ARRAY[OLD.allocation_rule_id, NEW.allocation_rule_id];
        ELSE
            v_rule_ids := ARRAY[NEW.allocation_rule_id, OLD.allocation_rule_id];
        END IF;
    ELSE
        v_rule_ids := ARRAY[NEW.allocation_rule_id];
    END IF;

    FOREACH v_rule_id IN ARRAY v_rule_ids
    LOOP
        SELECT rule_type INTO v_rule_type
        FROM allocation_rules
        WHERE id = v_rule_id
        FOR UPDATE;

        -- A parent deleted in the same transaction may cascade its targets.
        IF NOT FOUND THEN
            CONTINUE;
        END IF;

        SELECT COALESCE(SUM(allocation_percentage), 0.00), COUNT(*)
          INTO v_total, v_count
        FROM allocation_rule_targets
        WHERE allocation_rule_id = v_rule_id;

        IF v_total > 100.00 THEN
            RAISE EXCEPTION 'Allocation rule % target total % exceeds 100%%', v_rule_id, v_total;
        END IF;

        IF v_rule_type = 'DIRECT' AND NOT (v_count = 1 AND v_total = 100.00) THEN
            RAISE EXCEPTION 'DIRECT rule % requires exactly one target totaling 100%% (count %, total %)',
                v_rule_id, v_count, v_total;
        END IF;
    END LOOP;

    RETURN NULL;
END;
$$ LANGUAGE plpgsql;

CREATE CONSTRAINT TRIGGER trg_validate_rule_targets_sum
AFTER INSERT OR UPDATE OR DELETE ON allocation_rule_targets
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION fn_validate_rule_targets_sum();
```

#### Trigger 2B: Alert/Budget Scope Consistency (`trg_validate_alert_budget_consistency`)

```sql
CREATE OR REPLACE FUNCTION fn_validate_alert_budget_consistency()
RETURNS TRIGGER AS $$
DECLARE
    v_budget RECORD;
BEGIN
    IF NEW.alert_type <> 'BUDGET_THRESHOLD' THEN
        RETURN NEW;
    END IF;

    SELECT id, organization_id, scope, team_id, project_id
      INTO v_budget
    FROM budgets
    WHERE id = NEW.budget_id
      AND organization_id = NEW.organization_id;

    IF NOT FOUND THEN
        RAISE EXCEPTION 'Budget % does not exist in organization %', NEW.budget_id, NEW.organization_id;
    END IF;

    IF NEW.scope <> v_budget.scope
       OR NEW.team_id IS DISTINCT FROM v_budget.team_id
       OR NEW.project_id IS DISTINCT FROM v_budget.project_id THEN
        RAISE EXCEPTION 'Alert scope/team/project must exactly match referenced budget %', NEW.budget_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_validate_alert_budget_consistency
BEFORE INSERT OR UPDATE OF alert_type, budget_id, organization_id, scope, team_id, project_id
ON alerts
FOR EACH ROW
EXECUTE FUNCTION fn_validate_alert_budget_consistency();
```

#### Trigger 2C: Alert Acknowledger Membership (`trg_validate_alert_acknowledger_membership`)

The membership table has one row per `(organization_id, user_id)` and its role is the authoritative authorization attribute. The check runs when an alert is acknowledged or its acknowledger changes.

```sql
CREATE OR REPLACE FUNCTION fn_validate_alert_acknowledger_membership()
RETURNS TRIGGER AS $$
DECLARE
    v_role VARCHAR(30);
BEGIN
    IF NEW.is_acknowledged = FALSE THEN
        RETURN NEW;
    END IF;

    IF NEW.acknowledged_by IS NULL THEN
        RAISE EXCEPTION 'Acknowledged alert requires acknowledged_by';
    END IF;

    SELECT role INTO v_role
    FROM organization_memberships
    WHERE organization_id = NEW.organization_id
      AND user_id = NEW.acknowledged_by;

    IF NOT FOUND OR v_role NOT IN ('SYSTEM_ADMIN', 'FINOPS_MANAGER') THEN
        RAISE EXCEPTION 'User % must have SYSTEM_ADMIN or FINOPS_MANAGER membership in organization % to acknowledge alerts',
            NEW.acknowledged_by, NEW.organization_id;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_validate_alert_acknowledger_membership
BEFORE INSERT OR UPDATE OF is_acknowledged, acknowledged_by, organization_id
ON alerts
FOR EACH ROW
EXECUTE FUNCTION fn_validate_alert_acknowledger_membership();
```

#### Trigger 3: Immutable Audit Logs (`trg_audit_logs_immutable`)

> [!CAUTION]
> **Threat Model & Trust Boundary Limitations of Audit Immutability:**
> The trigger `trg_audit_logs_immutable` and SQL permissions (`REVOKE UPDATE, DELETE, TRUNCATE ON audit_logs FROM app_user`) enforce immutability strictly against application-tier users and standard application database roles (`app_user`, `pbi_reader`).
> 
> **They do not defend against database superusers or cloud administrators** (e.g. `azure_pg_admin` or `postgres`), who retain the privilege to disable triggers (`ALTER TABLE ... DISABLE TRIGGER`), truncate tables, or directly alter disk blocks. True cryptographic WORM (Write Once, Read Many) compliance requires streaming audit events to external immutable storage (such as Azure Immutable Blob Storage with legal hold policy). Database-level immutability serves as an application-tier defense-in-depth barrier, not an absolute administrative guarantee.

```sql
CREATE OR REPLACE FUNCTION fn_audit_logs_immutable()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs entries are strictly immutable and cannot be updated or deleted';
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_audit_logs_immutable
BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW
EXECUTE FUNCTION fn_audit_logs_immutable();
```

#### Trigger 4: Historical Exchange Rate Protection (`trg_protect_referenced_fx_rates`)
Protects foreign exchange rates from retroactive tampering once referenced by billing records:

```sql
CREATE OR REPLACE FUNCTION fn_protect_referenced_fx_rates()
RETURNS TRIGGER AS $$
BEGIN
    -- If rate is actively referenced by any historical cost_records, protect immutable fields
    IF EXISTS (SELECT 1 FROM cost_records WHERE exchange_rate_id = OLD.id) THEN
        IF NEW.base_currency <> OLD.base_currency OR
           NEW.target_currency <> OLD.target_currency OR
           NEW.rate <> OLD.rate OR
           NEW.effective_date <> OLD.effective_date THEN
            RAISE EXCEPTION 'Cannot modify currency pair, rate, or effective_date for exchange_rate % referenced by historical cost records', OLD.id;
        END IF;

        -- Disallow shortening expires_at earlier than the latest billing date referencing this rate
        IF NEW.expires_at IS NOT NULL AND (OLD.expires_at IS NULL OR NEW.expires_at < OLD.expires_at) THEN
            IF EXISTS (SELECT 1 FROM cost_records WHERE exchange_rate_id = OLD.id AND billing_date > NEW.expires_at) THEN
                RAISE EXCEPTION 'Cannot set expires_at earlier than historical billing records referencing exchange_rate %', OLD.id;
            END IF;
        END IF;
    END IF;

    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_protect_referenced_fx_rates
BEFORE UPDATE ON exchange_rates
FOR EACH ROW
EXECUTE FUNCTION fn_protect_referenced_fx_rates();
```

---

### 14.5 Concrete ACID Transaction Pattern (Sign-Aware Rounding Demo)
The following transaction demonstrates atomic shared-cost allocation (60% to Project A, 40% to Project B) with sign-aware largest-remainder `TRUNC(..., 4)` rounding:

```sql
BEGIN;

-- 1. Lock parent record exclusively
SELECT id, converted_cost_amount
FROM cost_records
WHERE id = 1042 AND organization_id = '11111111-1111-1111-1111-111111111111'
FOR UPDATE;

-- 2. Clear existing allocations atomically
DELETE FROM cost_allocations
WHERE cost_record_id = 1042 AND organization_id = '11111111-1111-1111-1111-111111111111';

-- 3. Calculate 4-decimal truncation toward zero & distribute signed remainder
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
-- Invariant violations (pct > 100%, sign mismatch) trigger automatic ROLLBACK
```

---

## 15. SQL Implementation Plan & Reproducible Deliverables

To satisfy university RDBMS criteria, all SQL objects are delivered as reproducible, standalone `.sql` files inside the repository under `database/`:

```text
database/
├── migrations/
│   └── 001_initial_schema.sql             # Full DDL for 19 core tables, constraints, composite indexes, role provisioning (finops_admin, app_user, pbi_view_owner, pbi_reader) & default privileges
├── seeds/
│   └── 001_demo_data.sql                  # Initial seed data for 2 organizations, users, rules, budgets, and identity exchange rates
├── queries/
│   ├── 001_joins_and_aggregates.sql       # Complex multi-table joins, GROUP BY, HAVING residual queries
│   ├── 002_views.sql                      # DDL for view_monthly_cost_summary (security_invoker) and view_pbi_* (owned by pbi_view_owner)
│   ├── 003_transactions.sql               # Atomic split scripts with BEGIN...FOR UPDATE...COMMIT/ROLLBACK
│   └── 004_stored_procedures_and_triggers.sql # Code for proc_evaluate_budgets and all database triggers
└── tests/
    ├── 001_constraints.sql                # SQL test script validating check constraints & foreign keys
    ├── 002_tenant_isolation.sql           # SQL test script verifying Org Alpha vs Org Beta isolation & role privilege boundaries
    └── 003_allocation_integrity.sql       # Test script verifying sign-aware rounding, unallocated balances & same-currency rules
```

---

## 16. Complete API Endpoint Specifications (`/api/v1`)

Endpoints are strictly categorized across the 50 defined API routes to manage implementation complexity for a solo university developer:
- **Essential (27 Core Endpoints — Implement First):** Core functionality required for the end-to-end FinOps demonstration: Authentication & Sessions (#1–4), CSV & Synthetic Ingestion (#19, #20), Cost & Unallocated Inspection (#23, #24), Allocation Rules & Splits (#25–28), Monthly Budgets & Stored Procedure Evaluation (#29–32), Alert Center (#33–35), Cost Intelligence (#36–38), Analytics Dashboards & Report Export (#39–42), and System Health (#44).
- **Supporting (20 Administrative Endpoints — Seed-Driven / Postponable):** Organization metadata, team/project CRUD, cloud account registration, batch error inspection, audit logs, and custom FX rate entry (#5–18, #21–22, #43, #45–47). These entities can be populated via initial SQL seed scripts (`001_demo_data.sql`) during early milestones and wired to UI forms later as time permits.
- **Deferred (3 Endpoints — Explicitly Deferred to v2):** Organization invitations (#48), individual project manager assignments (#49), and live continuous cloud API syncing (#50).

All authenticated endpoints strictly enforce server-side RBAC and scope queries by the caller's verified `organization_id`.

| # | Classification | Method & Path | Purpose | Required Role | Request Data | Expected Response | Error Behavior |
|---|---|---|---|---|---|---|---|
| 1 | **Essential** | `POST /api/v1/auth/login` | Authenticate user & issue tokens | Public | `{ email, password }` | `200 OK`: `{ access_token, user, organization }` | `401` bad credentials; `429` rate limit. |
| 2 | **Essential** | `POST /api/v1/auth/refresh` | Rotate access/refresh token pair | Public (Valid token) | `{ refresh_token }` | `200 OK`: `{ access_token, refresh_token }` | `401` expired/revoked token family. |
| 3 | **Essential** | `POST /api/v1/auth/logout` | Revoke active refresh session | Authenticated | `{ refresh_token }` | `200 OK`: `{ message: "Logged out" }` | `401` invalid access token. |
| 4 | **Essential** | `GET /api/v1/auth/me` | Fetch caller profile, org & role | Authenticated | None | `200 OK`: `{ user, organization, role }` | `401` unauthorized. |
| 5 | **Supporting**| `POST /api/v1/auth/password-reset/request` | Request single-use recovery token | Public | `{ email }` | `202 Accepted`: `{ message }` | Anti-enumeration uniform response. |
| 6 | **Supporting**| `POST /api/v1/auth/password-reset/confirm` | Reset password using token | Public | `{ token, new_password }` | `200 OK`: `{ message: "Password updated" }` | `400` expired/used token; `422` weak password. |
| 7 | **Supporting**| `GET /api/v1/users` | List users in organization | `SYSTEM_ADMIN` | Query: `page, page_size, is_active` | `200 OK`: `{ items: [...], total }` | `403` non-admin. |
| 8 | **Supporting**| `POST /api/v1/users` | Provision new user account | `SYSTEM_ADMIN` | `{ email, full_name, password, role }` | `201 Created`: `{ user, role }` | `403` non-admin; `409` duplicate email. |
| 9 | **Supporting**| `PATCH /api/v1/users/{user_id}` | Update role or toggle active state | `SYSTEM_ADMIN` | `{ role?, is_active? }` | `200 OK`: updated user object | `400` self-deactivation blocked; `403` non-admin. |
| 10 | **Supporting**| `GET /api/v1/organization` | Fetch organization settings | All 3 roles | None | `200 OK`: `{ id, name, slug, default_currency }` | `401` unauthorized. |
| 11 | **Supporting**| `PATCH /api/v1/organization` | Update organization name | `SYSTEM_ADMIN` | `{ name }` | `200 OK`: updated organization | `403` non-admin; `409` currency immutable. |
| 12 | **Supporting**| `GET /api/v1/teams` | List organizational teams | All 3 roles | Query: `page, page_size` | `200 OK`: `{ items: [...] }` | `401` unauthorized. |
| 13 | **Supporting**| `POST /api/v1/teams` | Create new team | `SYSTEM_ADMIN` | `{ name, cost_center_code? }` | `201 Created`: team object | `403` non-admin; `409` duplicate name. |
| 14 | **Supporting**| `GET /api/v1/projects` | List projects (with team filter) | All 3 roles | Query: `team_id?, include_archived?` | `200 OK`: `{ items: [...] }` | `401` unauthorized. |
| 15 | **Supporting**| `POST /api/v1/projects` | Create project under team | `SYSTEM_ADMIN` | `{ team_id, name, description? }` | `201 Created`: project object | `403` non-admin; `404` invalid team. |
| 16 | **Supporting**| `PATCH /api/v1/projects/{id}` | Update project or archive | `SYSTEM_ADMIN` | `{ name?, is_archived? }` | `200 OK`: updated project | `403` non-admin; `404` not found. |
| 17 | **Supporting**| `GET /api/v1/cloud-accounts` | List cloud billing sources | All 3 roles | Query: `is_active?` | `200 OK`: `{ items: [...] }` | `401` unauthorized. |
| 18 | **Supporting**| `POST /api/v1/cloud-accounts` | Register CSV/synthetic source | `SYSTEM_ADMIN` | `{ provider, connection_mode: "CSV_ONLY" \| "SYNTHETIC", name, identifier }` | `201 Created`: account object | `403` non-admin; `422` unsupported provider or connection_mode (`LIVE_API` deferred). |
| 19 | **Essential** | `POST /api/v1/imports/csv` | Upload & ingest billing CSV | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Multipart: `cloud_account_id, file, restatement_mode?` | `201 Created`: `{ batch_id, total_rows, ingested_rows, conflict_skipped_rows }` | `400` bad CSV/headers; `413` >50MB; `403` viewer. |
| 20 | **Essential** | `POST /api/v1/imports/synthetic` | Ingest 90-day synthetic dataset | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ cloud_account_id? }` | `201 Created`: batch summary | `403` viewer. |
| 21 | **Supporting**| `GET /api/v1/imports/batches` | List import batch history | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Query: `page, page_size` | `200 OK`: `{ items: [...] }` | `403` viewer. |
| 22 | **Supporting**| `GET /api/v1/imports/batches/{id}/errors`| View line errors & conflicts | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Path: `id` | `200 OK`: `{ items: [{ row_number, error_message }] }` | `403` viewer; `404` unknown batch. |
| 23 | **Essential** | `GET /api/v1/costs` | Query paginated billing records | All 3 roles | Query: `start_date, end_date, provider?, service?, project_id?, page` | `200 OK`: `{ items: [...], total }` | `422` invalid date range. |
| 24 | **Essential** | `GET /api/v1/costs/unallocated`| Inspect unallocated billing lines | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | Query: `start_date?, end_date?, page` | `200 OK`: `{ items: [{ cost_record_id, converted_cost_amount, residual_amount }] }` | `403` viewer (restricted from raw lines). |
| 25 | **Essential** | `GET /api/v1/allocations/rules`| List priority allocation rules | All 3 roles | Query: `is_active?` | `200 OK`: `{ items: [...rules, targets] }` | `401` unauthorized. |
| 26 | **Essential** | `POST /api/v1/allocations/rules`| Create rule & target splits | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ rule_name, priority, match_*, targets: [{ project_id, pct }] }` | `201 Created`: rule object | `403` viewer; `422` target sum >100%. |
| 27 | **Essential** | `POST /api/v1/allocations/apply`| Execute automated rule engine | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ start_date?, end_date? }` | `200 OK`: `{ allocated_count, remaining_unallocated }` | `403` viewer. |
| 28 | **Essential** | `PUT /api/v1/costs/{id}/allocations` | Manual split across projects | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ splits: [{ project_id, allocation_percentage }] }` | `200 OK`: updated allocations (TRUNC rounded) | `403` viewer; `422` sum >100% or sign mismatch. |
| 29 | **Essential** | `GET /api/v1/budgets` | List monthly budgets & spend % | All 3 roles | Query: `scope?, is_active?` | `200 OK`: `{ items: [{ ...budget, current_spend, utilization_percent }] }` | `401` unauthorized. |
| 30 | **Essential** | `POST /api/v1/budgets` | Create monthly budget | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ name, scope, team_id?, project_id?, amount, alert_threshold_percent }` | `201 Created`: budget object | `403` viewer; `422` invalid scope/target. |
| 31 | **Essential** | `PATCH /api/v1/budgets/{id}` | Update limit or threshold | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ amount?, alert_threshold_percent? }` | `200 OK`: updated budget (revision incremented) | `403` viewer; `404` not found. |
| 32 | **Essential** | `POST /api/v1/budgets/evaluate`| Trigger stored procedure evaluation | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | None | `200 OK`: `{ budgets_evaluated, alerts_generated }` | `403` viewer. |
| 33 | **Essential** | `GET /api/v1/alerts` | List budget & anomaly alerts | All 3 roles | Query: `is_acknowledged?, severity?, page` | `200 OK`: `{ items: [...], total }` | `401` unauthorized. |
| 34 | **Essential** | `GET /api/v1/alerts/unread-count` | Count unacknowledged alerts | All 3 roles | None | `200 OK`: `{ unread_count: N }` | `401` unauthorized. |
| 35 | **Essential** | `PATCH /api/v1/alerts/{id}/acknowledge` | Acknowledge active alert | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | None | `200 OK`: `{ id, is_acknowledged: true, acknowledged_by }` | `403` viewer; `404` unknown alert. |
| 36 | **Essential** | `GET /api/v1/intelligence/anomalies` | Query spend spike alerts (INTEL-01) | All 3 roles | Query: `service?, start_date?` | `200 OK`: `{ items: [{ ..., rationale_json }] }` | `401` unauthorized. |
| 37 | **Essential** | `GET /api/v1/intelligence/recommendations` | List advisory savings recommendations | All 3 roles | Query: `rule_code?` | `200 OK`: `{ items: [{ rule_code, estimated_monthly_savings, rationale, is_advisory_only: true }] }` | `401` unauthorized. |
| 38 | **Essential** | `POST /api/v1/intelligence/analyze` | Execute INTEL-01 to 04 rules | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | `{ lookback_days?: 30 }` | `200 OK`: `{ anomalies_detected, recommendations_generated }` | `403` viewer. |
| 39 | **Essential** | `GET /api/v1/analytics/summary` | Dashboard KPI summary | All 3 roles | Query: `start_date, end_date` | `200 OK`: `{ total_spend, allocated_spend, unallocated_spend, avg_budget_utilization }` | `422` inverted dates. |
| 40 | **Essential** | `GET /api/v1/analytics/trends` | Time-series spend trends | All 3 roles | Query: `granularity: daily\|monthly, start_date, end_date` | `200 OK`: `{ series: [{ period, spend }] }` | `422` invalid granularity. |
| 41 | **Essential** | `GET /api/v1/analytics/breakdown` | Group spend by service/team/project | All 3 roles | Query: `group_by: service\|team\|project\|provider` | `200 OK`: `{ items: [{ key, spend, percentage }] }` | `422` invalid group_by. |
| 42 | **Essential** | `GET /api/v1/reports/export` | Download sanitized CSV/PDF report | All 3 roles | Query: `format: csv\|pdf, start_date, end_date` | `200 OK`: File stream (`text/csv` or `application/pdf`) | `422` invalid format. |
| 43 | **Supporting**| `GET /api/v1/audit-logs` | Inspect immutable audit trail | `SYSTEM_ADMIN` | Query: `action?, page, page_size` | `200 OK`: `{ items: [...], total }` | `403` FinOps / Viewer. |
| 44 | **Essential** | `GET /api/v1/health` | Liveness check & DB pool ping | Public | None | `200 OK`: `{ status: "ok", database: "connected" }` | `503` if DB connection fails. |
| 45 | **Supporting**| `GET /api/v1/exchange-rates` | List active FX rates | All 3 roles | Query: `base_currency?, target_currency?` | `200 OK`: `{ items: [...] }` | `401` unauthorized. |
| 46 | **Supporting**| `POST /api/v1/exchange-rates` | Create FX rate window | `SYSTEM_ADMIN` | `{ base_currency, target_currency, rate, effective_date, source }` | `201 Created`: FX rate object | `403` non-admin; `422` rate <= 0. |
| 47 | **Supporting**| `POST /api/v1/costs/revalue-fx` | Recompute converted amounts | `SYSTEM_ADMIN` | `{ start_date, end_date }` | `200 OK`: `{ revalued_count, budgets_evaluated }` | `403` non-admin. |
| 48 | *Deferred* | `POST /api/v1/organizations/invitations` | Issue member email invite token | `SYSTEM_ADMIN` (Deferred) | `{ email, role }` | *Deferred to v2* | Deferred (Direct user creation used). |
| 49 | *Deferred* | `POST /api/v1/projects/{id}/assign` | Assign Project Manager to project | `SYSTEM_ADMIN` (Deferred) | `{ user_id }` | *Deferred to v2* | Deferred (3-role model used). |
| 50 | *Deferred* | `POST /api/v1/cloud-accounts/{id}/sync`| Trigger live cloud API sync | `FINOPS_MANAGER` (Deferred) | None | *Deferred to v2* | Deferred (CSV/Synthetic used). |

---

## 16A. `v2.1.0` Implemented System Upgrades & Route Addendum (2026-11-28)

This addendum documents concrete architectural, schema, API, and UI refinements implemented on top of the preserved `v2.0.0` baseline without changing its core FinOps principles:

### 16A.1 Workspace Multi-Tenancy, Invitations & Extended RBAC (`backend/migrations/001_workspaces_and_invitations.sql`)
- **`organizations` Extensions:** Added `workspace_type` (`CHECK (workspace_type IN ('INDIVIDUAL', 'ORGANIZATION'))`), `owner_user_id` (`UUID REFERENCES users(id)`), and `description` (`VARCHAR(500)`). Enforces at most one personal workspace per user via partial unique index `uq_organizations_single_personal_per_owner`.
- **Workspace-Aware RBAC (`organization_memberships.role`):** Extended role constraint to `('OWNER', 'ADMIN', 'SYSTEM_ADMIN', 'FINOPS_MANAGER', 'VIEWER')` plus `is_active BOOLEAN NOT NULL DEFAULT TRUE`. `OWNER` and `ADMIN` authorize workspace management on shared `ORGANIZATION` and private `INDIVIDUAL` ledgers alongside legacy `SYSTEM_ADMIN`, while `FINOPS_MANAGER` and `VIEWER` semantics remain unchanged.
- **`invitations` Table (Activated Table 6 Lineage):** Added active `invitations` table storing SHA-256 `token_hash`, `role IN ('ADMIN', 'FINOPS_MANAGER', 'VIEWER')`, `status IN ('PENDING', 'ACCEPTED', 'REVOKED', 'EXPIRED')`, `expires_at`, and acceptor audit metadata.
- **OAuth 2.0 & Workspace Onboarding (`/api/v1/auth/*`, `/api/v1/workspaces/*`):**
  - Google & Microsoft OAuth SSO: `GET /api/v1/auth/google/authorize`, `/google/callback`, `/microsoft/authorize`, `/microsoft/callback`.
  - Authenticated password change: `POST /api/v1/auth/password`.
  - Workspace lifecycle & invitations: `GET /api/v1/workspaces`, `POST /api/v1/workspaces/personal`, `POST /api/v1/workspaces/organization`, `POST /api/v1/workspaces/switch`, `GET/PATCH/DELETE /api/v1/workspaces/members*`, `GET/POST/DELETE /api/v1/workspaces/invitations*`, `GET /api/v1/workspaces/invitations/pending`, `POST /api/v1/workspaces/invitations/accept`.

### 16A.2 Implemented Route Alignment & Lifecycle Extensions (`backend/app/`)
The implemented FastAPI application mounts the following active paths relative to the original §16 catalog:
- **Ingestion & Batch Removal (`/api/v1/costs/ingest/*`):** `POST /api/v1/costs/ingest/csv`, `GET /api/v1/costs/ingest/batches`, `GET /api/v1/costs/ingest/batches/{batch_id}/errors`, and **`DELETE /api/v1/costs/ingest/batches/{batch_id}`** (removes the uploaded batch's `cost_records` cleanly with cascaded `cost_allocations` / `ingestion_row_errors` and records a `CSV_BATCH_DELETED` audit event so bad uploads can be retracted and re-imported).
- **Cloud Accounts, Explorer & Allocations (`/api/v1/costs/*`, `/api/v1/allocations/*`, `/api/v1/projects/*`):**
  - `GET /api/v1/costs/cloud-accounts`, `POST /api/v1/costs/cloud-accounts` (`CSV_ONLY` / `SYNTHETIC`).
  - `GET /api/v1/costs/summary`, `GET /api/v1/costs/trends/monthly`, `GET /api/v1/costs/breakdown/{service|team|project}`.
  - `GET /api/v1/projects`, `POST /api/v1/projects`, **`PATCH /api/v1/projects/{project_id}`** (create and rename projects cleanly inside the active workspace with duplicate-name check), `GET /api/v1/projects/{project_id}`.
  - Full allocation rule lifecycle: `GET/POST /api/v1/allocations/rules`, `GET/PATCH/DELETE /api/v1/allocations/rules/{rule_id}`, `POST /api/v1/allocations/apply`, `GET /api/v1/allocations/summary`, `GET /api/v1/allocations`, and `PUT /api/v1/costs/{cost_record_id}/allocations`.
- **Budgets & Alerts (`/api/v1/budgets/*`, `/api/v1/alerts/*`):** Added `DELETE /api/v1/budgets/{budget_id}` alongside CRUD + `POST /api/v1/budgets/evaluate` and `/alerts/*`.
- **Cost Intelligence & Analytics (`/api/v1/intelligence/*`, `/api/v1/analytics/*`):** Added `PATCH /api/v1/intelligence/recommendations/{recommendation_id}/status`, `GET /api/v1/intelligence/comparison`, `GET /api/v1/intelligence/contributors`, and `GET /api/v1/intelligence/savings-summary`. Corrected `service.py`/`router.py` to propagate the caller workspace's `default_currency` (rather than hardcoded `"USD"`) and updated `INTEL-03` (`query_tag_hygiene_candidates`) to recognize `CostCenter`/`cost_center`/`costCenter` attribution tags alongside `Project` and `Team`.

### 16A.3 Frontend Nomos Aurora UI, Alert UX & Cloudflare Option
- **Brand & Design System (`frontend/src/components/NomosLogo.tsx`, `Layout.tsx`, `design-system/`):** Unified the **Nomos — Cloud Governance Engine** light Aurora interface (`#1B4332` primary accent), collapsible/resizable sidebar, top-bar quick CSV file trigger, and sign-out confirmation modal.
- **Inline Header Notifications, Sound/Vibration & Dismissible Banner (`Layout.tsx`, `BudgetsPage.tsx`):**
  - Clicking the top-bar Bell opens an inline **Notifications** dropdown displaying recent budget and anomaly alerts with inline acknowledgement instead of redirecting away from the active page.
  - Budget saves automatically invoke `/budgets/evaluate`, and newly released alerts (`nomos:alerts-updated`) trigger Web Audio two-tone chime + `navigator.vibrate([120, 60, 120])` feedback plus a dismissible compact notification bar anchored near the Bell icon (`localStorage`-persisted dismissal).
- **Resilient Intelligence Formatting (`IntelligencePage.tsx`, `services/intelligence.ts`):** Normalizes stringified FastAPI `Decimal` JSON responses to finite numbers, binds both backend `rationale_json` fields (`observed_spend`, `stddev_14d`, `pct_increase_vs_7d`) and fallback keys, and renders amounts in the active workspace reporting currency.
- **Alternative Edge Deployment Blueprint (`docs/cloudflare-deployment.md`):** Documents an optional **Cloudflare Pages** (frontend static build) + **Cloudflare Tunnel / Origin TLS** (FastAPI backend) + private PostgreSQL deployment model alongside the primary Azure deployment architecture in §20/§25.

---

## 17. Authentication, Session Management & Password Security

### 17.1 Password Hashing & Storage
- User passwords are never stored in plaintext. They are hashed using **`Argon2id`** via the `argon2-cffi` library, adhering to current OWASP password storage guidelines:
  - Algorithm: Argon2id (hybrid memory-hard and side-channel resistant)
  - Time cost: $t=3$ iterations
  - Memory cost: $m=65536$ KiB (64 MiB)
  - Parallelism: $p=4$ lanes
  - Salt: Cryptographically secure 16-byte random salt generated per password.

### 17.2 JWT Access Tokens & Refresh Rotation
- **Access Tokens:** Short-lived JSON Web Tokens (15–30 minutes), signed using HMAC-SHA256 (`HS256`) with a 256-bit secret stored in environment variables or Azure Key Vault. Claims include: `sub` (User UUID), `org_id` (Active Organization UUID), `role` (`SYSTEM_ADMIN | FINOPS_MANAGER | VIEWER`), and `exp`.
- **Refresh Tokens:** Issued as high-entropy random strings. Stored in `refresh_tokens` strictly as **SHA-256 hashes (`token_hash`)**.
- **Automatic Reuse Detection & Family Revocation:** Each refresh token belongs to a `token_family` UUID. When a refresh token is presented:
  - If valid and unexpired: it is marked `is_revoked = TRUE`, and a new token pair is issued within the same `token_family`.
  - If an already-revoked token is presented (indicating token theft or replay): the backend immediately revokes **all** tokens sharing that `token_family`, invalidating the attacker and victim sessions.
- **Explicit Logout:** `POST /api/v1/auth/logout` explicitly sets `is_revoked = TRUE` on the active refresh token and logs a `USER_LOGOUT` event to `audit_logs`.

### 17.3 Password Reset Protocol
Password recovery follows an auditable, single-use token protocol across two dedicated endpoints:
1. `POST /api/v1/auth/password-reset/request`: Accepts `{ "email": "user@example.com" }`. Generates a 32-byte cryptographic token, stores its SHA-256 hash in `password_reset_tokens` with a 15-minute expiration, and returns `202 Accepted` uniformly (preventing user enumeration).
   > [!WARNING]
   > **Production Security Restriction on Recovery Tokens:**
   > Returning recovery tokens in the API response payload is strictly restricted to local development and test environments (`ENVIRONMENT = 'development'`). In staging and production environments (`ENVIRONMENT = 'production'`), returning tokens in payloads is hard-disabled at the API layer: tokens are dispatched exclusively via out-of-band email notifications, and the API returns a uniform `202 Accepted` response with an empty data envelope to prevent credential exposure and account compromise.
2. `POST /api/v1/auth/password-reset/confirm`: Accepts `{ "token": "...", "new_password": "..." }`. Verifies that `used_at IS NULL` and `expires_at > CURRENT_TIMESTAMP`. Upon successful update, sets `used_at = CURRENT_TIMESTAMP`, updates `users.hashed_password`, revokes all active `refresh_tokens` for that user, and writes `PASSWORD_RESET_SUCCESS` to `audit_logs`.

---

## 18. Security Architecture & Threat Model (STRIDE)

### 18.1 Defensive Security Architecture
- **Tenant Isolation:** Enforced on every database query using parameterized SQLAlchemy filters `WHERE organization_id = :active_org_id`, backed by composite database unique and foreign keys.
- **SQL Injection Prevention:** 100% of database interactions utilize SQLAlchemy 2.0 ORM expressions or parameterized prepared statements via `asyncpg`. String concatenation and raw dynamic SQL execution are strictly prohibited.
- **XSS Mitigation:** React JSX automatically escapes dynamic values rendered in the DOM. The application strictly forbids `dangerouslySetInnerHTML`.
- **In-Transit Transit Encryption:** All client-to-API and API-to-database traffic is encrypted using TLS 1.2+ (`sslmode=require`). Server parameter negotiation (`tls_version`) and cipher suite enforcement are verified via network inspection tools.
- **HTTP Security Headers:**
  - `Strict-Transport-Security: max-age=31536000; includeSubDomains` (enforces HTTPS)
  - `X-Content-Type-Options: nosniff` (prevents MIME sniffing)
  - `X-Frame-Options: DENY` (prevents clickjacking)
  - `Content-Security-Policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'`
- **CSV Formula Injection Neutralization:** When exporting billing lines or reports to CSV, any cell beginning with dangerous formula initiation characters (`=`, `+`, `-`, `@`, `\t`, `\r`) is sanitized. **Crucial Rule:** To avoid corrupting legitimate signed negative financial values (e.g., `-250.00`), the export serializer checks whether the cell represents a valid numeric decimal. Pure signed numeric values remain unchanged (`-250.00`); cells containing formulas or text beginning with dangerous characters (e.g., `=SUM(...)`, `@HYPERLINK(...)`, `-CMD(...)`) are prefixed with an apostrophe (`'`).

### 18.2 STRIDE Threat Model

| STRIDE Category | Threat Scenario | Impact | Planned Countermeasure (`v1.9.0`) |
|---|---|---|---|
| **Spoofing** | Attacker attempts credential stuffing or replaying stolen JWT tokens. | Unauthorized account access; data breach. | Argon2id password hashing; login rate limiting (5 attempts/min); short-lived access JWTs (15 min); refresh token family reuse revocation. |
| **Tampering** | Malicious actor attempts to alter historical billing ledger lines or modify audit logs. | Corrupted financial reporting; compromised compliance. | Database triggers `trg_validate_cost_record_fx_snapshot` and `trg_protect_referenced_fx_rates`; `REVOKE UPDATE, DELETE ON audit_logs` + trigger `trg_audit_logs_immutable` (protects against application-tier tampering; external WORM storage required for superuser defense). |
| **Repudiation** | An administrator deletes allocation rules or modifies budgets and denies the action. | Lack of accountability; unresolvable billing disputes. | Centralized immutable `audit_logs` capturing `user_id`, `organization_id`, `action`, `resource_id`, client IP, user agent, and timestamp. |
| **Information Disclosure** | A `VIEWER` attempts to inspect raw unallocated lines; cross-tenant query leaks another org's data; Power BI reads password hashes. | Privacy violation; multi-tenant data leakage. | Backend FastAPI RBAC guards; query scoping by verified `organization_id` + composite FKs; Power BI role `pbi_reader` granted SELECT strictly on sanitized `view_pbi_*` reporting views with zero access to base tables. |
| **Denial of Service** | Malicious user uploads massive or corrupt CSV files (e.g., 500 MB) to exhaust memory. | Application crash; server unavailability. | Hard 50 MB upload size limit; streaming chunked processing (<= 1,000 rows/transaction); row-level error cap in `ingestion_row_errors`. |
| **Elevation of Privilege** | A `VIEWER` attempts to create new users or trigger allocation rule runs via API endpoints. | Unauthorized administrative modifications. | FastAPI server-side role dependency injection (`require_role(['SYSTEM_ADMIN'])`), returning `403 Forbidden` regardless of UI state. |

---

## 19. Security Controls Verification Checklist (`PLANNED` / `UNVERIFIED`)

> [!NOTE]
> Every checkbox below represents a **PLANNED** verification test to be executed and documented with concrete command output in Layer 2:

- [ ] **SEC-CHK-01:** Verify Argon2id password hashing parameters ($m=64\text{MB}, t=3, p=4$) and confirm passwords cannot be recovered from database dumps (`UNVERIFIED`).
- [ ] **SEC-CHK-02:** Verify refresh token family revocation: presenting a previously used refresh token revokes all sibling tokens in that family (`UNVERIFIED`).
- [ ] **SEC-CHK-03:** Verify backend RBAC enforcement: attempting administrative routes (`POST /api/v1/users`, `POST /api/v1/allocations/rules`) as `VIEWER` returns `HTTP 403 Forbidden` (`UNVERIFIED`).
- [ ] **SEC-CHK-04:** Verify cross-tenant isolation: user in Org Alpha querying `/api/v1/costs` receives zero rows belonging to Org Beta (`UNVERIFIED`).
- [ ] **SEC-CHK-05:** Verify SQL injection immunity: passing SQL injection payloads (`' OR 1=1 --`) into search and filter parameters is safely escaped by parameterized queries (`UNVERIFIED`).
- [ ] **SEC-CHK-06:** Verify CSV formula injection protection: exported CSV prefixes formula cells with `'` while leaving legitimate negative numbers (`-250.00`) as valid signed decimals (`UNVERIFIED`).
- [ ] **SEC-CHK-07:** Verify `audit_logs` immutability: executing `UPDATE audit_logs` or `DELETE FROM audit_logs` as runtime role `app_user` fails via SQL privilege revocation and `trg_audit_logs_immutable` (`UNVERIFIED`).
- [ ] **SEC-CHK-08:** Verify database role least-privilege boundaries: (a) connecting as `pbi_reader` and executing `SELECT * FROM users`, `cost_records`, or `view_monthly_cost_summary` returns `permission denied`; (b) `pbi_view_owner` is non-login (`NOLOGIN`) with zero access to sensitive tables (`users`, `password_reset_tokens`, `audit_logs`); (c) `app_user` executes DML and `view_monthly_cost_summary` cleanly while DDL (`CREATE TABLE`) returns `permission denied` (`UNVERIFIED`).
- [ ] **SEC-CHK-09:** Verify HTTP security headers: inspecting curl response headers confirms presence of `HSTS`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `CSP` (`UNVERIFIED`).
- [ ] **SEC-CHK-10:** Verify Azure database network security: PostgreSQL server rejects connections from `0.0.0.0` and enforces in-transit TLS 1.2+ encryption (`sslmode=require`); verify server parameter `tls_version` negotiation and cipher suite enforcement using OpenSSL (`UNVERIFIED`).

---

## 20. Cloud & Azure Architecture

All cloud deployment components target Microsoft Azure PaaS services, designed to fit cleanly within student credit allotments and free-tier structures.

### 20.1 Azure Component Mapping (`PLANNED` / `UNVERIFIED`)

| Cloud Component | Azure Target Service | Configuration / Tier (`PLANNED`) | Verification Status (`UNVERIFIED`) |
|---|---|---|---|
| **Relational Database** | Azure Database for PostgreSQL Flexible Server | Burstable `Standard_B1ms` (1 vCore, 2 GiB RAM, 32 GiB Storage, PG 16) | **`UNVERIFIED`:** Verify regional hourly compute and storage rates against Azure Pricing Calculator. |
| **Application Host** | Azure App Service (Linux Web App) | `B1` (Basic) or `F1` (Free) | **`UNVERIFIED`:** Verify regional availability and daily CPU limits. |
| **Object Storage** | Azure Blob Storage | Standard Hot LRS (Container: `finops-billing-uploads`) | **`UNVERIFIED`:** Verify per-GB and SAS transaction costs. |
| **Secrets Management** | Azure Key Vault | Standard Tier (Secret resolution via Managed Identity) | **`UNVERIFIED`:** Verify operation quotas vs student credits. |
| **Analytics Engine** | Power BI Desktop (Local Windows) | Standalone `.pbix` in Import Mode | Free local authoring and grading; zero Power BI Embedded capacity charges. |

### 20.2 Official Pricing, Student Credit & Licensing Status

> [!WARNING]
> **No Azure prices or licensing terms are assumed or guaranteed in this specification.** All pricing and offer structures **MUST be verified prior to provisioning:**

1. **Azure for Students Offer (`UNVERIFIED`):** Eligible full-time students receive **\$100 USD credit (12-month validity)** without requiring a credit card. *Eligibility, remaining credit balance, and service inclusions must be verified inside the Azure Education Hub (`https://azure.microsoft.com/free/students/`) prior to provisioning.*
2. **Azure Database for PostgreSQL Flexible Server (`UNVERIFIED`):** **PostgreSQL Flexible Server is NOT permanently free.** The standard Azure Free Account provides a 12-month limited allotment (`750 hours/month Standard_B1ms`, `32 GB` storage, `32 GB` backup storage). When running continuously or beyond credit limits, compute charges accrue. *Exact hourly rates must be checked on the official Azure Pricing Calculator before deployment.*
3. **Microsoft Power BI Licensing (`UNVERIFIED`):** **Power BI Desktop is completely free** for local authoring, data modeling, and offline `.pbix` inspection on Windows. Publishing and sharing reports in cloud workspaces (`app.powerbi.com`) requires paid **Power BI Pro** licenses or **Microsoft Fabric F64+ / Premium capacity**. *To eliminate all licensing costs, this project delivers a standalone local `.pbix` workbook in Import Mode.*

---

## 21. DP-900 Data Classification & Lifecycle

In compliance with academic DP-900 cloud data criteria, the platform categorizes all data assets by structure and sensitivity:

| DP-900 Category | System Artifacts | Storage & Engine | Sensitivity Tier | Lifecycle & Retention Policy |
|---|---|---|---|---|
| **Structured Data** | 19 core normalized relational tables (`cost_records`, `cost_allocations`, `organizations`, `users`, `teams`, `projects`, `budgets`, `alerts`, `exchange_rates`, `audit_logs`). | PostgreSQL 16 (Local / Azure Flexible Server) | Tier 1 (Confidential Financial & Auth) | Indefinite retention during organization active state; soft deactivation via `is_active = FALSE`; protected by `ON DELETE RESTRICT`. |
| **Semi-Structured Data** | Resource tag maps (`tags_json`), audit details (`details_json`), Cost Intelligence telemetry (`rationale_json`), batch telemetry (`ingestion_batches`), and structured JSON stdout logs. | PostgreSQL `JSONB` columns & application stdout | Tier 2 (Internal Telemetry & Metadata) | Validated on ingestion; indexed where needed; zero sensitive credentials or passwords logged. |
| **Unstructured Data** | Raw uploaded billing CSV files, synthetic test CSV fixtures, exported PDF/CSV financial audit reports, and architecture diagrams. | Local disk storage adapter (Dev) / Azure Blob Storage (Prod) | Tier 3 (Raw Files & Exports) | Retained in private storage containers (`uploads/{org_id}/{batch_id}.csv`); formula injection neutralized on export; deleted on batch rollback. |

---

## 22. Power BI Reporting Design & Multi-Tenant Isolation

### 22.1 Architecture: Option C (Standalone `.pbix` in Import Mode)
To satisfy the university business intelligence deliverable without incurring expensive cloud capacity fees:
- **Connection Mode:** **Import Mode** via Npgsql .NET Data Provider or PostgreSQL ODBC over TLS (`sslmode=require`).
- **Data Model:** VertiPaq in-memory columnar database model built from the four reporting views (`view_pbi_*`).
- **Offline Inspection:** Once refreshed, the resulting `.pbix` file is fully self-contained, allowing academic examiners to explore interactive visual drill-downs on any Windows machine running Power BI Desktop without needing live network access to the database.

### 22.2 Power BI Tenant Isolation Model

The platform enforces a multi-layered tenant isolation boundary for Power BI reporting to ensure absolute confidentiality when examiners inspect the data model:

1. **Primary Demonstration Organization Scoping (`slug = 'primary-org'`):**
   - The multi-tenant database contains data for two seeded organizations: Primary Org (`slug = 'primary-org'`) and Secondary Org (`slug = 'secondary-org'`).
   - To guarantee that Power BI Desktop imports data *only* from the active demonstration tenant, all four reporting views (`view_pbi_monthly_cost_summary`, `view_pbi_daily_cost_details`, `view_pbi_budget_status`, `view_pbi_org_dimensions`) embed an explicit tenant predicate:
     ```sql
     WHERE organization_id = (SELECT id FROM organizations WHERE slug = 'primary-org' AND is_active = TRUE)
     ```
2. **Crucial Limitation of `security_barrier = true`:**
   - PostgreSQL's `security_barrier` option instructs the query planner to prevent user-defined functions and expressions from executing ahead of the view's qualification conditions, mitigating side-channel data extraction attacks.
   - **`security_barrier = true` alone DOES NOT provide tenant isolation.** Without the explicit `WHERE organization_id = ...` predicate inside the view definition, a query against a `security_barrier` view would expose rows from all tenants across the cluster.
3. **Dedicated Database Roles & Non-Superuser View Ownership (`pbi_view_owner` & `pbi_reader`):**
   - **Reporting View Owner (`pbi_view_owner`):** Created as a dedicated non-login role (`NOLOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS`). It owns the four reporting views and possesses `SELECT` access strictly and exclusively on the 7 underlying tables needed by the views (`organizations`, `teams`, `projects`, `cloud_accounts`, `cost_records`, `cost_allocations`, `budgets`). It possesses **zero access** to sensitive tables (`users`, `password_reset_tokens`, `refresh_tokens`, `audit_logs`). Because it is `NOLOGIN`, direct connection attempts are fundamentally impossible.
   - **Dedicated Reporting Login (`pbi_reader`):** Created exclusively for Power BI Desktop data model imports with zero administrative or bypass rights (`NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS`). It has NO membership in `pbi_view_owner`, `app_user`, or `finops_admin`.
   - **Secret-Management Credential Provisioning:** Credentials for `pbi_reader` are **never hardcoded or committed** in source code or migration files; they are injected at deployment time via environment variables and Azure Key Vault secret management.
4. **Schema Usage & CREATE Restrictions:**
   - Granted `USAGE` on schema `public` (`GRANT USAGE ON SCHEMA public TO pbi_reader`) solely to resolve object names.
   - Creating objects is strictly prohibited: `REVOKE CREATE ON SCHEMA public FROM pbi_reader;` and `REVOKE ALL ON DATABASE finops_db FROM pbi_reader; GRANT CONNECT ON DATABASE finops_db TO pbi_reader;`.
5. **View Ownership & Security Evaluation Mode:**
   - All four reporting views are owned by `pbi_view_owner`.
   - Unlike the application view `view_monthly_cost_summary` (which uses `security_invoker = true`), the Power BI reporting views use standard PostgreSQL owner-rights evaluation (definer semantics). When `pbi_reader` queries `view_pbi_*`, table permissions are evaluated against the view owner (`pbi_view_owner`), ensuring `pbi_reader` **never requires or receives permissions on underlying base tables**.
6. **Explicit Privilege Revocation & Default Privileges Across All Object-Creating Roles:**
   - Direct `SELECT`, `INSERT`, `UPDATE`, and `DELETE` access on all 19 base tables (`users`, `cost_records`, `cost_allocations`, `budgets`, `audit_logs`, `password_reset_tokens`, etc.) and all sequences/routines is **strictly revoked** from `PUBLIC` and `pbi_reader`.
   - Database-wide `PUBLIC` access is closed: `REVOKE ALL ON DATABASE finops_db FROM PUBLIC;` and `REVOKE CREATE ON SCHEMA public FROM PUBLIC;`.
   - The application view `view_monthly_cost_summary` is also strictly revoked from `pbi_reader`.
   - Future migration safety: `ALTER DEFAULT PRIVILEGES` is defined for **all object-creating roles (`finops_admin`, `postgres`, and `pbi_view_owner`)** in schema `public` revoking `ALL ON TABLES`, `ALL ON ROUTINES`, and `ALL ON SEQUENCES` from `PUBLIC` and `pbi_reader` (and tables/sequences from `pbi_view_owner`), while granting required operational access to `app_user`. Future migrations introducing new reporting tables for `view_pbi_*` must explicitly grant `SELECT` on those specific tables to `pbi_view_owner`.
7. **Exclusive View Grants:**
   - The role `pbi_reader` is granted `SELECT` access **strictly and exclusively on the four sanitized reporting views**:
     - `view_pbi_monthly_cost_summary`
     - `view_pbi_daily_cost_details`
     - `view_pbi_budget_status`
     - `view_pbi_org_dimensions`
8. **Planned Negative Isolation Test Suite (`database/tests/002_tenant_isolation.sql`):**
   - **Negative Base-Table Test:** Connecting as `pbi_reader` and attempting `SELECT * FROM users;` or `SELECT * FROM cost_records;` immediately fails with `ERROR: permission denied for table ...`.
   - **Negative Sensitive Table Test (View Owner Boundary):** Even via view definitions or direct queries, `pbi_view_owner` cannot access `users`, `password_reset_tokens`, or `audit_logs` (`permission denied`).
   - **Negative Application-View Test:** Connecting as `pbi_reader` and attempting `SELECT * FROM view_monthly_cost_summary;` fails with `ERROR: permission denied for view view_monthly_cost_summary`.
   - **Negative Cross-Tenant Leakage Test:** Executing `SELECT COUNT(*) FROM view_pbi_monthly_cost_summary WHERE organization_id = (SELECT id FROM organizations WHERE slug = 'secondary-org');` returns exactly `0`. Org Beta data is completely inaccessible to the reporting role.

### 22.3 Analytical Report Pages Included in `.pbix`
1. **Executive Cost Overview:** High-level KPIs (Total Spend, Allocated Spend, Unallocated Spend, Active Projects), monthly spend trend line chart, and provider spend share (AWS vs. Azure).
2. **Team & Project Allocation Decomposition:** Multi-level matrix and decomposition tree visual drilling down from Organization -> Team -> Project -> Service, highlighting shared vs. direct costs.
3. **Budget Variance & Health Matrix:** Gauge charts and variance waterfall visuals comparing actual monthly spend against budget limits, color-coded by alert severity (Normal, Warning, Critical).
4. **Tag Hygiene & Untagged Infrastructure Scorecard:** Bar chart identifying top untagged cost drivers and tracking unallocated spend pools over time.

---

## 23. Validation, Sanitization & Error Handling

### 23.1 Input Validation Pipeline
1. **Client-Side Pre-Validation:** React forms validate required fields, positive monetary amounts, percentage bounds (0.01%–100.00%), and CSV file size/headers before dispatching network requests.
2. **Server-Side Pydantic Validation:** Every incoming API request body is parsed into strict Pydantic v2 schemas:
   - String fields are trimmed and sanitized against XSS payloads.
   - Financial amounts are parsed into Python `Decimal` objects (avoiding floating-point inaccuracies).
   - Date ranges are validated to enforce `start_date <= end_date`.
   - Unknown JSON fields are rejected (`extra = 'forbid'`).
3. **Database-Level Constraint Defense-in-Depth:** If invalid data bypasses application validation, PostgreSQL `CHECK` constraints, foreign keys, and triggers reject the transaction at the database layer.

### 23.2 Standardized Global Error Envelope
FastAPI exception handlers intercept all validation errors, database constraint violations, and authentication failures, returning a consistent JSON envelope:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The total allocation percentage exceeds 100.00%.",
    "details": [
      {
        "field": "targets",
        "issue": "Sum of target percentages is 105.00%, maximum allowed is 100.00%."
      }
    ],
    "request_id": "c4b12f6a-8b9a-4e2b-9f1c-7d3a2e1f4b5a",
    "timestamp": "2026-11-11T12:00:00Z"
  }
}
```
*Internal database connection errors, stack traces, and SQL query strings are strictly stripped from responses and logged to stderr.*

---

## 24. Comprehensive Testing Strategy

The testing strategy is organized into four sequential test suites executed during Layer 2 implementation:

```text
+---------------------------------------------------------------------------------+
|                               TESTING PYRAMID                                   |
|                                                                                 |
|                        +-----------------------------+                          |
|                        |   End-to-End & Acceptance   |   (Milestone 12)         |
|                        |   - Complete User Journeys  |                          |
|                        +-----------------------------+                          |
|                     +-----------------------------------+                       |
|                     |    Integration & API Test Suite   |   (Milestones 4, 6–9) |
|                     |    - FastAPI TestClient / pytest  |                       |
|                     +-----------------------------------+                       |
|                  +-----------------------------------------+                    |
|                  |     Database & SQL Verification Tests   |   (Milestone 2)    |
|                  |     - Constraints, Isolation, Triggers  |                    |
|                  +-----------------------------------------+                    |
|               +-----------------------------------------------+                 |
|               |          Unit Tests & Heuristic Math          |   (Milestones 3–9) |
|               |          - Rounding, Hashes, Pydantic         |                 |
|               +-----------------------------------------------+                 |
+---------------------------------------------------------------------------------+
```

1. **Unit Tests (Backend Python):**
   - Test password hashing and verification with `argon2-cffi`.
   - Test JWT creation, expiration, and claims extraction.
   - Test canonical `line_identity_hash` and `content_hash` calculation across positive and negative billing lines.
   - Test explicit same-currency identity FX rate resolution (asserts USD->USD resolves explicit identity record without silent default).
   - Test sign-aware largest-remainder `TRUNC(..., 4)` rounding math with residual distribution.
   - Test statistical anomaly detection logic (`INTEL-01`) against synthetic time-series arrays.
   - Test Cost Intelligence heuristic math: `INTEL-02` (off-hours cost patterns without hardware idleness claims) and `INTEL-04` (commitment evaluation candidates without hardware oversizing claims).
2. **Database SQL Test Suite (`database/tests/`):**
   - `001_constraints.sql`: Verifies `CHECK` constraints on role, scope, percentage, negative billing amounts, strict `period = 'MONTHLY'`, active `connection_mode IN ('CSV_ONLY', 'SYNTHETIC')`, composite `UNIQUE(id, organization_id)` on tenant tables, partial unique indexes on `exchange_rates`, and verifies that inserting `cost_records` without `exchange_rate` or `exchange_rate_source` fails (no silent defaults).
   - `002_tenant_isolation.sql`: Seeds Org Alpha (`slug = 'primary-org'`) and Org Beta (`slug = 'secondary-org'`); confirms cross-tenant queries return zero rows; verifies complete multi-tier database role boundaries:
     - *`pbi_reader` Denial Checks:* SCHEMA usage only, no CREATE, owner-rights views succeed only for Primary Org, zero rows returned for Org Beta, base tables (`users`, `cost_records`) and `view_monthly_cost_summary` return `permission denied`.
     - *`pbi_view_owner` Narrow Scoping Checks:* Asserts `pbi_view_owner` is `NOLOGIN`, holds SELECT solely on the 7 reporting dependency tables, and has zero privilege (`permission denied`) on `users`, `password_reset_tokens`, `refresh_tokens`, or `audit_logs`.
     - *`app_user` Runtime Boundary Checks:* Asserts `app_user` can execute DML on business tables and `SELECT` on `view_monthly_cost_summary` (`security_invoker = true`), is denied `UPDATE/DELETE` on `audit_logs`, and is denied DDL (`CREATE TABLE`).
     - *Future-Migration Default Privileges Check:* Creates a temporary test table as `finops_admin` (and as `postgres`) and verifies `PUBLIC`, `pbi_reader`, and `pbi_view_owner` receive zero automatic privileges while `app_user` receives runtime privileges.
   - `003_allocation_integrity.sql`: Comprehensive test suite for PostgreSQL deferred constraint trigger `trg_validate_cost_allocations_sum`, `trg_validate_cost_record_fx_snapshot`, and `trg_protect_referenced_fx_rates`:
     - *60% Partial Allocation (Valid Amount):* Inserts a 60.00% allocation on a \$100.00 parent record with \$60.0000; verifies successful COMMIT.
     - *60% Partial Allocation (Invalid Amount):* Inserts a 60.00% allocation with \$55.0000 on a \$100.00 parent; asserts transaction abort at COMMIT due to percentage-to-amount mismatch.
     - *60% + 40% Full Allocation (100%):* Inserts two target splits totaling 100.00% and \$100.0000; asserts exact reconciliation and clean COMMIT.
     - *Arbitrary Partial Allocations (< 100%):* Tests fractional splits (e.g. 25.00%, 33.33%, 75.00%) strictly asserting that `SUM(allocated_converted_amount) = ROUND(parent * SUM(pct) / 100, 4)`.
     - *Signed Negative Credit Records:* Verifies that credit/refund parent records (e.g. -\$100.00) require negative allocations (e.g. -\$60.0000 for 60%) and reject positive amounts.
     - *Multi-Row Statement Deferral:* Tests multi-row batch INSERT, UPDATE, and DELETE operations, confirming constraint evaluation is deferred until transaction COMMIT.
     - *Multi-Parent Reassignment UPDATE:* Reassigns an allocation row from Parent A to Parent B; asserts both Parent A and Parent B are validated in ascending lock order.
     - *Same-Currency Identity Conversion (Positive):* Inserting `USD -> USD` referencing an active `SYSTEM_IDENTITY` rate (`base_currency = 'USD'`, `target_currency = 'USD'`, `rate = 1.000000`) with `exchange_rate = 1.000000` and `exchange_rate_source = 'SYSTEM_IDENTITY'` succeeds cleanly.
     - *Same-Currency Identity Conversion (Negative Cases):* Asserts `trg_validate_cost_record_fx_snapshot` aborts any same-currency `USD -> USD` write that: (a) specifies `exchange_rate <> 1.000000` (e.g., `1.050000`), (b) references an exchange rate with `source <> 'SYSTEM_IDENTITY'` (e.g., `'MANUAL_ORG_CONFIG'`), (c) references a mismatched currency pair (e.g., `USD -> EUR`), or (d) specifies `cost_records.exchange_rate_source <> 'SYSTEM_IDENTITY'`.
     - *Cross-Currency & FX Snapshot Source Matching:* Verifies `EUR -> USD` cross-currency records succeed with non-unity market rates (`1.085000`) and non-identity sources while rejecting any `cost_records.exchange_rate_source` that differs from `exchange_rates.source`.
     - *Concurrency & Deadlock Prevention:* Executes interleaved concurrent transactions updating multiple parent records, verifying that application-level ascending parent row locking (`ORDER BY id ASC FOR UPDATE`) executes without deadlocks.
3. **Integration Tests (FastAPI + PostgreSQL):**
   - Ingest sample AWS and Azure CSV files; assert exact row ingestion and duplicate detection counts.
   - Test deterministic FX rate selection hierarchy (active org override -> active global -> `MISSING_EXCHANGE_RATE` error; never silently defaults to 1.0).
   - Verify that `cost_records.exchange_rate_source` is populated strictly from the resolved FX entity's `source`.
   - Test `restatement_mode = 'PRESERVE_EXISTING'` conflict skipping.
   - Trigger `proc_evaluate_budgets` and assert monthly spending bounds and warning/critical alerts are generated with correct idempotency keys.
   - Test concurrent shared-cost allocation requests under simulated load, verifying ascending lock ordering and zero deadlock aborts.
   - Test alert acknowledgement by valid member vs. rejection for departed member.
4. **Security & Acceptance Tests:**
   - Execute negative authorization matrix verifying `403 Forbidden` for unauthorized roles.
   - Verify CSV export formula sanitization with legitimate negative decimals.
   - Verify that demo password-reset tokens are never returned in response payloads outside development (`ENVIRONMENT != 'development'`).
   - Inspect security response headers and TLS encryption negotiation using curl / OpenSSL.

---

## 25. Deployment Strategy & Cost Protection Procedures

### 25.1 Cost-Controlled Azure Deployment Blueprint
1. **Dedicated Resource Group:** Provision all Azure resources within a single dedicated resource group (`rg-finops-auditor-demo`). This ensures that total environment decommissioning requires exactly one CLI command.
2. **Strict Firewall Configuration:** Never enable "Allow public access from any Azure service" (`0.0.0.0`). Configure PostgreSQL firewall rules restricted strictly to the App Service outbound IP and temporary `/32` developer IP rules for Power BI model refreshes.

### 25.2 Mandatory Resource Shutdown & Teardown Runbook

```powershell
# 1. Stop PostgreSQL Flexible Server when not in active development (stops compute billing)
az postgres flexible-server stop --resource-group rg-finops-auditor-demo --name finops-pg-demo

# 2. Restart PostgreSQL Flexible Server for demo or grading session
az postgres flexible-server start --resource-group rg-finops-auditor-demo --name finops-pg-demo

# 3. Complete Environment Teardown (Execute immediately after final grading)
az group delete --name rg-finops-auditor-demo --yes --no-wait
```

### 25.3 Azure Portal Spending Alerts
Immediately upon provisioning cloud resources, configure **Azure Cost Management Budget Alerts** at \$10, \$25, and \$50 thresholds targeting the student email address, preventing unexpected cloud credit depletion.

---

## 26. Architectural Trade-Off Analysis

| Architectural Decision | Chosen Approach | Alternative Evaluated | Trade-Off & Justification |
|---|---|---|---|
| **System Architecture** | **Modular Monolith** | Microservices Architecture | **Chosen:** Single FastAPI service + PostgreSQL 16 eliminates distributed networking, gRPC boilerplate, and message broker maintenance for a solo developer.<br>**Trade-off:** Independent horizontal scaling of individual modules is deferred, which is completely acceptable for university workloads (< 100k rows). |
| **Client Strategy** | **Web SPA (React + Vite)** | Desktop App (Tauri + Rust) | **Chosen:** Accessible via any browser; zero native OS toolchain dependencies; rapid UI development.<br>**Trade-off:** Lacks native OS desktop system tray icons and Windows toast notifications. |
| **Analytics Integration** | **Power BI Import Mode (.pbix)** | Power BI Embedded / DirectQuery | **Chosen:** Zero ongoing Azure capacity charges; enables offline grading; VertiPaq in-memory engine provides sub-second DAX slicing.<br>**Trade-off:** Reports reflect data as of the latest scheduled import refresh rather than real-time live queries. |
| **Cost Intelligence Engine** | **Deterministic Rules (`INTEL-01`–`04`)** | External LLM / Generative AI | **Chosen:** 100% reproducible; zero API quota costs; zero risk of hallucinations; mathematically auditable.<br>**Trade-off:** Lacks conversational natural-language chat interface. |
| **Billing Ingestion Source** | **CSV Uploads + Synthetic Data** | Continuous Live Cloud API Polling | **Chosen:** Deterministic testing; zero per-request AWS/Azure API billing costs; operates offline.<br>**Trade-off:** Requires periodic manual CSV export from cloud consoles. |
| **Cost Attribution Storage** | **Dedicated Table (`cost_allocations`)** | Nullable `project_id` on `cost_records` | **Chosen:** Cleanly supports 1:N shared-cost splits (e.g., 60/40), rounding reconciliation, and dynamic unallocated residuals.<br>**Trade-off:** Requires join between `cost_records` and `cost_allocations`, mitigated by composite indexes and views. |

---

## 27. Risks, Limitations & Unresolved Decisions

### 27.1 Technical Limitations
1. **Cloud Console Ingestion Latency:** Native cloud billing data (AWS CUR, Azure Cost Management) is published by cloud providers with a 12–48 hour delay. The system reflects data as published by the cloud provider.
2. **Billing Quantity vs. Hardware Utilization:** Invoiced billing meters (`usage_quantity`) indicate provisioned units, not physical CPU or RAM loads. The system operates strictly as a financial governance tool.
3. **Single Active Organization in Web UI:** While the database schema, foreign keys, and SQL test scripts are 100% multi-tenant, the Initial Release web UI operates against one provisioned primary organization, eliminating complex tenant switcher widgets.

### 27.2 Unresolved Decisions & External Dependencies (`PLANNED` / `UNVERIFIED`)
1. **Azure for Students Credit Verification:** Must be officially checked in the Azure Education Hub before provisioning live cloud resources (`EV-01`).
2. **Regional SKU Pricing Quotes:** Exact regional hourly rates for `Standard_B1ms` and App Service `B1` must be verified via the Azure Pricing Calculator before deployment (`EV-02`).
3. **Academic Submission Guidelines:** Formatting and submission guidelines established by the academic department must be reviewed prior to packaging the final `.pbix` and repository archive.

---

## 28. 12-Milestone Implementation Plan

Implementation proceeds sequentially across 12 milestones only after formal Layer 1 specification sign-off:

| Milestone | Objective | Concrete Deliverables | Dependencies | Acceptance Evidence (`UNVERIFIED` until run) |
|---|---|---|---|---|
| **M-01** | Repository & Environment Scaffolding | Git repo structure, `.env.example`, Docker Compose setup, FastAPI app skeleton. | Layer 1 Approval | Clean repo tree; verified git status; zero secrets committed. |
| **M-02** | PostgreSQL 16 RDBMS Layer | `database/migrations/001_initial_schema.sql`, `seeds/001_demo_data.sql`, queries, tests. | M-01 | All 19 core tables, constraints, views, `proc_evaluate_budgets`, and triggers pass psql execution. |
| **M-03** | FastAPI Core & Database Wiring | Async SQLAlchemy session factory, `/health` endpoint, global error handling. | M-02 | `/api/v1/health` returns `200 OK` with verified DB pool ping. |
| **M-04** | Authentication & 3-Role RBAC | Argon2id hashing, JWT/refresh rotation, password reset, 3-role middleware. | M-03 | Pytest suite passing: auth, deactivation, token reuse rejection, RBAC 403 checks. |
| **M-05** | React SPA Shell & Navigation | Vite + React + Tailwind + Recharts setup, login page, role-gated navigation. | M-04 | User logs in, views role-appropriate dashboard navigation, handles errors gracefully. |
| **M-06** | Module 1: Cloud Cost Tracking | CSV streaming parser, synthetic generator, deduplication, FX conversion, spend UI. | M-03, M-04, M-05 | Ingests 50k CSV rows with signed amounts; skips duplicates; renders Recharts trends. |
| **M-07** | Module 2: Cost Allocation | Allocation rule engine, shared splits, TRUNC rounding, unallocated view. | M-06 | Concurrency tests pass: `SELECT ... FOR UPDATE` locks parent; rounding reconciles to 4 decimals. |
| **M-08** | Module 3: Budget Management | Monthly budgets CRUD, `proc_evaluate_budgets` integration, alert center UI. | M-07 | Budgets compute UTC monthly net spend; breaches generate idempotent alerts; ack succeeds. |
| **M-09** | Module 4: Cost Intelligence | `INTEL-01` to `INTEL-04` analyzers, advisory UI cards, sanitized CSV/PDF export. | M-06, M-08 | Detects synthetic Day-45 spike & weekend dev spend with exact rationales; CSV sanitizes formulas. |
| **M-10** | Azure Cloud Deployment | Verified pricing checklist, Azure PG Flexible Server, Blob Storage, Key Vault. | M-01–M-09 | App connects over TLS to Azure PG and Blob Storage without `0.0.0.0` firewall rules. |
| **M-11** | Power BI Analytics Deliverable | Standalone `.pbix` workbook in Import Mode querying `view_pbi_*` via `pbi_reader`. | M-02, M-07, M-08 | `.pbix` refreshes cleanly; totals match React dashboard; `pbi_reader` denied base tables. |
| **M-12** | End-to-End Testing & Demo Pack | Full automated test suite report, CI pipeline, README runbook, live demo walkthrough. | M-01–M-11 | Zero failing tests; passing CI run; complete university demonstration readiness. |

---

## 29. Mandatory University Requirement Traceability Matrix

| Requirement Domain | Mandatory University Criterion | System Design Section | Implementation Milestone | Planned Verification Evidence |
|---|---|---|---|---|
| **RDBMS** | >= 5 Related Relational Tables (19 Core Tables) | Section 12 | Milestone 2 | Executed DDL script output (`\dt`) on PostgreSQL 16. |
| **RDBMS** | Third Normal Form (3NF) & Documented Exceptions | Section 13 | Milestone 2 | Schema audit proving zero transitive columns + FX snapshot trigger test. |
| **RDBMS** | Primary Keys, Foreign Keys, Constraints | Section 12 | Milestone 2 | Passing execution of `database/tests/001_constraints.sql`. |
| **RDBMS** | SQL Joins & Aggregate Queries (`GROUP BY`, `HAVING`) | Section 14.1, 14.2 | Milestone 2, 6 | Passing execution of `database/queries/001_joins_and_aggregates.sql`. |
| **RDBMS** | Database Views (`view_monthly_cost_summary`, `view_pbi_*`)| Section 14.1, 14.2 | Milestone 2, 11 | View spend reconciles 100% with `SUM(cost_records.converted_cost_amount)`. |
| **RDBMS** | Stored Procedure & Triggers | Section 14.3, 14.4 | Milestone 2, 7, 8 | Passing execution of `database/queries/004_stored_procedures_and_triggers.sql`. |
| **RDBMS** | Explicit ACID Transaction Demonstration | Section 14.5 | Milestone 2, 7 | Recorded psql execution log showing clean COMMIT & rollback on violation. |
| **RDBMS** | Performance Indexes on Queried Columns | Section 12 | Milestone 2 | `\di` output and `EXPLAIN` query plans showing index scans. |
| **RDBMS** | Reproducible SQL Scripts & Synthetic Data | Section 15 | Milestone 2 | Clean scratch execution of `database/` SQL scripts on PostgreSQL 16. |
| **Cloud / DP-900** | Structured, Semi-Structured, Unstructured Classification | Section 21 | Milestone 2, 6, 10 | Relational PG (structured), JSONB (semi-structured), Blob (unstructured). |
| **Cloud / DP-900** | Azure Database for PostgreSQL Flexible Server | Section 20 | Milestone 10 | Verified TLS connection (`sslmode=require`) without `0.0.0.0` rule. |
| **Cloud / DP-900** | Azure Blob Storage & Azure Key Vault | Section 20 | Milestone 10 | CSV uploaded to Blob container; secrets resolved via Managed Identity. |
| **Cloud / DP-900** | Verified Pricing & Mandatory Shutdown Procedures | Section 20.2, 25.2 | Milestone 10, 12 | Portal budget alerts configured; stop/teardown commands verified. |
| **Analytics** | Power BI Desktop Report (.pbix) in Import Mode | Section 22 | Milestone 11 | Standalone `.pbix` file delivered; negative test verifies `pbi_reader` isolation. |
| **Security** | Argon2id Hashing, JWT Tokens, 3-Role Backend RBAC | Section 17, 18 | Milestone 4 | Pytest suite confirming hash verification and 403 response matrix. |
| **Security** | SQLi, XSS & CSV Formula Injection Protection | Section 18.1, 23 | Milestone 3, 6, 9 | Parameterized query verification; CSV export sanitization tests. |
| **Security** | Immutable Security Audit Logging (`audit_logs`) | Section 12.4, 14.4 | Milestone 4, 12 | Test proving UPDATE/DELETE fails via `trg_audit_logs_immutable`. |
| **Security** | STRIDE Threat Model & Security Checklist | Section 18.2, 19 | Milestone 12 | Completed security checklist with recorded test evidence. |

---

## 30. References, Verification Checklist & Revision History

### 30.1 Authoritative References
1. **PostgreSQL 16 Documentation:** Views, Row-Level Security, Window Functions, Triggers, and PL/pgSQL (`https://www.postgresql.org/docs/16/`).
2. **Microsoft Azure Pricing & Terms:** Azure Pricing Calculator (`https://azure.microsoft.com/pricing/calculator/`), Azure for Students (`https://azure.microsoft.com/free/students/`), Azure Database for PostgreSQL Flexible Server (`https://azure.microsoft.com/pricing/details/postgresql/flexible-server/`).
3. **Microsoft Power BI Licensing:** Power BI Desktop and Service Licensing Overview (`https://learn.microsoft.com/power-bi/fundamentals/service-features-license-type`).
4. **OWASP Security Standards:** Password Storage Cheat Sheet (Argon2id), CSV Formula Injection Mitigation, REST Security Cheat Sheet.
5. **FinOps Foundation:** FinOps Framework & Cost Allocation Standards (`https://www.finops.org/framework/`).

### 30.2 Layer 1 Verification Checklist (`PLANNED` / `UNVERIFIED`)

- [ ] All 19 core tables, 4 deferred tables, constraints, and relationships match across documentation and ER diagram (`UNVERIFIED`).
- [ ] 3-role RBAC model (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`) is consistently documented across all sections (`UNVERIFIED`).
- [ ] All 4 core modules (Tracking, Allocation, Budgets, Deterministic Cost Intelligence) are specified without LLM/AI dependencies (`UNVERIFIED`).
- [ ] Stored procedure `proc_evaluate_budgets` and all documented database triggers are executed against PostgreSQL 16 and pass positive/negative tests (`UNVERIFIED`; complete definitions are specified in this design).
- [ ] Power BI tenant isolation model, including temporary ownership-transfer privileges and post-transfer revocation, is executed and passes cross-tenant negative tests (`UNVERIFIED`).
- [ ] All Azure pricing, student offers, and cloud licensing claims are explicitly marked `UNVERIFIED` until officially checked (`UNVERIFIED`).
- [ ] Zero application code, migrations, or cloud infrastructure have been prematurely created (`VERIFIED - LAYER 1 DESIGN ONLY`).

### 30.3 Revision History

| Version | Date | Description of Changes | Author |
|---|---|---|---|
| **v2.1.0** | 2026-11-28 | **Implemented Architecture Sync & Multi-Workspace Upgrade:** Preserved full `v2.0.0` baseline untouched at `docs/system-design-v2.0.0.md` and added Section `16A` capturing all implemented enhancements without altering core FinOps or RDBMS principles: `INDIVIDUAL`/`ORGANIZATION` multi-workspace switching & tokenized invitations (`001_workspaces_and_invitations.sql`), `OWNER`/`ADMIN` roles alongside 3 legacy roles, Google/Microsoft OAuth 2.0 SSO, `DELETE /costs/ingest/batches/{batch_id}`, `PATCH /projects/{project_id}`, `DELETE /budgets/{budget_id}`, inline Bell Notifications popover + dismissible release bar + chime/vibration feedback, dynamic `default_currency` & telemetry key fixes in Cost Intelligence + `CostCenter` tag hygiene recognition, Nomos Aurora UI, and optional Cloudflare deployment architecture (`docs/cloudflare-deployment.md`). | Engineering Update |
| **v2.0.0** | 2026-11-11 | **Final design baseline:** Corrected Docker/native bootstrap so `finops_admin` is never the Docker-created superuser; added a controlled temporary Power BI view-owner handoff with membership/schema CREATE revoked after ownership transfer; made 100% budget utilization independently CRITICAL even when the warning threshold is configured above 100%; enforced `source_priority = 1` for same-currency identity FX rows; supplied complete PL/pgSQL functions and trigger DDL for allocation-rule target totals, alert-budget consistency, and alert acknowledger membership. No implementation or deployment is claimed; all runtime verification remains `PLANNED / UNVERIFIED`. | Architecture Review |
| **v1.9.0** | 2026-11-11 | **Consolidated Final Specification (Technically Corrected & Hardened):** Consolidated the deep technical rigor of v1.8.2 with the student-manageable modular monolith scope and 3-role RBAC of v1.9.0. Completed final technical consistency and security hardening pass: (1) Defined a strictly separated 4-role database privilege model across §§7.2, 14.1, 14.2, 15, 19, 22.2, and 24 (`finops_admin` for migrations/DDL, restricted runtime `app_user` for FastAPI including `security_invoker = true` view execution and append-only `audit_logs`, dedicated non-login `pbi_view_owner`, and read-only `pbi_reader`); (2) Scoped `pbi_view_owner` `SELECT` permissions strictly to the 7 reporting dependency tables (`organizations`, `teams`, `projects`, `cloud_accounts`, `cost_records`, `cost_allocations`, `budgets`) with zero access to sensitive tables (`users`, `password_reset_tokens`, `audit_logs`); (3) Configured `ALTER DEFAULT PRIVILEGES` across all actual object-creating roles (`finops_admin`, `postgres`, `pbi_view_owner`) revoking `PUBLIC`, `pbi_reader`, and broad `pbi_view_owner` table/sequence access while preserving `app_user` runtime access and explicit future-dependency grants; (4) Extended `fn_validate_cost_record_fx_snapshot()` to enforce same-currency identity rules (`rate = 1.000000`, `source = 'SYSTEM_IDENTITY'`, `base_currency = target_currency`) alongside `DEFAULT` removals and cross-currency checks; (5) Strengthened `fn_validate_cost_allocations_sum()` aggregate proportionality invariant, formalized upfront ascending parent locking (`ORDER BY id ASC FOR UPDATE`), cleaned up `RETURN NULL` AFTER-trigger semantics, removed duplicated `allocation_rule_targets` descriptions, and expanded Section 24 negative/positive test specifications (`002_tenant_isolation.sql`, `003_allocation_integrity.sql`). Preserved all university requirements and `PLANNED / UNVERIFIED` honesty markers without premature code generation. | Senior Architecture Review |
| **v1.8.2** | 2026-11-11 | Updated `job_execution_logs` access; clarified fallback view-owner role RLS behavior under `FORCE ROW LEVEL SECURITY`. | Architecture Review |
| **v1.8.1** | 2026-11-11 | Added URL path vs. header mismatch checks; documented PostgreSQL no-RETURNING RLS rule on NULL-org rows. | Architecture Review |
| **v1.7.0** | 2026-11-11 | Standardized password reset endpoints; unified Power BI security specification; defined 9-file `database/` structure. | Security Review |
| **v1.6.0** | 2026-11-11 | Clarified custom GUC RLS trust boundary; added 23-table command-specific RLS matrix; strengthened FX snapshot triggers. | Security Review |
| **v1.5.0** | 2026-11-11 | Added signed negative billing amounts; largest-remainder TRUNC rounding; residual CTEs in Power BI views. | FinOps Review |

---

*End of System Design Specification (`docs/system-design.md`, Version 2.1.0; archived `v2.0.0` snapshot preserved at `docs/system-design-v2.0.0.md`).*
