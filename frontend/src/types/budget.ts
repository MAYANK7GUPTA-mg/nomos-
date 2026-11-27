/**
 * TypeScript types for Budgets, stored procedure evaluations, and Alert Center.
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.3, §12.4, §14.3, §16 #29–35).
 */

export interface Budget {
  id: string;
  organization_id: string;
  scope: "ORGANIZATION" | "TEAM" | "PROJECT";
  team_id?: string | null;
  team_name?: string | null;
  project_id?: string | null;
  project_name?: string | null;
  name: string;
  amount: number | string;
  period: "MONTHLY";
  alert_threshold_percent: number;
  revision: number;
  is_active: boolean;
  created_at: string;
  current_spend: number | string;
  remaining_amount: number | string;
  utilization_percent: number | string;
  status: "OK" | "WARNING" | "CRITICAL";
  currency: string;
}

export interface CreateBudgetPayload {
  name: string;
  scope: "ORGANIZATION" | "TEAM" | "PROJECT";
  team_id?: string | null;
  project_id?: string | null;
  amount: number;
  period?: "MONTHLY";
  alert_threshold_percent?: number;
}

export interface UpdateBudgetPayload {
  name?: string;
  amount?: number;
  alert_threshold_percent?: number;
  is_active?: boolean;
}

export interface EvaluateBudgetsResponse {
  status: string;
  message: string;
  budgets_evaluated: number;
  alerts_generated: number;
}

export interface Alert {
  id: string;
  organization_id: string;
  scope: "ORGANIZATION" | "TEAM" | "PROJECT";
  budget_id?: string | null;
  budget_name?: string | null;
  team_id?: string | null;
  team_name?: string | null;
  project_id?: string | null;
  project_name?: string | null;
  period_start_date: string;
  severity: "INFO" | "WARNING" | "CRITICAL";
  alert_type: "BUDGET_THRESHOLD" | "ANOMALY_SPIKE" | "IDLE_RESOURCE" | "TAG_HYGIENE" | string;
  threshold_percent_triggered?: number | null;
  idempotency_key?: string | null;
  title: string;
  message: string;
  rationale_json?: Record<string, unknown> | null;
  is_acknowledged: boolean;
  acknowledged_by?: string | null;
  acknowledged_by_name?: string | null;
  created_at: string;
}

export interface AlertUnreadCount {
  unread_count: number;
}
