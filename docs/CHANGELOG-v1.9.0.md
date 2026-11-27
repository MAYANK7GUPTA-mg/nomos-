# Changelog — System Design Specification (`v1.8.2` -> `v1.9.0`)

**Date:** 2026-11-11  
**Baseline:** [`docs/system-design.md`](file:///C:/Users/mayan/OneDrive/Desktop/cloud-cost-allocation-auditor/docs/system-design.md) (`v1.8.2`, preserved untouched)  
**Target Specification:** [`docs/system-design-v1.9.0.md`](file:///C:/Users/mayan/OneDrive/Desktop/cloud-cost-allocation-auditor/docs/system-design-v1.9.0.md) (`v1.9.0`)  
**Status:** Layer 1 Documentation Upgrade Only *(Implementation Status: PLANNED / UNVERIFIED)*

---

## 1. Summary of Changes Made

| Area | `v1.8.2` Baseline | `v1.9.0` Upgrade |
|---|---|---|
| **Project Positioning & Boundaries** | Mixed academic core features with enterprise SaaS/desktop/email/LLM machinery in one dense specification. | Explicitly separates **Initial Release (Solo Student Mandatory Baseline)** from **Future Enhancements (`v2+`)** across architecture, schema, modules, and APIs (`§ 1.2`). |
| **SaaS Tenant Model** | Full runtime multi-org switcher (`X-Organization-Id`, `/orgs/{org_id}` path checks, email invitation tokens, automated per-org Power BI DB role provisioning). | **Single primary organization** in runtime UI backed by verified JWT + `organization_memberships` binding, while preserving `organization_id NOT NULL` + composite `(id, organization_id)` FKs across core tables + **2-org SQL isolation tests** (`database/seeds/001_demo_data.sql`, `database/tests/002_tenant_isolation.sql`). |
| **RBAC Role Model** | **5 roles:** `Organization Owner`, `Organization Admin`, `FinOps Analyst`, `Project Manager`, `Finance Viewer` + `project_assignments` table. | **3 backend-enforced roles:** `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` (`§ 2.2`). Removes premature per-project delegation complexity while retaining complete separation of duties. |
| **Database Schema Disposition** | 23 active/planned tables spanning invitations, worker daemon logs, per-project ACLs, and dynamic PBI role catalogs. | Preserves all **23 tables accounted without deletion** (`§ 7.1`): **19 Active Core Tables** implemented in Milestone 2 + **4 Future Logical Design Tables** deferred cleanly (`organization_invitations`, `project_assignments`, `job_execution_logs`, `pbi_tenant_principals`). |
| **Cost Intelligence Module** | Positioned around AI/LLM (`ai_recommendations`) implying generative AI or ML pipeline dependencies. | Re-scoped and renamed table to `cost_recommendations` powered by **4 deterministic, transparent, explainable SQL + Python analyzers (`INTEL-01`–`INTEL-04`)** persisting numerical rationales (`rationale_json`, `is_advisory_only = TRUE`) with zero external AI SDKs (`§ 4.4`). |
| **API Endpoint Surface** | Endpoints mixing `/orgs/{org_id}` path params, invitation routes, background job log endpoints, and multi-org switches. | Clean, standardized **50-endpoint `/api/v1` contract** (`§ 10`) aligned 1:1 with the 19 core tables, 3 roles, Cost Tracking, Cost Allocation, Budget Management, Deterministic Cost Intelligence, FX rates/revaluation, Audit Logs, and Health. |
| **Local Setup & Azure Pricing Honesty** | Docker-centric local assumptions plus brief Azure cost notes. | Adds native **PostgreSQL 16 installer fallback** alongside Docker Compose (`§ 6`), explicit **DP-900 Structured/Semi-Structured/Unstructured classification (`§ 8.1`)**, official Microsoft policy & **Power BI Desktop vs. Pro/Fabric licensing distinction (`§ 8.3`)** with all regional rates honestly marked `UNVERIFIED`, plus mandatory shutdown/teardown commands (`§ 8.4`). |
| **Implementation Planning** | Broad phase outline referencing APScheduler/worker daemons and multi-org infra. | Concrete **12-Milestone Sequential Implementation Plan** (`§ 12`) mapping objectives, deliverables, dependencies, acceptance criteria, and required evidence for a solo third-semester developer. |

---

## 2. Sections Simplified for Solo-Student Achievability

1. **Tenant Resolution & Header Validation (`§ 2.1`, `§ 10`):** Eliminated runtime `X-Organization-Id` headers and `/orgs/{org_id}` path mismatch validation overhead (and the associated `/invitations` token flow) by scoping Initial Release runtime calls directly to the authenticated user's verified `organization_id` membership (`organization_memberships`).
2. **Role Hierarchy (`§ 2.2`):** Collapsed 5 roles into 3 clear roles (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`), removing `project_assignments` filtering logic across every query and frontend route.
3. **Desktop Companion & Async Worker Infrastructure (`§ 1.2`, `§ 6`):** Deferred Tauri Windows tray packaging and external APScheduler/`FOR UPDATE SKIP LOCKED` daemon orchestration (`job_execution_logs`) so the system runs reliably as a clean **Modular Monolith** (React SPA + FastAPI + PostgreSQL 16).
4. **Power BI Credential Automation (`§ 7.4`, `§ 8.2`):** Replaced dynamic PostgreSQL per-tenant login creation (`pbi_org_<slug>` / `pbi_tenant_principals`) in Initial Release with a single least-privilege read-only `pbi_reader` role restricted exclusively to the four `view_pbi_*` reporting views over TLS + `/32` temporary firewall rule.
5. **External Notification & AI Integrations (`§ 1.2`, `§ 4.4`):** Deferred Azure Communication Services email delivery and cloud LLM APIs; alerts surface cleanly in-app (`alerts` table + unread badge + acknowledgement workflow) and Cost Intelligence relies exclusively on deterministic SQL/Python math.

---

## 3. Mandatory Requirements Preserved Intact

No university RDBMS, DP-900, Power BI, or security standard was diluted or omitted:
- **RDBMS & Normalization (`§ 7.2`, `§ 7.3`, `§ 7.5`, `§ 7.6`):** `19` core relational tables (`>= 5` minimum exceeded), strict **3NF** with removed transitive dependencies (`provider`, `allocated_currency`, `currency` on budgets/recommendations) and documented controlled FX snapshot exception (`cost_records` guarded by `trg_validate_cost_record_fx_snapshot`), composite `(id, organization_id)` FKs, `CHECK` constraints, signed negative billing/credit support (`cost_records`, `cost_allocations`, largest-remainder `TRUNC(..., 4)` rounding), multi-table `JOIN`/`GROUP BY`/`HAVING <> 0` views (`view_monthly_cost_summary`, `view_pbi_*`), `proc_evaluate_budgets(p_org_id)`, immutability/sum/FX/acknowledger triggers, explicit `BEGIN ... SELECT ... FOR UPDATE ... COMMIT / ROLLBACK` scripts, composite indexes, and reproducible `database/{migrations,seeds,queries,tests}` SQL layout.
- **Deduplication & Financial Integrity (`§ 4.1`, `§ 4.2`):** `PROVIDER_ID_EXACT` + `DIMENSION_AGGREGATED` normalization (`'__UNSPECIFIED_RESOURCE__'`, `'GLOBAL'`), `restatement_mode = 'PRESERVE_EXISTING'` cross-batch conflict protection, and UTC-standardized budget windows (`TIMEZONE 'UTC'`) with idempotent `uq_alerts_idempotency`.
- **Cloud & DP-900 (`§ 8`):** Structured vs. Semi-Structured vs. Unstructured data classification table, Azure Database for PostgreSQL Flexible Server, Azure Blob Storage, Azure Key Vault, honest `UNVERIFIED` regional Azure for Students / pricing / Power BI licensing matrix, and mandatory Azure shutdown/teardown commands.
- **Security Controls (`§ 9`):** `Argon2id` passwords, refresh token rotation & logout revocation, password reset flow (`/password-reset/request` & `/confirm`), parameterized SQLAlchemy queries, CSV/upload MIME/size checks (`50 MB`), CSV formula injection escaping (`'`), XSS mitigation, HTTP security headers (`HSTS`, `X-Content-Type-Options`, `X-Frame-Options`, `CSP`), immutable `audit_logs`, STRIDE threat model, and `[ ] UNVERIFIED` Layer 1 honesty discipline (preserving `v1.8.2`'s custom-GUC RLS caveat accurately).

---

## 4. Features Classified: Initial Release vs. Future Enhancements

- **INITIAL RELEASE (`v1.9.0`):** Single primary organization runtime UX (with multi-tenant schema + 2-org SQL isolation tests), 3 roles (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`), 4 Core Modules (Cloud Cost Tracking CSV/Synthetic, Cost Allocation rules/splits/manual, Monthly Budget Management + Alerts, Deterministic Explainable Cost Intelligence `INTEL-01`–`INTEL-04`), React + Vite + Recharts SPA, FastAPI Modular Monolith, PostgreSQL 16 (Docker or native), Power BI Desktop `.pbix` Import Mode (`view_pbi_*`), Azure PG Flexible Server + Blob Storage + Key Vault deployment target, immutable `audit_logs`, sanitized CSV/PDF exports, 12 milestones.
- **FUTURE ENHANCEMENTS (`v2+`):** Multi-org self-serve signup/org-switcher UX (`organization_invitations`), `Project Manager` role + `project_assignments`, automated per-org Power BI role lifecycle (`pbi_tenant_principals`), live AWS Cost Explorer / Azure Cost Management API sync (`LIVE_API` adapters), external background job worker daemon (`job_execution_logs`), Azure Communication Services email alerts, Tauri Windows desktop system-tray companion, Generative AI / Azure OpenAI recommendations, and SaaS subscription tiers/metering/Stripe invoicing.

---

## 5. Key Architectural Decisions & Rationale

| Decision | Choice in `v1.9.0` | Reason |
|---|---|---|
| **AD-01: Architecture Style** | **Modular Monolith** over Microservices (`§ 3.1`, `§ 11.1`) | Avoids distributed network debugging, message brokers (Redis/Kafka), and container orchestration overhead for a solo developer within limited student cloud credits while preserving internal module interfaces (`app/modules/*`). |
| **AD-02: Tenancy Enforcement Strategy** | **Single Org UI + Tenant-Ready Schema + SQL Isolation Suite** (`§ 2.1`) | Delivers clean solo UX without org-switching/invitation friction while proving composite FK + SQL RLS isolation across `Org Alpha` and `Org Beta` in Milestone 2 SQL tests. |
| **AD-03: Deterministic Cost Intelligence** | **Rule-Based `INTEL-01`–`INTEL-04` (`cost_recommendations`)** (`§ 4.4`) | Eliminates LLM API keys/quotas/hallucinations during academic grading while guaranteeing 100% deterministic unit tests and human-auditable savings formulas. |
| **AD-04: Power BI Integration Mode** | **Desktop Import Mode (`.pbix`) via `view_pbi_*` + `pbi_reader`** (`§ 11.2`) | Avoids Power BI Pro/Fabric paid cloud workspace licensing charges, secures base PII tables via revoked privileges, and produces an offline-gradable `.pbix` artifact. |
| **AD-05: Ingestion Pipeline Execution** | **Bounded Synchronous Streaming (`<= 1,000` rows/tx)** (`§ 5.2`) | Removing worker queues/daemons (`job_execution_logs`) prevents async worker race bugs while reliably importing university-scale datasets (`1k–50k` rows) inside HTTP bounds. |
| **AD-06: Table Renamed Without Loss** | **`ai_recommendations` -> `cost_recommendations`** (`§ 7.1`) | Aligns database nomenclature truthfully with deterministic non-AI intelligence while retaining all traceability to the original 23-table catalog. |
