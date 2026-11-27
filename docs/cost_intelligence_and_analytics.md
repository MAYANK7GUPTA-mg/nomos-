# Cost Intelligence and Analytics Specification & Architecture (M-07)

**Document Version:** 1.1.0  
**Status:** Approved & Implemented with Corrections  
**Authoritative Architectural Frozen Spec:** `docs/system-design.md` v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41)

---

## 1. Executive Summary

Milestone M-07 implements **Cost Intelligence and Analytics** for the Cloud Cost Allocation Auditor. It delivers deterministic, explainable, and multi-tenant cost anomaly detection, advisory savings heuristics, recommendation lifecycle management, and executive comparison analytics across cloud spend telemetry.

In strict compliance with `docs/system-design.md` v2.0.0:
- **No external AI / Azure OpenAI dependencies** are introduced. All algorithms run deterministically using statistical standard deviations ($Z$-scores), rolling averages, coefficient of variation ($CV$), and tag heuristic matchers.
- **Strict Advisory Guardrails**: All recommendations enforce `is_advisory_only = TRUE`. Hardware performance metrics (CPU, RAM, disk I/O) are never assumed or claimed; recommendations explicitly require human application-owner operational validation.
- **Illustrative Scenarios vs. Defensible Savings**:
  - Unsupported and illustrative savings estimates are strictly excluded from defensible potential-savings KPI totals.
  - Hypothetical savings calculations (e.g., standard off-hours schedule, 25% commitment discount rate) are explicitly categorized as **illustrative scenario assumptions** and tracked separately.
  - Governance recommendations (e.g., tag hygiene) with $0.00 direct dollar savings remain distinguishable from financial savings.
- **Strict Multi-Tenant Isolation**: All queries enforce `organization_id` scoping at repository and database levels.
- **Audit Logging**: All recommendation lifecycle state transitions (`OPEN`, `REVIEWED`, `DISMISSED`, `IMPLEMENTED`) are immutably appended to `audit_logs`.

---

## 2. Core Heuristics and Mathematical Algorithms

### 2.1 Anomaly Spike Detection (`INTEL-01`)
- **Objective**: Detect unexpected statistical spending spikes for cloud services.
- **Baseline Window**: Trailing 14 calendar days of daily service spend ($N$ observations, where $N \ge 2$).
- **Mathematical Formulations (Sample Statistics with Bessel's Correction)**:
  $$\bar{x} = \frac{1}{N} \sum_{i=1}^{N} x_i$$
  $$s = \sqrt{\frac{1}{N - 1} \sum_{i=1}^{N} (x_i - \bar{x})^2}$$
  $$Z = \begin{cases} \frac{x_{\text{today}} - \bar{x}}{s} & \text{if } s > 0.0001 \\ 0.0 & \text{if } s \le 0.0001 \end{cases}$$
  $$\bar{x}_7 = \frac{1}{\min(N, 7)} \sum_{i=\max(1, N-6)}^{N} x_i$$
- **Degrees of Freedom**: $N - 1$, where $N$ is the number of historical daily observations in the trailing window.
- **Zero Standard Deviation & Numerical Safety**:
  - If spending is uniform across all historical observations ($s \le 0.0001$), the statistical condition $S_{\text{today}} > \bar{x}_{14} + (2.5 \times s)$ evaluates directly as $S_{\text{today}} > \bar{x}_{14}$. Zero variance cannot suppress a valid statistical spike when today's spend exceeds the historical baseline.
  - To prevent division by zero, the $Z$-score evaluates safely to $0.0$ when $s \le 0.0001$, guaranteeing that finite, JSON-safe numerical values are returned by the API and persisted in `rationale_json`.
  - Division by zero is strictly guarded against; $Z$-scores and percentage increases are sanitized to guarantee that `inf` or `NaN` values are never returned by the API or persisted in the database.
  - If fewer than 2 historical observations exist ($N < 2$), the service is skipped due to insufficient historical baseline.
- **Trigger Condition**:
  An anomaly is triggered if either condition is satisfied (**OR**):
  1. **Statistical Condition**: $S_{\text{today}} > \bar{x}_{14} + (2.5 \times s)$ (strictly greater than rolling 14-day mean plus 2.5 times sample standard deviation)
  2. **Seven-Day Condition**: $S_{\text{today}} > 1.50 \times \bar{x}_7$ (strictly greater than 150% of the 7-day rolling average)
- **Severity Classification**:
  - `CRITICAL`: Daily spend $> \$500.00$ or $Z \ge 3.5\sigma$ or percentage increase $\ge 100\%$.
  - `WARNING`: All other triggered anomalies.
- **Storage & Deduplication**:
  - Stored in the `alerts` table (`alert_type = 'ANOMALY_SPIKE'`, `budget_id = NULL` per `chk_alerts_budget`).
  - Deduplicated using deterministic idempotency key: `ANOMALY_SPIKE:{org_id}:{service_name}:{billing_date}` mapped to unique constraint `uq_alerts_idempotency`.

---

### 2.2 Non-Production Off-Hours Scheduling (`INTEL-02`)
- **Objective**: Identify non-production resources (tagged `Env` / `Environment` / `env` in `['dev', 'test', 'development', 'staging']`) incurring continuous 24/7 charges.
- **Defensible Potential Savings**:
  $$\text{Defensible Potential Savings} = \$0.00$$
  *Billing metadata alone does not establish that resources are idle or that all off-hours expenditure can be eliminated.* Workload batch jobs, CI/CD runners, or scheduled tests may run during off-hours.
- **Illustrative Scenario Assumption**:
  Under a hypothetical standard business schedule (Monday–Friday, 08:00–19:00 UTC, 55 business hours/week), 68 off-hours weekly (nights and weekends) out of 168 total hours could theoretically be curtailed under ideal shutdown conditions:
  $$\text{Illustrative Monthly Savings} = \text{Spend}_{\text{trailing\_30d}} \times \frac{68}{168} \approx 40.5\%$$
  *This figure is explicitly labeled as an illustrative hypothetical scenario assumption and is excluded from defensible potential-savings totals.*
- **Mandatory Caveat & Application-Owner Approval**:
  Application-owner operational scheduling analysis and formal approval are required prior to applying stop/start schedules.

---

### 2.3 Tag Hygiene and Unallocated Reduction (`INTEL-03`)
- **Objective**: Identify untagged cost drivers and unallocated spend pools lacking mandatory cost-allocation tags (`Project`, `Team`, `CostCenter`).
- **Savings Classification**:
  $$\text{Direct Financial Savings} = \$0.00 \quad (\text{GOVERNANCE\_VISIBILITY})$$
  Tagging does not directly reduce cloud provider billing invoices. It enables organizational cost visibility, chargeback attribution, and eliminates financial unallocated overhead.
- **Recommended Action**: Configure an automated priority allocation rule (`DIRECT` or `SHARED_SPLIT`) matching the untagged service.

---

### 2.4 Steady-State Commitment Discount Candidates (`INTEL-04`)
- **Objective**: Identify compute and database workloads (`EC2`, `Compute Engine`, `Virtual Machines`, `RDS`, `Cloud SQL`) exhibiting steady-state daily spend with low variance.
- **Mathematical Formulations**:
  $$\mu_{\text{daily}} = \frac{1}{M} \sum_{j=1}^{M} s_j, \quad s_{\text{daily}} = \sqrt{\frac{1}{M - 1} \sum_{j=1}^{M} (s_j - \mu_{\text{daily}})^2}$$
  $$CV = \frac{s_{\text{daily}}}{\mu_{\text{daily}}}$$
- **Candidate Filter**: Workloads active $\ge 10$ billing days within the trailing 30 days with $CV < 0.15$.
- **Defensible Potential Savings**:
  $$\text{Defensible Potential Savings} = \$0.00$$
  *Stable spend alone does not establish actual provider plan eligibility, term suitability, or hardware sizing.*
- **Illustrative Scenario Assumption**:
  Applying an assumed 25% 1-year commitment discount scenario yields:
  $$\text{Illustrative Monthly Savings} = \text{Spend}_{\text{monthly}} \times 0.25$$
  *This is an illustrative scenario assumption, not a verified provider discount, and is excluded from defensible potential-savings totals.*
- **Mandatory Caveat & Verification Requirements**:
  Actual commitment contract pricing, provider plan eligibility, term options (1-year vs. 3-year), payment terms (All Upfront, Partial Upfront, No Upfront), and hardware utilization telemetry (CPU/memory headroom) must be evaluated before calculating defensible savings.

---

## 3. Savings Summary Integrity & Categorization

The savings summary API (`GET /api/v1/intelligence/savings-summary`) strictly separates verified, illustrative, and realized savings:

| Metric | Field | Description | Inclusion in Potential Savings |
| :--- | :--- | :--- | :--- |
| **Defensible Potential Savings** | `total_potential_monthly_savings` | Sum of verified, defensible savings from actionable recommendations (`OPEN`, `REVIEWED`). Excludes unsupported illustrative estimates. | **Included** |
| **Illustrative Scenario Savings** | `total_illustrative_monthly_savings` | Sum of hypothetical scenario assumptions (40.5% off-hours schedule, 25% commitment discount). Clearly distinguished from verified savings. | **Excluded** |
| **Realized Monthly Savings** | `total_realized_monthly_savings` | Sum of savings from successfully implemented recommendations (`IMPLEMENTED`). Never confused with potential savings. | **Excluded** |
| **Governance Visibility** | `INTEL-03` | Tag hygiene and allocation recommendations. Direct savings are \$0.00; categorized as governance opportunities. | **\$0.00** |

---

## 4. Recommendation Lifecycle State Machine

Recommendations transition through an audited four-state lifecycle:

```
        ┌───────────────┐
        │     OPEN      │
        └───────┬───────┘
                │
        ┌───────┴───────┐
        │               │
        ▼               ▼
┌───────────────┐ ┌───────────────┐
│   REVIEWED    │ │   DISMISSED   │◄────────┐
└───────┬───────┘ └───────────────┘         │
        │                                   │
        ▼                                   │
┌───────────────┐                           │
│  IMPLEMENTED  │                           │
└───────────────┘                           │
        │                                   │
        └───────────────────────────────────┘
```

1. **`OPEN`**: Initial state generated by intelligence analysis.
2. **`REVIEWED`**: Acknowledged and validated by FinOps Manager or System Admin.
3. **`DISMISSED`**: Rejected with required operational/business reason stored in audit logs.
4. **`IMPLEMENTED`**: Applied with execution ticket/policy reference notes.

All state transitions append an immutable entry to `audit_logs` (`action = 'UPDATE_RECOMMENDATION_STATUS'`, `resource_type = 'COST_RECOMMENDATION'`).

---

## 5. API Endpoints Reference

| # | HTTP Method | Path | RBAC Access | Description |
|---|-------------|------|-------------|-------------|
| 36 | `GET` | `/api/v1/intelligence/anomalies` | VIEWER+ | List anomaly alerts with statistical metrics & filters |
| 37 | `GET` | `/api/v1/intelligence/recommendations` | VIEWER+ | List advisory savings recommendations with filters |
| 38 | `POST` | `/api/v1/intelligence/analyze` | FINOPS+ | Trigger on-demand deterministic INTEL-01 to 04 analysis |
| - | `PATCH` | `/api/v1/intelligence/anomalies/{id}/acknowledge` | FINOPS+ | Acknowledge active anomaly spike |
| - | `PATCH` | `/api/v1/intelligence/recommendations/{id}/status` | FINOPS+ | Transition recommendation lifecycle state |
| - | `GET` | `/api/v1/intelligence/comparison` | VIEWER+ | Trailing period-over-period spend variance comparison |
| - | `GET` | `/api/v1/intelligence/contributors` | VIEWER+ | Top services driving cost growth |
| - | `GET` | `/api/v1/intelligence/savings-summary` | VIEWER+ | Potential, illustrative, and realized savings rollups |
| 39 | `GET` | `/api/v1/analytics/summary` | VIEWER+ | Executive KPI summary |
| 40 | `GET` | `/api/v1/analytics/trends` | VIEWER+ | Monthly time-series spending trends |
| 41 | `GET` | `/api/v1/analytics/breakdown` | VIEWER+ | Categorical spending breakdown by service/team/project |
