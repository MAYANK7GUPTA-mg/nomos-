/**
 * TypeScript types for cost management, CSV ingestion, and analytics.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 */

export interface CloudAccount {
  id: string;
  organization_id: string;
  provider: "AWS" | "AZURE" | string;
  connection_mode: string;
  account_name: string;
  account_identifier: string;
  is_active: boolean;
  created_at: string;
}

export interface IngestionRowError {
  id: number;
  row_number: number;
  raw_snippet?: string | null;
  error_message: string;
  created_at: string;
}

export interface IngestionBatch {
  id: string;
  organization_id: string;
  cloud_account_id?: string | null;
  source_type: string;
  dedup_confidence: string;
  restatement_mode: string;
  file_name?: string | null;
  status: "PENDING" | "PROCESSING" | "COMPLETED" | "FAILED" | string;
  total_rows: number;
  ingested_rows: number;
  revised_rows: number;
  duplicate_rows: number;
  conflict_skipped_rows: number;
  unallocated_rows: number;
  error_message?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  created_at: string;
}

export interface CostRecord {
  id: number;
  organization_id: string;
  cloud_account_id: string;
  billing_date: string;
  provider_line_item_id?: string | null;
  service_name: string;
  resource_id: string;
  resource_name?: string | null;
  region: string;
  sku_id?: string | null;
  meter_name?: string | null;
  usage_type?: string | null;
  charge_type?: string | null;
  pricing_unit?: string | null;
  usage_quantity: string | number;
  original_cost_amount: string | number;
  original_currency: string;
  converted_cost_amount: string | number;
  converted_currency: string;
  exchange_rate: string | number;
  tags_json?: Record<string, string> | null;
  created_at: string;
}

export interface CostRecordsPaginatedResponse {
  items: CostRecord[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CostSummary {
  total_expenditure: string | number;
  current_month_expenditure: string | number;
  previous_month_expenditure: string | number;
  mom_percentage_change: number | null;
  total_cost_records: number;
  active_cloud_accounts: number;
  total_ingestion_batches: number;
  currency: string;
}

export interface MonthlySpendingTrendItem {
  billing_month: string;
  total_spend: string | number;
  currency: string;
}

export interface SpendingBreakdownItem {
  key: string;
  label: string;
  spend: string | number;
  percentage: number;
  currency: string;
  secondary_label?: string | null;
}

export interface CsvIngestResponse {
  batch_id: string;
  status: string;
  total_rows: number;
  ingested_rows: number;
  duplicate_rows: number;
  error_rows: number;
  message: string;
  errors: IngestionRowError[];
}

export interface DeleteIngestionBatchResponse {
  batch_id: string;
  file_name?: string | null;
  deleted_cost_records: number;
  message: string;
}

export interface CostFilterParams {
  startDate?: string;
  endDate?: string;
  cloudAccountId?: string;
  serviceName?: string;
  resourceId?: string;
  teamId?: string;
  projectId?: string;
  search?: string;
  page?: number;
  pageSize?: number;
  sortBy?: string;
  sortOrder?: "asc" | "desc";
}
