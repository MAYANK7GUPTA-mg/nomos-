/**
 * Type definitions for M-07 Cost Intelligence & Analytics.
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41).
 */

export type RecommendationStatus = 'OPEN' | 'REVIEWED' | 'DISMISSED' | 'IMPLEMENTED';

export interface AnomalyRationale {
  rule_code: 'INTEL-01';
  service_name: string;
  anomaly_date: string;
  spend_usd: number;
  rolling_14d_mean: number;
  rolling_14d_stddev: number;
  rolling_7d_mean: number;
  z_score: number;
  pct_increase_over_7d_mean: number;
  trigger_reason: string;
}

export interface AnomalyAlert {
  id: string;
  organization_id: string;
  alert_type: string;
  severity: 'INFO' | 'WARNING' | 'CRITICAL';
  title: string;
  message: string;
  status: 'PENDING' | 'TRIGGERED' | 'ACKNOWLEDGED' | 'RESOLVED' | 'SUPPRESSED';
  triggered_at?: string;
  acknowledged_at?: string;
  resolved_at?: string;
  rationale_json?: AnomalyRationale | Record<string, unknown>;
  created_at: string;
}

export interface CostRecommendation {
  id: string;
  organization_id: string;
  rule_code: 'INTEL-02' | 'INTEL-03' | 'INTEL-04' | string;
  scope: 'ORGANIZATION' | 'TEAM' | 'PROJECT';
  team_id?: string | null;
  project_id?: string | null;
  team_name?: string | null;
  project_name?: string | null;
  resource_id?: string | null;
  service_name?: string | null;
  region?: string | null;
  title: string;
  description: string;
  estimated_monthly_savings_usd: number;
  currency: string;
  is_advisory_only: boolean;
  status: RecommendationStatus;
  rationale_json?: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface AnalyzeIntelligenceResponse {
  message: string;
  anomalies_detected: number;
  recommendations_generated: number;
  timestamp: string;
}

export interface UpdateRecommendationStatusRequest {
  status: RecommendationStatus;
  note?: string;
  reason?: string;
}

export interface HistoricalComparisonItem {
  service_name: string;
  previous_period_spend: number;
  current_period_spend: number;
  absolute_change: number;
  percentage_change: number;
}

export interface CostGrowthContributorItem {
  service_name: string;
  previous_period_spend: number;
  current_period_spend: number;
  absolute_growth: number;
  percentage_growth: number;
  contribution_to_total_growth_pct: number;
}

export interface SavingsSummaryResponse {
  total_potential_monthly_savings: number;
  total_illustrative_monthly_savings: number;
  total_realized_monthly_savings: number;
  open_recommendations_count: number;
  reviewed_recommendations_count: number;
  implemented_recommendations_count: number;
  dismissed_recommendations_count: number;
  savings_by_category: Record<string, number>;
  illustrative_savings_by_category: Record<string, number>;
  currency: string;
}

export interface AnalyticsSummaryResponse {
  total_spend_usd: number;
  currency: string;
  record_count: number;
  service_count: number;
  account_count: number;
  period_start?: string | null;
  period_end?: string | null;
  unallocated_spend_usd: number;
  unallocated_percentage: number;
}

export interface AnalyticsTrendItem {
  date: string;
  spend_usd: number;
  service_breakdown?: Record<string, number>;
}

export interface AnalyticsTrendsResponse {
  period: string;
  data: AnalyticsTrendItem[];
}

export interface AnalyticsBreakdownItem {
  name: string;
  spend_usd: number;
  percentage: number;
}

export interface AnalyticsBreakdownResponse {
  group_by: string;
  items: AnalyticsBreakdownItem[];
}
