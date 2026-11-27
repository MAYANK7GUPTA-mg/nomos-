# Requirement Traceability Matrix — System Design `v1.9.0`

**Specification:** [`docs/system-design-v1.9.0.md`](file:///C:/Users/mayan/OneDrive/Desktop/cloud-cost-allocation-auditor/docs/system-design-v1.9.0.md) (`v1.9.0`)  
**Date:** 2026-11-11  
**Status Notice:** Every traceability item below maps **PLANNED** Layer 1 design sections to sequential implementation milestones (`1`–`12`). No item is verified or complete until its required completion evidence is produced and inspected in Layer 2.

---

## 1. Mandatory University RDBMS Requirements

| Req ID | Mandatory Requirement | `system-design-v1.9.0.md` Section(s) | Planned Milestone | Required Completion Evidence (`UNVERIFIED` until built) |
|---|---|---|---|---|
| **RDBMS-01** | At least 5 related PostgreSQL tables (`19` core tables in Initial Release) | `§ 7.1`, `§ 7.3` | **Milestone 2** | Executed `database/migrations/001_initial_schema.sql` output + `\dt` listing all 19 core tables on PostgreSQL 16. |
| **RDBMS-02** | Proper normalization (3NF) + documented controlled exceptions | `§ 7.2` | **Milestone 2** | Design audit proving zero transitive columns (`provider`, `allocated_currency`, budget/rec `currency` omitted) + active FX snapshot trigger test. |
| **RDBMS-03** | Primary keys, foreign keys, `CHECK` constraints, `UNIQUE` constraints | `§ 7.3` | **Milestone 2** | Passing execution of `database/tests/001_constraints.sql` showing constraint rejections on invalid role/percentage/scope/FK inserts. |
| **RDBMS-04** | Multi-table `JOIN`s & aggregate queries (`GROUP BY`, `HAVING`) | `§ 7.5`, `§ 7.6`, `§ 10` (`#24–25`, `#42–44`) | **Milestone 2**, **Milestone 6** | Passing execution of `database/queries/001_joins_and_aggregates.sql` + API breakdown/unallocated query logs preserving negative credits (`HAVING <> 0`). |
| **RDBMS-05** | SQL `VIEW` (`view_monthly_cost_summary`, `view_pbi_*`) | `§ 7.5`, `§ 7.6`, `§ 8.2` | **Milestone 2**, **Milestone 11** | Executed `database/queries/002_views.sql` output confirming view spend sums reconcile `100%` with `SUM(cost_records.converted_cost_amount)`. |
| **RDBMS-06** | Stored procedure / database triggers | `§ 4.1–4.3`, `§ 7.3`, `§ 7.5`, `§ 7.6` | **Milestone 2**, **Milestone 7**, **Milestone 8** | Passing `database/queries/004_stored_procedures_and_triggers.sql` covering `proc_evaluate_budgets`, `trg_validate_cost_record_fx_snapshot`, `trg_validate_cost_allocations_sum`, `trg_protect_referenced_fx_rates`, `trg_validate_alert_acknowledger_membership`, and `trg_audit_logs_immutable`. |
| **RDBMS-07** | Explicit transaction demonstration (`BEGIN`, `COMMIT`, `ROLLBACK`, `FOR UPDATE`) | `§ 4.2`, `§ 7.5`, `§ 7.6` | **Milestone 2**, **Milestone 7** | Recorded `psql` log from `database/queries/003_transactions.sql` + `database/tests/003_allocation_integrity.sql` proving clean `COMMIT` & full `ROLLBACK` on trigger failure. |
| **RDBMS-08** | Performance indexes aligned with query filters | `§ 2.6`, `§ 7.3` | **Milestone 2** | `\di` output + `EXPLAIN` plan confirming composite index usage (`idx_cost_org_date`, `idx_cost_service`, `idx_alloc_org_proj`, `uq_alerts_idempotency`). |
| **RDBMS-09** | Reproducible standalone SQL scripts (`migrations`, `seeds`, `queries`, `tests`) | `§ 5.2` (`NFR-04`), `§ 7.5` | **Milestone 2** | Clean scratch execution of `database/` SQL scripts against fresh local PostgreSQL 16 (and `SELECT version();` confirmation). |
| **RDBMS-10** | Multi-tenant schema readiness & cross-org SQL isolation proof | `§ 1.2`, `§ 2.1`, `§ 7.3`, `§ 7.4`, `§ 9.3` | **Milestone 2**, **Milestone 12** | `001_demo_data.sql` seeding `2` orgs + passing `database/tests/002_tenant_isolation.sql` failing negative cross-tenant FK/query attempts. |

---

## 2. Mandatory Cloud, DP-900, Licensing & Cost Protection Requirements

| Req ID | Mandatory Requirement | `system-design-v1.9.0.md` Section(s) | Planned Milestone | Required Completion Evidence (`UNVERIFIED` until executed) |
|---|---|---|---|---|
| **CLOUD-01** | DP-900 classification (Structured / Semi-Structured / Unstructured) | `§ 8.1` | **Milestone 2**, **Milestone 6**, **Milestone 10** | Relational schema (structured), `JSONB` columns + JSON stdout logs (semi-structured), raw CSV + PDF/CSV blobs in storage (unstructured) verified in integration runs. |
| **CLOUD-02** | Azure Database for PostgreSQL Flexible Server integration | `§ 6`, `§ 8.2`, `§ 8.3` | **Milestone 10** | Verified TLS (`sslmode=require`) FastAPI connection + `/health` `200 OK` against Azure Flexible Server without `0.0.0.0` firewall rule. |
| **CLOUD-03** | Azure Blob Storage for uploaded CSVs & exported reports | `§ 3.2`, `§ 8.1`, `§ 8.2` | **Milestone 6**, **Milestone 10** | Uploaded CSV (`uploads/{org_id}/{batch_id}.csv`) & exported report verified in private Blob container (local disk fallback tested in M6). |
| **CLOUD-04** | Azure Key Vault secret management in deployed environment | `§ 3.2`, `§ 6`, `§ 8.2`, `§ 9.1` | **Milestone 10** | Verified deployed backend resolving `DATABASE_URL`/`JWT_SECRET` from Key Vault / Managed Identity with zero secrets in repo. |
| **CLOUD-05** | Honest Azure free-tier, Azure for Students & regional pricing posture | `§ 8.3`, `§ 13` | **Milestone 10** | Screenshot/record of student portal Education Hub eligibility check & Azure Pricing Calculator quote prior to provisioning. |
| **CLOUD-06** | Resource shutdown, budget alerts & post-demo teardown procedure | `§ 8.4` | **Milestone 10**, **Milestone 12** | Configured Portal `$10`/`$25`/`$50` alerts + verified `az postgres flexible-server stop` / `az group delete` teardown evidence after grading. |

---

## 3. Mandatory Analytics & Business Intelligence Requirements

| Req ID | Mandatory Requirement | `system-design-v1.9.0.md` Section(s) | Planned Milestone | Required Completion Evidence (`UNVERIFIED` until built) |
|---|---|---|---|---|
| **BI-01** | Interactive web dashboards (monthly trend, breakdown, top resources, budgets) | `§ 3.2`, `§ 4.1`, `§ 5.1` (`FR-05`), `§ 10` (`#42–44`) | **Milestone 5**, **Milestone 6**, **Milestone 8** | Working React + Recharts views matching `/analytics/summary`, `/trends`, `/breakdown` numbers and signed credits cleanly. |
| **BI-02** | Power BI Desktop Import Mode (`.pbix`) via least-privilege role | `§ 3.2`, `§ 6`, `§ 7.4`, `§ 7.5`, `§ 8.3`, `§ 11.2` | **Milestone 11** | Standalone `.pbix` refreshed over TLS (`pbi_reader` querying only `view_pbi_*`), totals matching web dashboard, negative test showing `permission denied` on `cost_records`/`users`. |
| **BI-03** | Formula-sanitized CSV & PDF report exports | `§ 2.5`, `§ 5.1` (`FR-05`), `§ 9.1`, `§ 10` (`#45`) | **Milestone 9** | `pytest` confirming leading `=`, `+`, `-`, `@`, `\t`, `\r` escaped with `'` in exported CSV + valid PDF export + `audit_logs` entry. |

---

## 4. Mandatory SaaS Product, Core Module, Security & Engineering Requirements

| Req ID | Mandatory Requirement | `system-design-v1.9.0.md` Section(s) | Planned Milestone | Required Completion Evidence (`UNVERIFIED` until built) |
|---|---|---|---|---|
| **MOD-01** | Module 1: Cloud Cost Tracking (CSV + 90-day synthetic, dedup, signed credits, FX) | `§ 4.1`, `§ 5.1` (`FR-03`), `§ 10` (`#20–24`, `#48–50`) | **Milestone 6** | Passing `pytest` for `PROVIDER_ID_EXACT`, `DIMENSION_AGGREGATED` (`PRESERVE_EXISTING`), negative credits, FX snapshot trigger, and row-error diagnostics. |
| **MOD-02** | Module 2: Cost Allocation (tags, rules, shared splits, manual split, residual tracking) | `§ 4.2`, `§ 5.1` (`FR-04`), `§ 10` (`#25–30`) | **Milestone 7** | Passing concurrency/rounding `pytest` confirming `SELECT ... FOR UPDATE`, signed `TRUNC(..., 4)` reconciliation, and `allocated + unallocated = total`. |
| **MOD-03** | Module 3: Budget Management (monthly budgets, UTC evaluation, idempotent alerts) | `§ 4.3`, `§ 5.1` (`FR-06`), `§ 10` (`#31–38`) | **Milestone 8** | Passing `pytest` confirming Org/Team/Project spend aggregation, threshold `WARNING`/`CRITICAL` triggers, ack persistence across re-runs. |
| **MOD-04** | Module 4: Deterministic Cost Intelligence (`INTEL-01`–`INTEL-04`, zero LLM) | `§ 4.4`, `§ 5.1` (`FR-07`), `§ 10` (`#39–41`) | **Milestone 9** | Passing deterministic unit tests detecting synthetic Day-45 spike, weekend idle resources, untagged spend, and steady-state savings with numeric rationales. |
| **SEC-01** | Authentication (`Argon2id`, JWT/refresh rotation, logout revocation, password reset, rate limit) | `§ 2.2`, `§ 9.1`, `§ 9.3`, `§ 10` (`#1–6`) | **Milestone 4** | Passing `pytest` confirming hash storage, logout invalidation, single-use reset replay rejection, `is_active=false` block, and `429` throttling. |
| **SEC-02** | 3-Role Backend RBAC (`SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER`) | `§ 2.2`, `§ 5.1` (`FR-02`), `§ 9.1`, `§ 10` | **Milestone 4**, **Milestone 12** | Passing automated endpoint permission matrix test confirming `HTTP 403` for unauthorized role combinations across all protected routes. |
| **SEC-03** | Injection, XSS, file upload & HTTP security header protections | `§ 9.1–9.3`, `§ 5.2` (`NFR-03`) | **Milestone 3**, **Milestone 4**, **Milestone 6**, **Milestone 12** | Passing tests rejecting oversized/bad-MIME uploads, parameterized SQL verification, React JSX safety check, and response header assertions (`CSP`, `nosniff`, `DENY`, `HSTS`). |
| **SEC-04** | Immutable security & governance `audit_logs` | `§ 2.5`, `§ 5.1` (`FR-08`), `§ 7.3`, `§ 9.1`, `§ 10` (`#46`) | **Milestone 4**, **Milestone 12** | Test proving `app_user` `UPDATE`/`DELETE` fails via privilege revocation + `trg_audit_logs_immutable`, and `GET /audit-logs` returns `403` for non-admins. |
| **ENG-01** | Modular Monolith vs. Microservices trade-off & clean modular codebase | `§ 3`, `§ 11.1`, `§ 11.2` | **Milestone 1**, **Milestone 3**, **Milestone 12** | Repository inspection confirming modular `backend/app/modules/*` package separation, zero message-broker bloat, and working single-service boot. |
| **ENG-02** | STRIDE Threat Model, CI workflow & reproducible 12-milestone delivery | `§ 2.5`, `§ 9.2`, `§ 12` | **Milestone 12** | Passing GitHub Actions CI run (`pytest`, `npm run build`, PostgreSQL 16 SQL test suite) and signed verification evidence log prior to academic demo. |
