# M-06 Cost Allocation and Budget Management Specification

**Version:** 1.0.0  
**Status:** Approved & Implemented  
**Authoritative Reference:** `docs/system-design.md` v2.0.0 (§5.2, §5.3, §10.2, §10.3, §12.2, §12.4, §14.3, §14.4, §14.5, §16 #12–16, #24–35)

---

## 1. Architectural Overview

The Cost Allocation Engine and Budget Management System form the core governance and FinOps operational layer of the Cloud Cost Allocation Auditor. The architecture delivers:

1. **Deterministic, Penny-Exact Cost Allocation**: Multi-cloud cost line items are mapped to projects and teams through tag direct matching, priority-ordered regex rules, and manual split workflows without floating-point drift.
2. **Multi-Scope Spend & Budget Governance**: Monthly expenditure targets are established across `ORGANIZATION`, `TEAM`, and `PROJECT` scopes, with automated spend tracking and warning/critical threshold alerts.
3. **Database-Level Integrity**: All financial invariants, sum validations, and tenant isolations are guarded by PostgreSQL 16 schema constraints, triggers, and the stored procedure `proc_evaluate_budgets(p_org_id UUID)`.

```
                  ┌──────────────────────────────────────────────┐
                  │          Raw Ingested Cost Records           │
                  │             (cost_records table)             │
                  └──────────────────────┬───────────────────────┘
                                         │
                        [Stage 1: Tag-Direct Matching]
                        Tags contain "Project" or "project"
                                         │
                     ┌───────────────────┴───────────────────┐
                     │ Matched                               │ Unmatched
                     ▼                                       ▼
        ┌─────────────────────────┐             [Stage 2: Priority Rules]
        │ Direct Cost Allocation  │             Ordered by priority ASC
        │ (method: 'TAG_DIRECT')  │             Matches tag key/val & service
        └─────────────────────────┘                          │
                                             ┌───────────────┴───────────────┐
                                             │ Matched                       │ Unmatched
                                             ▼                               ▼
                                ┌─────────────────────────┐     ┌─────────────────────────┐
                                │ DIRECT (100% to 1 proj) │     │  Unallocated Residual   │
                                │ SHARED_SPLIT (L-R math) │     │ (unallocated = balance) │
                                └─────────────────────────┘     └────────────┬────────────┘
                                                                             │
                                                                 [Stage 3: Manual Split]
                                                                 PUT /costs/{id}/allocations
                                                                             │
                                                                             ▼
                                                                ┌─────────────────────────┐
                                                                │   Manual Cost Split     │
                                                                │    (method: 'MANUAL')   │
                                                                └─────────────────────────┘
```

---

## 2. Cost Allocation Engine Specification

### 2.1 Allocation Methods
The engine supports four deterministic allocation methods recorded in `cost_allocations.allocation_method`:
1. `TAG_DIRECT`: Automatic 100% allocation when a cost record possesses a tag matching a project name or project code (`tags_json->>'Project'` or `tags_json->>'project'`).
2. `RULE_DIRECT`: Evaluated via priority rules where `rule_type = 'DIRECT'`. Requires exactly 1 target project with 100.00% split.
3. `RULE_SHARED_SPLIT`: Evaluated via priority rules where `rule_type = 'SHARED_SPLIT'`. Splits the line item across multiple target projects summing to $\le 100.00\%$. Unassigned percentage remains unallocated residual.
4. `MANUAL`: Explicit user-driven split submitted via `PUT /api/v1/costs/{cost_record_id}/allocations`.

### 2.2 Priority Rule Evaluation Order
Rules are evaluated per organization strictly ordered by:
```sql
SELECT * FROM allocation_rules
WHERE organization_id = :org_id AND is_active = TRUE
ORDER BY priority ASC, created_at ASC;
```
For each unallocated cost record:
- If `match_tag_key` is defined: `tags_json` must contain the key, and its value must match `match_tag_value_pattern` (regex).
- If `match_service_pattern` is defined: `cost_records.service_name` must match the regex pattern.
- If both conditions are satisfied, the rule applies, targets are processed, and evaluation stops for that line item.

### 2.3 Largest-Remainder (Hamilton-Hare) Split Algorithm
To prevent financial rounding errors when splitting decimal currency amounts across percentages, the engine implements sign-aware largest-remainder rounding at 4 decimal places matching PostgreSQL's `ROUND(..., 4)`:

1. Let $A$ be the parent `converted_cost_amount` (positive, negative credit, or zero).
2. For each target $i$ with percentage $P_i$:
   $$\text{exact}_i = \text{ROUND}\left(A \times \frac{P_i}{100.0}, 6\right)$$
   $$\text{base}_i = \operatorname{TRUNC}\left(\text{exact}_i, 4\right)$$
   $$\text{remainder}_i = \left|\text{exact}_i - \text{base}_i\right|$$
3. Compute total expected split:
   $$\text{total\_expected} = \text{ROUND}\left(A \times \frac{\sum P_i}{100.0}, 4\right)$$
4. Compute discrepancy in minor units ($0.0001$):
   $$\text{diff} = \text{total\_expected} - \sum \text{base}_i$$
   $$N_{\text{cents}} = \operatorname{ROUND}\left(\frac{|\text{diff}|}{0.0001}, 0\right)$$
5. Sort targets by remainder descending. For equal remainders, preserve target index order.
6. Distribute $\operatorname{sgn}(A) \times 0.0001$ to the top $N_{\text{cents}}$ targets:
   $$\text{allocated}_i = \text{base}_i + \operatorname{sgn}(\text{diff}) \times 0.0001$$
7. **Invariant Guarantee**:
   $$\sum_{i} \text{allocated}_i = \text{total\_expected}$$
   Every allocated amount carries the exact sign of $A$. This satisfies database trigger `trg_validate_cost_allocations_sum`.

### 2.4 Unallocated Residual Calculation
A cost record is unallocated or partially allocated if:
$$\text{allocated\_total} = \sum \text{allocated\_amount}$$
$$\text{unallocated\_balance} = \text{converted\_cost\_amount} - \text{allocated\_total}$$
- A cost record with no allocations has $\text{unallocated\_balance} = \text{converted\_cost\_amount}$.
- A cost record with $\text{unallocated\_balance} = 0.0000$ is fully allocated.
- Query endpoint `GET /api/v1/costs/unallocated` filters line items where unallocated balance $\ne 0.0000$.

---

## 3. Budget Management System Specification

### 3.1 Budget Hierarchy & Scope Invariants
Budgets are defined per calendar month within an organization across three mutually exclusive scopes enforced by database constraint `chk_budgets_scope` and trigger `trg_validate_budgets_scope`:

| Scope | `team_id` | `project_id` | Description |
| :--- | :--- | :--- | :--- |
| `ORGANIZATION` | `NULL` | `NULL` | Organization-wide cloud spend ceiling |
| `TEAM` | `NOT NULL` | `NULL` | Team-level department cost center limit |
| `PROJECT` | `NULL` | `NOT NULL` | Dedicated project cost envelope |

### 3.2 Period-Based Live Spend Aggregation
Spend is calculated in UTC calendar month bounds `[YYYY-MM-01 00:00:00Z, YYYY-MM-last 23:59:59.999999Z]`:

- **ORGANIZATION Scope**:
  Sum of all `converted_cost_amount` for cost records in the organization within the month:
  $$\text{Spend}_{\text{org}} = \sum \text{cost\_records.converted\_cost\_amount}$$
- **PROJECT Scope**:
  Sum of all `allocated_amount` in `cost_allocations` linked to the target project within the month:
  $$\text{Spend}_{\text{project}} = \sum \text{cost\_allocations.allocated\_amount}$$
- **TEAM Scope**:
  Sum of all `allocated_amount` for projects belonging to the team (`projects.team_id = :team_id`), plus unallocated cost records directly assigned to the team via cloud account ownership or tagging:
  $$\text{Spend}_{\text{team}} = \sum_{\text{proj} \in \text{team}} \text{Spend}_{\text{project}} + \text{UnallocatedTeamSpend}$$

### 3.3 Spend Utilization & Threshold Metrics
For budget amount $B > 0$ and current spend $S$:
$$\text{utilization\_pct} = \text{ROUND}\left(\frac{S}{B} \times 100.0, 2\right)$$
- **Warning Alert Condition**: $\text{utilization\_pct} \ge \text{threshold\_pct}$ and $\text{utilization\_pct} < 100.00\%$ (`severity = 'WARNING'`).
- **Critical Breach Condition**: $\text{utilization\_pct} \ge 100.00\%$ (`severity = 'CRITICAL'`).

### 3.4 Stored Procedure `proc_evaluate_budgets`
Evaluation of all active budgets in an organization is executed via:
```sql
CALL proc_evaluate_budgets(p_org_id UUID);
```
**Execution Lifecycle**:
1. Iterates over all active budgets for `p_org_id`.
2. Computes UTC calendar month spend across `ORGANIZATION`, `TEAM`, and `PROJECT` scopes.
3. Generates an `alerts` record if $\text{utilization\_pct} \ge \text{threshold\_pct}$.
4. **Deduplication Mechanism**: To prevent duplicate alerts, the procedure checks if an unacknowledged alert of the same `alert_type` and `severity` already exists for the budget within the current calendar month. If an alert already exists, duplicate insertion is suppressed.

---

## 4. API Reference

### Allocations (`/api/v1/allocations` & `/api/v1/costs`)
- `GET /api/v1/allocations/rules` (Endpoint #25): List priority rules and target splits.
- `POST /api/v1/allocations/rules` (Endpoint #26): Create priority rule and target distributions.
- `PATCH /api/v1/allocations/rules/{id}` (Endpoint #27): Update rule priority, patterns, or target percentages.
- `DELETE /api/v1/allocations/rules/{id}`: Delete an allocation rule.
- `POST /api/v1/allocations/apply` (Endpoint #28): Run automated allocation engine over unallocated cost records.
- `GET /api/v1/allocations/summary`: Retrieve organization allocation rate %, allocated vs unallocated totals.
- `GET /api/v1/costs/unallocated` (Endpoint #24): Query unallocated cost records with pagination.
- `PUT /api/v1/costs/{cost_record_id}/allocations`: Manually split a billing line item across projects.

### Budgets & Alerts (`/api/v1/budgets` & `/api/v1/alerts`)
- `GET /api/v1/budgets` (Endpoint #29): List budgets with calculated live spend and utilization %.
- `POST /api/v1/budgets` (Endpoint #30): Create new monthly budget.
- `PATCH /api/v1/budgets/{id}` (Endpoint #31): Update budget amount or threshold (increments `revision`).
- `DELETE /api/v1/budgets/{id}` (Endpoint #32): Soft or hard delete budget.
- `POST /api/v1/budgets/evaluate`: Invoke stored procedure `proc_evaluate_budgets`.
- `GET /api/v1/alerts` (Endpoint #33): List alerts with filter by acknowledged status and severity.
- `GET /api/v1/alerts/unread-count`: Retrieve badge count of unacknowledged alerts.
- `PATCH /api/v1/alerts/{id}/acknowledge` (Endpoint #35): Acknowledge an alert with timestamp and user ID.

---

## 5. Database Schema & Integrity Triggers

### 5.1 Trigger: `trg_validate_rule_targets_sum`
Enforces split constraints on `allocation_rule_targets`:
- For `DIRECT` rules: Exactly 1 target record with `split_percentage = 100.00`.
- For `SHARED_SPLIT` rules: At least 1 target record with `sum(split_percentage) <= 100.00`.

### 5.2 Trigger: `trg_validate_cost_allocations_sum`
Guarantees financial precision on `cost_allocations`:
- $\sum \text{allocated\_amount} = \text{ROUND}(\text{parent.converted\_cost\_amount} \times \frac{\sum \text{split\_percentage}}{100.0}, 4)$.
- For positive costs, all $\text{allocated\_amount} \ge 0$.
- For credits (negative costs), all $\text{allocated\_amount} \le 0$.

### 5.3 Trigger: `trg_validate_budgets_scope`
Validates that `scope` strictly matches foreign key population:
- `ORGANIZATION` requires `team_id IS NULL` and `project_id IS NULL`.
- `TEAM` requires `team_id IS NOT NULL` and `project_id IS NULL`.
- `PROJECT` requires `team_id IS NULL` and `project_id IS NOT NULL`.
