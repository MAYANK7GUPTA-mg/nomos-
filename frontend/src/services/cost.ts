/**
 * Cost tracking and ingestion API services.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 */

import {
  CloudAccount,
  CostFilterParams,
  CostRecordsPaginatedResponse,
  CostSummary,
  CsvIngestResponse,
  DeleteIngestionBatchResponse,
  IngestionBatch,
  IngestionRowError,
  MonthlySpendingTrendItem,
  SpendingBreakdownItem,
} from "../types/cost";
import { request } from "./api";

export async function getCostSummary(params?: {
  startDate?: string;
  endDate?: string;
}): Promise<CostSummary> {
  const query = new URLSearchParams();
  if (params?.startDate) query.set("start_date", params.startDate);
  if (params?.endDate) query.set("end_date", params.endDate);
  const qStr = query.toString();
  return request<CostSummary>(`/costs/summary${qStr ? `?${qStr}` : ""}`);
}

export async function getMonthlyTrends(params?: {
  startDate?: string;
  endDate?: string;
}): Promise<MonthlySpendingTrendItem[]> {
  const query = new URLSearchParams();
  if (params?.startDate) query.set("start_date", params.startDate);
  if (params?.endDate) query.set("end_date", params.endDate);
  const qStr = query.toString();
  return request<MonthlySpendingTrendItem[]>(`/costs/trends/monthly${qStr ? `?${qStr}` : ""}`);
}

export async function getServiceBreakdown(params?: {
  startDate?: string;
  endDate?: string;
  limit?: number;
}): Promise<SpendingBreakdownItem[]> {
  const query = new URLSearchParams();
  if (params?.startDate) query.set("start_date", params.startDate);
  if (params?.endDate) query.set("end_date", params.endDate);
  if (params?.limit) query.set("limit", String(params.limit));
  const qStr = query.toString();
  return request<SpendingBreakdownItem[]>(`/costs/breakdown/service${qStr ? `?${qStr}` : ""}`);
}

export async function getTeamBreakdown(params?: {
  startDate?: string;
  endDate?: string;
}): Promise<SpendingBreakdownItem[]> {
  const query = new URLSearchParams();
  if (params?.startDate) query.set("start_date", params.startDate);
  if (params?.endDate) query.set("end_date", params.endDate);
  const qStr = query.toString();
  return request<SpendingBreakdownItem[]>(`/costs/breakdown/team${qStr ? `?${qStr}` : ""}`);
}

export async function getProjectBreakdown(params?: {
  startDate?: string;
  endDate?: string;
}): Promise<SpendingBreakdownItem[]> {
  const query = new URLSearchParams();
  if (params?.startDate) query.set("start_date", params.startDate);
  if (params?.endDate) query.set("end_date", params.endDate);
  const qStr = query.toString();
  return request<SpendingBreakdownItem[]>(`/costs/breakdown/project${qStr ? `?${qStr}` : ""}`);
}

export async function getCostRecords(
  params: CostFilterParams = {}
): Promise<CostRecordsPaginatedResponse> {
  const query = new URLSearchParams();
  if (params.startDate) query.set("start_date", params.startDate);
  if (params.endDate) query.set("end_date", params.endDate);
  if (params.cloudAccountId) query.set("cloud_account_id", params.cloudAccountId);
  if (params.serviceName) query.set("service_name", params.serviceName);
  if (params.resourceId) query.set("resource_id", params.resourceId);
  if (params.teamId) query.set("team_id", params.teamId);
  if (params.projectId) query.set("project_id", params.projectId);
  if (params.search) query.set("search", params.search);
  if (params.page) query.set("page", String(params.page));
  if (params.pageSize) query.set("page_size", String(params.pageSize));
  if (params.sortBy) query.set("sort_by", params.sortBy);
  if (params.sortOrder) query.set("sort_order", params.sortOrder);
  const qStr = query.toString();
  return request<CostRecordsPaginatedResponse>(`/costs${qStr ? `?${qStr}` : ""}`);
}

export async function getCloudAccounts(includeInactive = false): Promise<CloudAccount[]> {
  const qs = includeInactive ? "?include_inactive=true" : "";
  return request<CloudAccount[]>(`/costs/cloud-accounts${qs}`);
}

export async function createCloudAccount(payload: {
  provider: "AWS" | "AZURE";
  connection_mode: "CSV_ONLY" | "SYNTHETIC";
  account_name: string;
  account_identifier: string;
}): Promise<CloudAccount> {
  return request<CloudAccount>("/costs/cloud-accounts", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function getIngestionBatches(limit = 20): Promise<IngestionBatch[]> {
  return request<IngestionBatch[]>(`/costs/ingest/batches?limit=${limit}`);
}

export async function getBatchRowErrors(
  batchId: string,
  limit = 200
): Promise<IngestionRowError[]> {
  return request<IngestionRowError[]>(`/costs/ingest/batches/${batchId}/errors?limit=${limit}`);
}

export async function uploadCostCsv(
  file: File,
  cloudAccountId?: string
): Promise<CsvIngestResponse> {
  const formData = new FormData();
  formData.append("file", file);
  if (cloudAccountId) {
    formData.append("cloud_account_id", cloudAccountId);
  }
  return request<CsvIngestResponse>("/costs/ingest/csv", {
    method: "POST",
    body: formData,
  });
}

export async function deleteIngestionBatch(
  batchId: string
): Promise<DeleteIngestionBatchResponse> {
  return request<DeleteIngestionBatchResponse>(`/costs/ingest/batches/${batchId}`, {
    method: "DELETE",
  });
}
