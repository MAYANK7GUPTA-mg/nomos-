/**
 * Frontend API client for Cost Allocation rules, execution, and residuals.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #24–28).
 */

import { api } from "./api";
import type {
  AllocationRule,
  AllocationSummary,
  ApplyAllocationsPayload,
  ApplyAllocationsResponse,
  CostAllocation,
  CreateAllocationRulePayload,
  ManualSplitPayload,
  UnallocatedCostRecord,
  UpdateAllocationRulePayload,
} from "../types/allocation";

export const allocationService = {
  /**
   * List priority allocation rules.
   */
  async listRules(isActive?: boolean): Promise<AllocationRule[]> {
    const params = new URLSearchParams();
    if (isActive !== undefined) {
      params.append("is_active", String(isActive));
    }
    const response = await api.get<AllocationRule[]>(`/allocations/rules?${params.toString()}`);
    return response.data;
  },

  /**
   * Create new priority rule and targets.
   */
  async createRule(payload: CreateAllocationRulePayload): Promise<AllocationRule> {
    const response = await api.post<AllocationRule>("/allocations/rules", payload);
    return response.data;
  },

  /**
   * Update priority rule or target splits.
   */
  async updateRule(ruleId: string, payload: UpdateAllocationRulePayload): Promise<AllocationRule> {
    const response = await api.patch<AllocationRule>(`/allocations/rules/${ruleId}`, payload);
    return response.data;
  },

  /**
   * Delete allocation rule.
   */
  async deleteRule(ruleId: string): Promise<void> {
    await api.delete(`/allocations/rules/${ruleId}`);
  },

  /**
   * Execute automated allocation engine.
   */
  async applyAllocations(payload: ApplyAllocationsPayload = {}): Promise<ApplyAllocationsResponse> {
    const response = await api.post<ApplyAllocationsResponse>("/allocations/apply", payload);
    return response.data;
  },

  /**
   * Retrieve unallocated billing lines.
   */
  async getUnallocatedCosts(
    page = 1,
    pageSize = 20,
    startDate?: string,
    endDate?: string
  ): Promise<{ items: UnallocatedCostRecord[]; total: number; page: number; page_size: number }> {
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(pageSize),
    });
    if (startDate) params.append("start_date", startDate);
    if (endDate) params.append("end_date", endDate);

    const response = await api.get<{
      items: UnallocatedCostRecord[];
      total: number;
      page: number;
      page_size: number;
    }>(`/costs/unallocated?${params.toString()}`);
    return response.data;
  },

  /**
   * Manually split a billing line item across projects.
   */
  async manualSplit(costRecordId: number, splits: ManualSplitPayload): Promise<CostAllocation[]> {
    const response = await api.put<CostAllocation[]>(`/costs/${costRecordId}/allocations`, splits);
    return response.data;
  },

  /**
   * Fetch allocation reconciliation summary.
   */
  async getAllocationSummary(): Promise<AllocationSummary> {
    const response = await api.get<AllocationSummary>("/allocations/summary");
    return response.data;
  },

  /**
   * List individual cost allocations.
   */
  async listAllocations(filters: {
    team_id?: string;
    project_id?: string;
    start_date?: string;
    end_date?: string;
    page?: number;
    page_size?: number;
  } = {}): Promise<{ items: CostAllocation[]; total: number; page: number; page_size: number }> {
    const params = new URLSearchParams();
    if (filters.team_id) params.append("team_id", filters.team_id);
    if (filters.project_id) params.append("project_id", filters.project_id);
    if (filters.start_date) params.append("start_date", filters.start_date);
    if (filters.end_date) params.append("end_date", filters.end_date);
    if (filters.page) params.append("page", String(filters.page));
    if (filters.page_size) params.append("page_size", String(filters.page_size));

    const response = await api.get<{
      items: CostAllocation[];
      total: number;
      page: number;
      page_size: number;
    }>(`/allocations?${params.toString()}`);
    return response.data;
  },
};
