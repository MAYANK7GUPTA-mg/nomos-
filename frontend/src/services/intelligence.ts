/**
 * API service for Cost Intelligence & Analytics (M-07).
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §16 #36–41).
 */

import { api } from './api';
import type {
  AnomalyAlert,
  CostRecommendation,
  AnalyzeIntelligenceResponse,
  UpdateRecommendationStatusRequest,
  HistoricalComparisonItem,
  CostGrowthContributorItem,
  SavingsSummaryResponse,
  AnalyticsSummaryResponse,
  AnalyticsTrendsResponse,
  AnalyticsBreakdownResponse,
} from '../types/intelligence';

const toFiniteNumber = (val: unknown): number => {
  const num = Number(val ?? 0);
  return Number.isFinite(num) ? num : 0;
};

const toNumberRecord = (record?: Record<string, unknown>): Record<string, number> => {
  if (!record) return {};
  return Object.fromEntries(
    Object.entries(record).map(([key, val]) => [key, toFiniteNumber(val)])
  );
};

const normalizeAnomaly = (
  item: AnomalyAlert & { is_acknowledged?: boolean }
): AnomalyAlert => ({
  ...item,
  status: item.status ?? (item.is_acknowledged ? 'ACKNOWLEDGED' : 'TRIGGERED'),
});

const normalizeRecommendation = (
  item: CostRecommendation & { estimated_monthly_savings?: number | string }
): CostRecommendation => {
  const rat = (item.rationale_json ?? {}) as Record<string, unknown>;
  return {
    ...item,
    service_name:
      item.service_name ?? (typeof rat.service_name === 'string' ? rat.service_name : null),
    resource_id:
      item.resource_id ?? (typeof rat.resource_id === 'string' ? rat.resource_id : null),
    estimated_monthly_savings_usd: toFiniteNumber(
      item.estimated_monthly_savings_usd ?? item.estimated_monthly_savings
    ),
  };
};

export const intelligenceService = {
  // #36: GET /intelligence/anomalies
  async getAnomalies(params?: { status?: string; severity?: string }): Promise<AnomalyAlert[]> {
    const searchParams = new URLSearchParams();
    if (params?.status) searchParams.set('status', params.status);
    if (params?.severity) searchParams.set('severity', params.severity);
    const qs = searchParams.toString();
    const endpoint = `/intelligence/anomalies${qs ? `?${qs}` : ''}`;
    const res = await api.get<
      Array<AnomalyAlert & { is_acknowledged?: boolean }> | { items: Array<AnomalyAlert & { is_acknowledged?: boolean }> }
    >(endpoint);
    const list = Array.isArray(res.data) ? res.data : (res.data?.items ?? []);
    return list.map(normalizeAnomaly);
  },

  // PATCH /intelligence/anomalies/{id}/acknowledge
  async acknowledgeAnomaly(id: string): Promise<AnomalyAlert> {
    const res = await api.patch<AnomalyAlert & { is_acknowledged?: boolean }>(
      `/intelligence/anomalies/${id}/acknowledge`,
      {}
    );
    return normalizeAnomaly(res.data);
  },

  // #37: GET /intelligence/recommendations
  async getRecommendations(params?: {
    scope?: string;
    rule_code?: string;
    status?: string;
  }): Promise<CostRecommendation[]> {
    const searchParams = new URLSearchParams();
    if (params?.scope) searchParams.set('scope', params.scope);
    if (params?.rule_code) searchParams.set('rule_code', params.rule_code);
    if (params?.status) searchParams.set('status', params.status);
    const qs = searchParams.toString();
    const endpoint = `/intelligence/recommendations${qs ? `?${qs}` : ''}`;
    const res = await api.get<
      | Array<CostRecommendation & { estimated_monthly_savings?: number | string }>
      | { items: Array<CostRecommendation & { estimated_monthly_savings?: number | string }> }
    >(endpoint);
    const list = Array.isArray(res.data) ? res.data : (res.data?.items ?? []);
    return list.map(normalizeRecommendation);
  },

  // PATCH /intelligence/recommendations/{id}/status
  async updateRecommendationStatus(
    id: string,
    payload: UpdateRecommendationStatusRequest
  ): Promise<CostRecommendation> {
    const body = {
      status: payload.status,
      reason: payload.reason,
      notes: (payload as UpdateRecommendationStatusRequest & { notes?: string }).notes ?? payload.note,
    };
    const res = await api.patch<CostRecommendation & { estimated_monthly_savings?: number | string }>(
      `/intelligence/recommendations/${id}/status`,
      body
    );
    return normalizeRecommendation(res.data);
  },

  // #38: POST /intelligence/analyze
  async runAnalysis(): Promise<AnalyzeIntelligenceResponse> {
    const res = await api.post<AnalyzeIntelligenceResponse>('/intelligence/analyze', {});
    return res.data;
  },

  // GET /intelligence/comparison
  async getHistoricalComparison(periodDays: number = 30): Promise<HistoricalComparisonItem[]> {
    const res = await api.get<Array<HistoricalComparisonItem & {
      key?: string;
      label?: string;
      current_spend?: number | string;
      previous_spend?: number | string;
    }>>(`/intelligence/comparison?period_days=${periodDays}`);
    const list = Array.isArray(res.data) ? res.data : [];
    return list.map((item) => ({
      ...item,
      service_name: item.service_name || item.label || item.key || "Unknown",
      previous_period_spend: Number(item.previous_period_spend ?? item.previous_spend ?? 0),
      current_period_spend: Number(item.current_period_spend ?? item.current_spend ?? 0),
      absolute_change: Number(item.absolute_change ?? 0),
      percentage_change: item.percentage_change,
    }));
  },

  // GET /intelligence/contributors
  async getCostGrowthContributors(periodDays: number = 30, limit: number = 5): Promise<CostGrowthContributorItem[]> {
    const res = await api.get<Array<CostGrowthContributorItem & {
      entity_name?: string;
      entity_id?: string;
      growth_amount?: number | string;
      growth_rate_pct?: number | null;
    }>>(
      `/intelligence/contributors?period_days=${periodDays}&limit=${limit}`
    );
    const list = Array.isArray(res.data) ? res.data : [];
    return list.map((item) => ({
      ...item,
      service_name: item.service_name || item.entity_name || item.entity_id || "Unknown",
      previous_period_spend: Number(item.previous_period_spend ?? 0),
      current_period_spend: Number(item.current_period_spend ?? 0),
      absolute_growth: Number(item.absolute_growth ?? item.growth_amount ?? 0),
      percentage_growth: Number(item.percentage_growth ?? item.growth_rate_pct ?? 0),
      contribution_to_total_growth_pct: Number(item.contribution_to_total_growth_pct ?? 0),
    }));
  },

  // GET /intelligence/savings-summary
  async getSavingsSummary(): Promise<SavingsSummaryResponse> {
    const res = await api.get<SavingsSummaryResponse>('/intelligence/savings-summary');
    const raw = res.data;
    return {
      ...raw,
      total_potential_monthly_savings: toFiniteNumber(raw.total_potential_monthly_savings),
      total_illustrative_monthly_savings: toFiniteNumber(raw.total_illustrative_monthly_savings),
      total_realized_monthly_savings: toFiniteNumber(raw.total_realized_monthly_savings),
      savings_by_category: toNumberRecord(raw.savings_by_category as Record<string, unknown>),
      illustrative_savings_by_category: toNumberRecord(
        raw.illustrative_savings_by_category as Record<string, unknown>
      ),
    };
  },

  // #39: GET /analytics/summary
  async getAnalyticsSummary(): Promise<AnalyticsSummaryResponse> {
    const res = await api.get<AnalyticsSummaryResponse>('/analytics/summary');
    return res.data;
  },

  // #40: GET /analytics/trends
  async getAnalyticsTrends(period: string = '30d'): Promise<AnalyticsTrendsResponse> {
    const res = await api.get<AnalyticsTrendsResponse>(`/analytics/trends?period=${period}`);
    return res.data;
  },

  // #41: GET /analytics/breakdown
  async getAnalyticsBreakdown(groupBy: string = 'service'): Promise<AnalyticsBreakdownResponse> {
    const res = await api.get<AnalyticsBreakdownResponse>(`/analytics/breakdown?group_by=${groupBy}`);
    return res.data;
  },
};
