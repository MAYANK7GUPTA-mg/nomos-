# Cloud Cost Allocation Auditor — CSV Ingestion, Metrics, and Analytics Guide

## 1. Executive Summary & Architecture

This document describes the multi-cloud billing CSV ingestion pipeline, deduplication engine, foreign exchange (FX) conversion model, and executive analytics metrics implemented in **Milestone M-05 (Dashboard and Cost Tracking)**.

Authoritative specification: `docs/system-design.md` v2.0.0 (§12.1, §12.2, §16, §18.1).

---

## 2. Billing CSV Specifications

### 2.1 File Constraints
- **MIME & Formats:** RFC 4180 UTF-8 encoded text/CSV (`.csv`, `.txt`).
- **Maximum File Size:** 50 MB per upload.
- **Encoding:** UTF-8 and UTF-8 with BOM (`utf-8-sig`) are supported.

### 2.2 Column Schema

| Column Name | Required | Data Type | Description |
| :--- | :---: | :--- | :--- |
| `billing_date` | **Yes** | Date (`YYYY-MM-DD`) | Billing usage date for the line item. |
| `service_name` | **Yes** | String (1-100 chars) | Cloud provider service name (e.g. `AmazonEC2`, `Virtual Machines`). |
| `resource_id` | **Yes** | String (1-255 chars) | Unique identifier for cloud resource (e.g. ARN, VM ID). |
| `original_cost_amount` | **Yes** | Numeric(18, 4) | Incurred cost amount in the original billing currency. |
| `original_currency` | **Yes** | String (3 chars) | 3-letter ISO 4217 currency code (e.g. `USD`, `INR`). |
| `cloud_account_id` | Optional | UUID / Identifier | Target cloud provider account ID or identifier. |
| `provider_line_item_id` | Optional | String (1-255 chars) | Upstream cloud provider invoice line item identifier. |
| `resource_name` | Optional | String (1-255 chars) | Human-readable resource tag or label. |
| `region` | Optional | String (1-50 chars) | Cloud datacenter or region (defaults to `GLOBAL`). |
| `sku_id` | Optional | String (1-120 chars) | Provider billing SKU identifier. |
| `meter_name` | Optional | String (1-150 chars) | Consumption meter description. |
| `usage_type` | Optional | String (1-150 chars) | Sub-service usage type category. |
| `charge_type` | Optional | String (1-50 chars) | Charge classification (e.g. `Usage`, `Purchase`). |
| `pricing_unit` | Optional | String (1-50 chars) | Billed unit of measure (e.g. `Hrs`, `GB-Mo`). |
| `usage_quantity` | Optional | Numeric(18, 6) | Quantity consumed (defaults to `0.000000`). |
| `tags` | Optional | JSON or String | Resource metadata key-value tags. |

---

## 3. Data Validation & Row-Level Error Tracking

The ingestion pipeline validates every line item before database persistence:
1. **Header Validation:** Missing required columns immediately reject the request with HTTP `422 Unprocessable Entity`.
2. **Row Format Validation:** If an individual row contains invalid date formats, non-numeric costs, or unmapped accounts, the row is recorded in `ingestion_row_errors` and skipped without failing the entire batch:
   - `row_number`: 1-based line index in the source file.
   - `raw_snippet`: Up to 500 characters of the raw CSV line for auditing.
   - `error_message`: Human-readable validation failure reason.
3. **Audit Logging:** Every CSV import logs `CSV_IMPORT_INITIATED`, and either `CSV_IMPORT_SUCCESS` or `CSV_IMPORT_FAILED` in the immutable `audit_logs` table.

---

## 4. Deduplication Engine (Tier 1 & Tier 2)

Deduplication protects against duplicate line items in concurrent uploads or restated billing exports.

### 4.1 Cryptographic Hash Formulation
- **Tier 1 (`PROVIDER_ID_EXACT`):**
  When `provider_line_item_id` is present:
  $$\text{line\_identity\_hash} = \text{SHA-256}(\text{provider\_line\_item\_id})$$
- **Tier 2 (`DIMENSION_AGGREGATED`):**
  When `provider_line_item_id` is empty:
  $$\text{line\_identity\_hash} = \text{SHA-256}(\text{service\_name} \parallel \text{resource\_id} \parallel \text{region} \parallel \text{sku\_id} \parallel \text{usage\_type} \parallel \text{charge\_type} \parallel \text{original\_currency})$$
- **Content Hash:**
  $$\text{content\_hash} = \text{SHA-256}(\text{line\_identity\_hash} \parallel \text{usage\_quantity} \parallel \text{original\_cost\_amount})$$

### 4.2 Invariant Database Constraint
Database uniqueness is enforced by:
```sql
CONSTRAINT uq_cost_records_dedup UNIQUE (organization_id, cloud_account_id, billing_date, line_identity_hash)
```
When `restatement_mode = 'PRESERVE_EXISTING'`, existing records are recognized, counted under `duplicate_rows`, and skipped without triggering SQL constraint violations.

---

## 5. Foreign Exchange (FX) Snapshotting

Every cost record stores an immutable snapshot of currency conversion at insertion time.

### 5.1 Database Trigger (`trg_validate_cost_record_fx_snapshot`)
PostgreSQL enforces the following invariants:
1. `converted_currency` must equal `organizations.default_currency`.
2. `exchange_rate_id` must reference a valid record in `exchange_rates` active on `billing_date`.
3. Same-currency conversion (e.g. `INR -> INR` or `USD -> USD`) requires:
   - `exchange_rate = 1.000000`
   - `source = 'SYSTEM_IDENTITY'`
   - `source_priority = 1`
4. Calculated amount check:
   $$\text{converted\_cost\_amount} = \text{ROUND}(\text{original\_cost\_amount} \times \text{exchange\_rate}, 4)$$

---

## 6. Executive KPI Metrics

| Metric | API Field | Calculation Formula |
| :--- | :--- | :--- |
| **Total Cloud Spend** | `total_expenditure` | $\sum \text{converted\_cost\_amount}$ within filter date range |
| **Latest Month Spend** | `current_month_expenditure` | $\sum \text{converted\_cost\_amount}$ for latest calendar month with spend |
| **Preceding Month Spend**| `previous_month_expenditure`| $\sum \text{converted\_cost\_amount}$ for month prior to latest month |
| **MoM % Change** | `mom_percentage_change` | $\frac{\text{Current} - \text{Previous}}{\text{Previous}} \times 100\%$ (safeguarded against zero division) |
| **Total Records** | `total_cost_records` | $\text{COUNT}(id)$ in `cost_records` for tenant |
| **Cloud Accounts** | `active_cloud_accounts` | $\text{COUNT}(id)$ in `cloud_accounts` where `is_active = TRUE` |
| **Ingestion Batches** | `total_ingestion_batches`| $\text{COUNT}(id)$ in `ingestion_batches` for tenant |

---

## 7. Role-Based Access Control (RBAC) Matrix

| Endpoint | HTTP Method | Allowed Roles | Viewer Forbidden (403)? |
| :--- | :---: | :--- | :---: |
| `/api/v1/costs/ingest/csv` | `POST` | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | **Yes (403)** |
| `/api/v1/costs/ingest/batches` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | **Yes (403)** |
| `/api/v1/costs/ingest/batches/{id}/errors` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER` | **Yes (403)** |
| `/api/v1/costs` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
| `/api/v1/costs/summary` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
| `/api/v1/costs/trends/monthly` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
| `/api/v1/costs/breakdown/service` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
| `/api/v1/costs/breakdown/team` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
| `/api/v1/costs/breakdown/project` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
| `/api/v1/costs/cloud-accounts` | `GET` | `SYSTEM_ADMIN`, `FINOPS_MANAGER`, `VIEWER` | No (200) |
