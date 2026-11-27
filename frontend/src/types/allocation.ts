/**
 * TypeScript types for Cost Allocation rules, targets, executions, and residuals.
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.2, §12.2, §14.5, §16 #24–28).
 */

export interface AllocationRuleTarget {
  id: string;
  project_id: string;
  project_name?: string | null;
  allocation_percentage: number | string;
}

export interface AllocationRuleTargetCreate {
  project_id: string;
  allocation_percentage: number;
}

export interface AllocationRule {
  id: string;
  organization_id: string;
  priority: number;
  rule_name: string;
  rule_type: "DIRECT" | "SHARED_SPLIT";
  match_provider?: "AWS" | "AZURE" | "ALL" | null;
  match_cloud_account_id?: string | null;
  match_tag_key?: string | null;
  match_tag_value?: string | null;
  match_service_pattern?: string | null;
  match_resource_pattern?: string | null;
  is_active: boolean;
  created_at: string;
  targets: AllocationRuleTarget[];
}

export interface CreateAllocationRulePayload {
  rule_name: string;
  priority: number;
  rule_type: "DIRECT" | "SHARED_SPLIT";
  match_provider?: string | null;
  match_cloud_account_id?: string | null;
  match_tag_key?: string | null;
  match_tag_value?: string | null;
  match_service_pattern?: string | null;
  match_resource_pattern?: string | null;
  is_active?: boolean;
  targets: AllocationRuleTargetCreate[];
}

export interface UpdateAllocationRulePayload {
  rule_name?: string;
  priority?: number;
  rule_type?: "DIRECT" | "SHARED_SPLIT";
  match_provider?: string | null;
  match_cloud_account_id?: string | null;
  match_tag_key?: string | null;
  match_tag_value?: string | null;
  match_service_pattern?: string | null;
  match_resource_pattern?: string | null;
  is_active?: boolean;
  targets?: AllocationRuleTargetCreate[];
}

export interface ApplyAllocationsPayload {
  start_date?: string | null;
  end_date?: string | null;
}

export interface ApplyAllocationsResponse {
  status: string;
  allocated_count: number;
  remaining_unallocated: number;
  total_processed: number;
  direct_tag_matched_count: number;
  rule_matched_count: number;
}

export interface ManualSplitItem {
  project_id: string;
  allocation_percentage: number;
}

export interface ManualSplitPayload {
  splits: ManualSplitItem[];
}

export interface CostAllocation {
  id: number;
  organization_id: string;
  cost_record_id: number;
  project_id: string;
  project_name?: string | null;
  team_name?: string | null;
  allocation_rule_id?: string | null;
  allocation_percentage: number | string;
  allocated_converted_amount: number | string;
  allocation_method: "TAG_DIRECT" | "RULE_DIRECT" | "RULE_SHARED_SPLIT" | "MANUAL" | string;
  created_at: string;
}

export interface UnallocatedCostRecord {
  cost_record_id: number;
  billing_date: string;
  service_name: string;
  resource_id: string;
  resource_name?: string | null;
  original_cost_amount: number | string;
  original_currency: string;
  converted_cost_amount: number | string;
  converted_currency: string;
  allocated_amount: number | string;
  residual_amount: number | string;
  tags_json?: Record<string, string> | null;
}

export interface AllocationBreakdownItem {
  id: string;
  name: string;
  allocated_amount: number | string;
  percentage_of_total: number | string;
}

export interface AllocationSummary {
  total_cost_records: number;
  allocated_cost_records: number;
  unallocated_cost_records: number;
  total_converted_amount: number | string;
  total_allocated_amount: number | string;
  total_unallocated_amount: number | string;
  allocation_percentage: number | string;
  currency: string;
  by_team: AllocationBreakdownItem[];
  by_project: AllocationBreakdownItem[];
}
