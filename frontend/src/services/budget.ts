/**
 * Frontend API client for Budgets, evaluation stored procedure, and Alert Center.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #29–35).
 */

import { api } from "./api";
import type {
  Alert,
  AlertUnreadCount,
  Budget,
  CreateBudgetPayload,
  EvaluateBudgetsResponse,
  UpdateBudgetPayload,
} from "../types/budget";

export const budgetService = {
  /**
   * List monthly budgets with live spend metrics.
   */
  async listBudgets(scope?: string, isActive?: boolean): Promise<Budget[]> {
    const params = new URLSearchParams();
    if (scope) params.append("scope", scope);
    if (isActive !== undefined) params.append("is_active", String(isActive));

    const response = await api.get<Budget[]>(`/budgets?${params.toString()}`);
    return response.data;
  },

  /**
   * Create new monthly budget.
   */
  async createBudget(payload: CreateBudgetPayload): Promise<Budget> {
    const response = await api.post<Budget>("/budgets", payload);
    return response.data;
  },

  /**
   * Update budget amount or threshold (increments revision).
   */
  async updateBudget(budgetId: string, payload: UpdateBudgetPayload): Promise<Budget> {
    const response = await api.patch<Budget>(`/budgets/${budgetId}`, payload);
    return response.data;
  },

  /**
   * Delete budget.
   */
  async deleteBudget(budgetId: string): Promise<void> {
    await api.delete(`/budgets/${budgetId}`);
  },

  /**
   * Invoke stored procedure proc_evaluate_budgets.
   */
  async evaluateBudgets(): Promise<EvaluateBudgetsResponse> {
    const response = await api.post<EvaluateBudgetsResponse>("/budgets/evaluate", {});
    return response.data;
  },

  /**
   * List threshold breach and anomaly alerts.
   */
  async listAlerts(filters: {
    is_acknowledged?: boolean;
    severity?: string;
    scope?: string;
    page?: number;
    page_size?: number;
  } = {}): Promise<{ items: Alert[]; total: number; page: number; page_size: number }> {
    const params = new URLSearchParams();
    if (filters.is_acknowledged !== undefined) {
      params.append("is_acknowledged", String(filters.is_acknowledged));
    }
    if (filters.severity) params.append("severity", filters.severity);
    if (filters.scope) params.append("scope", filters.scope);
    if (filters.page) params.append("page", String(filters.page));
    if (filters.page_size) params.append("page_size", String(filters.page_size));

    const response = await api.get<{
      items: Alert[];
      total: number;
      page: number;
      page_size: number;
    }>(`/alerts?${params.toString()}`);
    return response.data;
  },

  /**
   * Fetch unread/unacknowledged alert count for badges.
   */
  async getUnreadCount(): Promise<AlertUnreadCount> {
    const response = await api.get<AlertUnreadCount>("/alerts/unread-count");
    return response.data;
  },

  /**
   * Acknowledge alert.
   */
  async acknowledgeAlert(alertId: string): Promise<Alert> {
    const response = await api.patch<Alert>(`/alerts/${alertId}/acknowledge`, {});
    return response.data;
  },
};
