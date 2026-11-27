/**
 * Cost Intelligence & Analytics Page (M-07).
 * Enterprise FinOps Design System.
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §10.4, §12.5, §16 #36–41).
 */

import React, { useEffect, useState, useCallback } from 'react';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import {
  Zap,
  Lightbulb,
  TrendingUp,
  ShieldAlert,
  Filter,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { intelligenceService } from '../services/intelligence';
import type {
  AnomalyAlert,
  CostRecommendation,
  HistoricalComparisonItem,
  CostGrowthContributorItem,
  SavingsSummaryResponse,
  RecommendationStatus,
} from '../types/intelligence';
import {
  PageHeader,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  Badge,
  Button,
  Dialog,
  Textarea,
  Select,
  Alert,
  EmptyState,
  Skeleton,
} from '../design-system';

const toNum = (val: unknown): number => {
  const n = Number(val ?? 0);
  return Number.isFinite(n) ? n : 0;
};

const formatMoney = (val: unknown, currency = 'USD', signed = false): string => {
  const num = toNum(val);
  const abs = Math.abs(num).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const signPrefix = num < 0 ? '-' : signed && num > 0 ? '+' : '';
  return currency === 'USD' ? `${signPrefix}$${abs}` : `${signPrefix}${currency} ${abs}`;
};

export const IntelligencePage: React.FC = () => {
  const { role, organization } = useAuth();
  const canManage =
    role === 'OWNER' || role === 'ADMIN' || role === 'SYSTEM_ADMIN' || role === 'FINOPS_MANAGER';

  // Active Tab
  const [activeTab, setActiveTab] = useState<'anomalies' | 'recommendations' | 'trends'>('anomalies');

  // Loading & Action States
  const [loading, setLoading] = useState<boolean>(true);
  const [analyzing, setAnalyzing] = useState<boolean>(false);
  const [actionSuccess, setActionSuccess] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  // Data States
  const [anomalies, setAnomalies] = useState<AnomalyAlert[]>([]);
  const [recommendations, setRecommendations] = useState<CostRecommendation[]>([]);
  const [savingsSummary, setSavingsSummary] = useState<SavingsSummaryResponse | null>(null);
  const [comparisons, setComparisons] = useState<HistoricalComparisonItem[]>([]);
  const [growthContributors, setGrowthContributors] = useState<CostGrowthContributorItem[]>([]);

  // Filter States
  const [anomalySeverityFilter, setAnomalySeverityFilter] = useState<string>('ALL');
  const [anomalyStatusFilter, setAnomalyStatusFilter] = useState<string>('ALL');
  const [recRuleFilter, setRecRuleFilter] = useState<string>('ALL');
  const [recScopeFilter, setRecScopeFilter] = useState<string>('ALL');
  const [recStatusFilter, setRecStatusFilter] = useState<string>('ALL');

  // Dismissal Modal State
  const [dismissModalOpen, setDismissModalOpen] = useState<boolean>(false);
  const [targetRecId, setTargetRecId] = useState<string | null>(null);
  const [dismissReason, setDismissReason] = useState<string>('');

  // Implementation Modal State
  const [implementModalOpen, setImplementModalOpen] = useState<boolean>(false);
  const [implementNote, setImplementNote] = useState<string>('');

  const loadAllData = useCallback(async () => {
    setLoading(true);
    setActionError(null);
    try {
      const [anomData, recData, summaryData, compData, contribData] = await Promise.all([
        intelligenceService.getAnomalies(),
        intelligenceService.getRecommendations(),
        intelligenceService.getSavingsSummary(),
        intelligenceService.getHistoricalComparison(30),
        intelligenceService.getCostGrowthContributors(30, 5),
      ]);
      setAnomalies(anomData);
      setRecommendations(recData);
      setSavingsSummary(summaryData);
      setComparisons(compData);
      setGrowthContributors(contribData);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to load intelligence data';
      setActionError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAllData();
  }, [loadAllData]);

  // Run Manual Intelligence Analysis (#38)
  const handleRunAnalysis = async () => {
    if (analyzing) return;
    setAnalyzing(true);
    setActionSuccess(null);
    setActionError(null);
    try {
      const res = await intelligenceService.runAnalysis();
      setActionSuccess(
        `Analysis complete: ${res.anomalies_detected} anomalies detected, ${res.recommendations_generated} recommendations generated.`
      );
      window.dispatchEvent(
        new CustomEvent("nomos:alerts-updated", {
          detail: { releasedCount: res.anomalies_detected },
        })
      );
      await loadAllData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Analysis failed';
      setActionError(msg);
    } finally {
      setAnalyzing(false);
    }
  };

  // Acknowledge Anomaly
  const handleAcknowledgeAnomaly = async (id: string) => {
    try {
      await intelligenceService.acknowledgeAnomaly(id);
      setActionSuccess('Anomaly acknowledged.');
      setAnomalies((prev) =>
        prev.map((a) => (a.id === id ? { ...a, status: 'ACKNOWLEDGED' } : a))
      );
      window.dispatchEvent(new Event("nomos:alerts-updated"));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Failed to acknowledge anomaly';
      setActionError(msg);
    }
  };

  // Update Recommendation Status (#37 lifecycle)
  const handleUpdateStatus = async (
    id: string,
    newStatus: RecommendationStatus,
    note?: string,
    reason?: string
  ) => {
    try {
      await intelligenceService.updateRecommendationStatus(id, {
        status: newStatus,
        note,
        reason,
      });
      setActionSuccess(`Recommendation transitioned to ${newStatus}.`);
      setDismissModalOpen(false);
      setImplementModalOpen(false);
      setTargetRecId(null);
      setDismissReason('');
      setImplementNote('');
      await loadAllData();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : 'Status update failed';
      setActionError(msg);
    }
  };

  // Filters
  const filteredAnomalies = anomalies.filter((a) => {
    if (anomalySeverityFilter !== 'ALL' && a.severity !== anomalySeverityFilter) return false;
    if (anomalyStatusFilter !== 'ALL' && a.status !== anomalyStatusFilter) return false;
    return true;
  });

  const filteredRecommendations = recommendations.filter((r) => {
    if (recRuleFilter !== 'ALL' && r.rule_code !== recRuleFilter) return false;
    if (recScopeFilter !== 'ALL' && r.scope !== recScopeFilter) return false;
    if (recStatusFilter !== 'ALL' && r.status !== recStatusFilter) return false;
    return true;
  });

  const displayCurrency = savingsSummary?.currency || organization?.default_currency || 'USD';
  const COLORS = ['#2563eb', '#10b981', '#f59e0b', '#ef4444', '#8b5cf6'];

  return (
    <div className="ds-page intelligence-page" style={{ maxWidth: '1440px', margin: '0 auto', padding: '1.5rem' }}>
      {/* Page Header */}
      <PageHeader
        title="Cost Intelligence & Analytics"
        subtitle="Automated spend anomaly detection, deterministic advisory savings heuristics, and period-over-period growth analysis."
        actions={
          canManage ? (
            <Button
              variant="primary"
              onClick={handleRunAnalysis}
              disabled={analyzing}
              loading={analyzing}
              icon={<Zap size={16} />}
            >
              {analyzing ? 'Analyzing Spend Patterns...' : 'Run Analysis Now'}
            </Button>
          ) : undefined
        }
      />

      {/* Action Notifications */}
      {actionSuccess && (
        <Alert variant="success" dismissible onDismiss={() => setActionSuccess(null)} style={{ marginBottom: '1.25rem' }}>
          ✓ {actionSuccess}
        </Alert>
      )}
      {actionError && (
        <Alert variant="error" dismissible onDismiss={() => setActionError(null)} style={{ marginBottom: '1.25rem' }}>
          ⚠️ {actionError}
        </Alert>
      )}

      {/* Executive KPI Summary Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <Card variant="default">
          <CardHeader style={{ paddingBottom: '0.25rem' }}>
            <CardDescription style={{ textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600 }}>
              Defensible Potential Savings
            </CardDescription>
            <div style={{ fontSize: '1.875rem', fontWeight: 700, color: '#059669', marginTop: '0.25rem' }}>
              {formatMoney(savingsSummary?.total_potential_monthly_savings, displayCurrency)}
            </div>
          </CardHeader>
          <CardContent style={{ paddingTop: 0 }}>
            <div style={{ fontSize: '0.8125rem', color: '#64748b' }}>
              Across {recommendations.filter(r => r.status === 'OPEN').length} active opportunities (verified baseline)
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardHeader style={{ paddingBottom: '0.25rem' }}>
            <CardDescription style={{ textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600 }}>
              Illustrative Scenarios
            </CardDescription>
            <div style={{ fontSize: '1.875rem', fontWeight: 700, color: '#2563eb', marginTop: '0.25rem' }}>
              {formatMoney(savingsSummary?.total_illustrative_monthly_savings, displayCurrency)}
            </div>
          </CardHeader>
          <CardContent style={{ paddingTop: 0 }}>
            <div style={{ fontSize: '0.8125rem', color: '#64748b' }}>
              Hypothetical scenarios (excluded from verified totals)
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardHeader style={{ paddingBottom: '0.25rem' }}>
            <CardDescription style={{ textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600 }}>
              Recommendation Status
            </CardDescription>
            <div style={{ display: 'flex', gap: '0.5rem', marginTop: '0.625rem', flexWrap: 'wrap' }}>
              <Badge variant="info">
                {savingsSummary?.open_recommendations_count ?? 0} Open
              </Badge>
              <Badge variant="warning">
                {savingsSummary?.reviewed_recommendations_count ?? 0} Reviewed
              </Badge>
              <Badge variant="success">
                {savingsSummary?.implemented_recommendations_count ?? 0} Implemented
              </Badge>
            </div>
          </CardHeader>
          <CardContent style={{ paddingTop: 0 }}>
            <div style={{ fontSize: '0.8125rem', color: '#64748b', marginTop: '0.25rem' }}>
              {savingsSummary?.dismissed_recommendations_count ?? 0} dismissed with audit rationale
            </div>
          </CardContent>
        </Card>

        <Card variant="default">
          <CardHeader style={{ paddingBottom: '0.25rem' }}>
            <CardDescription style={{ textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600 }}>
              Opportunities by Heuristic
            </CardDescription>
          </CardHeader>
          <CardContent style={{ paddingTop: '0.25rem' }}>
            <div style={{ fontSize: '0.8125rem', color: '#475569', display: 'flex', flexDirection: 'column', gap: '0.35rem' }}>
              <div>Off-Hours (Illustrative): <strong>{formatMoney(savingsSummary?.illustrative_savings_by_category?.['INTEL-02'], displayCurrency)}</strong></div>
              <div>Commitments (Illustrative): <strong>{formatMoney(savingsSummary?.illustrative_savings_by_category?.['INTEL-04'], displayCurrency)}</strong></div>
              <div>Tag Hygiene: <strong>{formatMoney(0, displayCurrency)}</strong> (Governance / Attribution)</div>
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Tabs Navigation */}
      <div
        style={{
          display: 'flex',
          borderBottom: '1px solid #e2e8f0',
          marginBottom: '1.5rem',
          gap: '1.5rem',
        }}
      >
        <button
          onClick={() => setActiveTab('anomalies')}
          style={{
            padding: '0.75rem 0.5rem',
            border: 'none',
            background: 'none',
            borderBottom: activeTab === 'anomalies' ? '3px solid #2563eb' : '3px solid transparent',
            color: activeTab === 'anomalies' ? '#2563eb' : '#64748b',
            fontWeight: activeTab === 'anomalies' ? 600 : 500,
            cursor: 'pointer',
            fontSize: '0.9375rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            transition: 'all 0.15s ease',
          }}
        >
          <ShieldAlert size={16} /> Anomaly Detection ({anomalies.length})
        </button>

        <button
          onClick={() => setActiveTab('recommendations')}
          style={{
            padding: '0.75rem 0.5rem',
            border: 'none',
            background: 'none',
            borderBottom: activeTab === 'recommendations' ? '3px solid #2563eb' : '3px solid transparent',
            color: activeTab === 'recommendations' ? '#2563eb' : '#64748b',
            fontWeight: activeTab === 'recommendations' ? 600 : 500,
            cursor: 'pointer',
            fontSize: '0.9375rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            transition: 'all 0.15s ease',
          }}
        >
          <Lightbulb size={16} /> Advisory Recommendations ({recommendations.length})
        </button>

        <button
          onClick={() => setActiveTab('trends')}
          style={{
            padding: '0.75rem 0.5rem',
            border: 'none',
            background: 'none',
            borderBottom: activeTab === 'trends' ? '3px solid #2563eb' : '3px solid transparent',
            color: activeTab === 'trends' ? '#2563eb' : '#64748b',
            fontWeight: activeTab === 'trends' ? 600 : 500,
            cursor: 'pointer',
            fontSize: '0.9375rem',
            display: 'flex',
            alignItems: 'center',
            gap: '0.5rem',
            transition: 'all 0.15s ease',
          }}
        >
          <TrendingUp size={16} /> Growth & Period Comparisons
        </button>
      </div>

      {loading ? (
        <div style={{ textAlign: 'center', padding: '3rem 1rem' }}>
          <div style={{ color: '#64748b', fontSize: '0.9375rem', marginBottom: '1.5rem' }}>
            Loading Cost Intelligence telemetry...
          </div>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr', gap: '1rem', maxWidth: '800px', margin: '0 auto' }}>
            <Skeleton height="80px" borderRadius="8px" />
            <Skeleton height="120px" borderRadius="8px" />
            <Skeleton height="120px" borderRadius="8px" />
          </div>
        </div>
      ) : (
        <>
          {/* TAB 1: ANOMALY SPIKES */}
          {activeTab === 'anomalies' && (
            <div>
              {/* Filter controls */}
              <div
                style={{
                  display: 'flex',
                  gap: '1rem',
                  marginBottom: '1.25rem',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  padding: '0.75rem 1rem',
                  borderRadius: '6px',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: '#475569', fontSize: '0.85rem', fontWeight: 600 }}>
                  <Filter size={14} /> Filter By:
                </div>
                <Select
                  value={anomalySeverityFilter}
                  onChange={(e) => setAnomalySeverityFilter(e.target.value)}
                  containerClassName="w-full sm:w-44"
                  options={[
                    { value: 'ALL', label: 'All Severities' },
                    { value: 'CRITICAL', label: 'Critical' },
                    { value: 'WARNING', label: 'Warning' },
                  ]}
                />
                <Select
                  value={anomalyStatusFilter}
                  onChange={(e) => setAnomalyStatusFilter(e.target.value)}
                  containerClassName="w-full sm:w-48"
                  options={[
                    { value: 'ALL', label: 'All Statuses' },
                    { value: 'TRIGGERED', label: 'Triggered (Active)' },
                    { value: 'ACKNOWLEDGED', label: 'Acknowledged' },
                    { value: 'RESOLVED', label: 'Resolved' },
                  ]}
                />
              </div>

              {filteredAnomalies.length === 0 ? (
                <EmptyState
                  title="No spend anomalies detected matching current criteria."
                  description="All services are operating within statistical baselines and threshold limits."
                />
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
                  {filteredAnomalies.map((a) => {
                    const rat = (a.rationale_json || {}) as Record<string, any>;
                    const isCritical = a.severity === 'CRITICAL';
                    return (
                      <Card
                        key={a.id}
                        style={{
                          borderLeft: `4px solid ${isCritical ? '#ef4444' : '#f59e0b'}`,
                        }}
                      >
                        <CardContent style={{ padding: '1.25rem' }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem' }}>
                            <div>
                              <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.35rem' }}>
                                <Badge variant={isCritical ? 'error' : 'warning'}>
                                  {a.severity}
                                </Badge>
                                <Badge variant={a.status === 'TRIGGERED' ? 'error' : 'neutral'}>
                                  {a.status}
                                </Badge>
                                <span style={{ fontSize: '0.8125rem', color: '#64748b' }}>
                                  Rule: INTEL-01 Spike Detection
                                </span>
                              </div>
                              <h3 style={{ fontSize: '1.125rem', margin: '0.25rem 0', fontWeight: 600, color: '#0f172a' }}>
                                {a.title}
                              </h3>
                              <p style={{ margin: '0.25rem 0 0.75rem 0', color: '#475569', fontSize: '0.875rem' }}>
                                {a.message}
                              </p>
                            </div>

                            {canManage && a.status === 'TRIGGERED' && (
                              <Button
                                variant="secondary"
                                size="sm"
                                onClick={() => handleAcknowledgeAnomaly(a.id)}
                              >
                                Acknowledge
                              </Button>
                            )}
                          </div>

                          {/* Statistical Telemetry Grid */}
                          <div
                            style={{
                              background: '#f8fafc',
                              border: '1px solid #e2e8f0',
                              borderRadius: '6px',
                              padding: '0.75rem 1rem',
                              display: 'grid',
                              gridTemplateColumns: 'repeat(auto-fit, minmax(140px, 1fr))',
                              gap: '0.75rem',
                              fontSize: '0.85rem',
                              marginTop: '0.5rem',
                            }}
                          >
                            <div>
                              <span style={{ color: '#64748b', display: 'block', fontSize: '0.75rem' }}>Actual Spend:</span>
                              <strong style={{ color: '#0f172a' }}>
                                {formatMoney(rat.observed_spend ?? rat.spend_usd ?? rat.actual_spend, displayCurrency)}
                              </strong>
                            </div>
                            <div>
                              <span style={{ color: '#64748b', display: 'block', fontSize: '0.75rem' }}>14-Day Trailing Mean:</span>
                              <strong>{formatMoney(rat.rolling_mean_14d ?? rat.rolling_14d_mean, displayCurrency)}</strong>
                            </div>
                            <div>
                              <span style={{ color: '#64748b', display: 'block', fontSize: '0.75rem' }}>14-Day StdDev (σ):</span>
                              <strong>{formatMoney(rat.stddev_14d ?? rat.rolling_stddev_14d ?? rat.rolling_14d_stddev, displayCurrency)}</strong>
                            </div>
                            <div>
                              <span style={{ color: '#64748b', display: 'block', fontSize: '0.75rem' }}>Z-Score:</span>
                              <strong style={{ color: '#dc2626' }}>
                                +{toNum(rat.z_score).toFixed(2)} σ
                              </strong>
                            </div>
                            <div>
                              <span style={{ color: '#64748b', display: 'block', fontSize: '0.75rem' }}>7-Day Mean Increase:</span>
                              <strong style={{ color: '#dc2626' }}>
                                +{toNum(rat.pct_increase_vs_7d ?? rat.percentage_increase_over_7d ?? rat.pct_increase_over_7d_mean).toFixed(1)}%
                              </strong>
                            </div>
                          </div>
                        </CardContent>
                      </Card>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 2: ADVISORY SAVINGS RECOMMENDATIONS */}
          {activeTab === 'recommendations' && (
            <div>
              {/* Mandatory Advisory Guardrail Disclaimer Banner */}
              <Alert
                variant="warning"
                style={{
                  marginBottom: '1.25rem',
                }}
              >
                <div>
                  <strong>Mandatory Advisory Notice:</strong> All savings recommendations are deterministic heuristic estimates calculated strictly from cloud billing metadata.
                  Hardware performance telemetry (CPU, memory, disk I/O) is not ingested. Operational review and sign-off by the application owner is strictly required prior to implementing any schedule or commitment discount.
                </div>
              </Alert>

              {/* Filter controls */}
              <div
                style={{
                  display: 'flex',
                  gap: '1rem',
                  marginBottom: '1.25rem',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  padding: '0.75rem 1rem',
                  borderRadius: '6px',
                  alignItems: 'center',
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', color: '#475569', fontSize: '0.85rem', fontWeight: 600 }}>
                  <Filter size={14} /> Filter By:
                </div>
                <Select
                  value={recRuleFilter}
                  onChange={(e) => setRecRuleFilter(e.target.value)}
                  containerClassName="w-full sm:w-56"
                  options={[
                    { value: 'ALL', label: 'All Heuristics' },
                    { value: 'INTEL-02', label: 'INTEL-02: Non-Prod Off-Hours' },
                    { value: 'INTEL-03', label: 'INTEL-03: Tag Hygiene' },
                    { value: 'INTEL-04', label: 'INTEL-04: Steady-State Commitments' },
                  ]}
                />
                <Select
                  value={recScopeFilter}
                  onChange={(e) => setRecScopeFilter(e.target.value)}
                  containerClassName="w-full sm:w-40"
                  options={[
                    { value: 'ALL', label: 'All Scopes' },
                    { value: 'ORGANIZATION', label: 'Organization' },
                    { value: 'TEAM', label: 'Team' },
                    { value: 'PROJECT', label: 'Project' },
                  ]}
                />
                <Select
                  value={recStatusFilter}
                  onChange={(e) => setRecStatusFilter(e.target.value)}
                  containerClassName="w-full sm:w-40"
                  options={[
                    { value: 'ALL', label: 'All Statuses' },
                    { value: 'OPEN', label: 'Open' },
                    { value: 'REVIEWED', label: 'Reviewed' },
                    { value: 'IMPLEMENTED', label: 'Implemented' },
                    { value: 'DISMISSED', label: 'Dismissed' },
                  ]}
                />
              </div>

              {filteredRecommendations.length === 0 ? (
                <EmptyState
                  title="No recommendations found matching current criteria. Run an analysis above to generate advisory candidates."
                  description="Heuristic candidates will evaluate non-prod schedules, untagged resources, and steady-state commitment discounts."
                />
              ) : (
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(min(100%, 340px), 1fr))', gap: '1rem' }}>
                  {filteredRecommendations.map((r) => {
                    const statusVariant: Record<string, 'info' | 'warning' | 'success' | 'neutral'> = {
                      OPEN: 'info',
                      REVIEWED: 'warning',
                      IMPLEMENTED: 'success',
                      DISMISSED: 'neutral',
                    };

                    return (
                      <Card
                        key={r.id}
                        style={{
                          display: 'flex',
                          flexDirection: 'column',
                          justifyContent: 'space-between',
                        }}
                      >
                        <CardContent style={{ padding: '1.25rem' }}>
                          <div>
                            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.5rem' }}>
                              <div style={{ display: 'flex', gap: '0.4rem' }}>
                                <Badge variant="neutral">
                                  {r.rule_code}
                                </Badge>
                                <Badge variant="info">
                                  {r.scope}
                                </Badge>
                              </div>
                              <Badge variant={statusVariant[r.status] || 'neutral'}>
                                {r.status}
                              </Badge>
                            </div>

                            <h3 style={{ fontSize: '1.05rem', margin: '0.25rem 0 0.5rem 0', fontWeight: 600, color: '#0f172a' }}>
                              {r.title}
                            </h3>
                            <p style={{ color: '#475569', fontSize: '0.875rem', margin: '0 0 0.75rem 0', lineHeight: 1.5 }}>
                              {r.description}
                            </p>

                            <div style={{ fontSize: '0.8125rem', color: '#64748b', display: 'flex', flexDirection: 'column', gap: '0.25rem', marginBottom: '1rem' }}>
                              {r.service_name && <div>Service: <strong style={{ color: '#1e293b' }}>{r.service_name}</strong></div>}
                              {r.resource_id && <div>Resource: <code style={{ background: '#f1f5f9', padding: '0.1rem 0.3rem', borderRadius: '3px', fontSize: '0.75rem' }}>{r.resource_id}</code></div>}
                              {r.team_name && <div>Team: <strong>{r.team_name}</strong></div>}
                              {r.project_name && <div>Project: <strong>{r.project_name}</strong></div>}
                            </div>
                          </div>

                          <div>
                            <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: '0.75rem', display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
                              {(r.rationale_json as any)?.is_illustrative_savings ? (
                                <>
                                  <div>
                                    <span style={{ fontSize: '0.8125rem', color: '#64748b', display: 'block' }}>
                                      Illustrative Scenario Estimate:
                                    </span>
                                    <span style={{ fontSize: '0.7rem', color: '#94a3b8', fontStyle: 'italic' }}>
                                      (Hypothetical assumption — not verified saving)
                                    </span>
                                  </div>
                                  <span style={{ fontSize: '1.25rem', fontWeight: 700, color: '#2563eb' }}>
                                    ~{formatMoney((r.rationale_json as any)?.illustrative_monthly_savings, displayCurrency)}/mo
                                  </span>
                                </>
                              ) : toNum(r.estimated_monthly_savings_usd) > 0 ? (
                                <>
                                  <span style={{ fontSize: '0.8125rem', color: '#64748b' }}>Verified Potential Savings:</span>
                                  <span style={{ fontSize: '1.25rem', fontWeight: 700, color: '#059669' }}>
                                    {formatMoney(r.estimated_monthly_savings_usd, displayCurrency)}
                                  </span>
                                </>
                              ) : (
                                <>
                                  <span style={{ fontSize: '0.8125rem', color: '#64748b' }}>Direct Dollar Reduction:</span>
                                  <span style={{ fontSize: '1.05rem', fontWeight: 600, color: '#64748b' }}>
                                    {formatMoney(0, displayCurrency)} (Governance / Attribution)
                                  </span>
                                </>
                              )}
                            </div>

                            {/* Lifecycle Action Buttons */}
                            {canManage && (
                              <div style={{ display: 'flex', gap: '0.5rem', justifyContent: 'flex-end', paddingTop: '0.5rem', borderTop: '1px solid #f8fafc' }}>
                                {r.status === 'OPEN' && (
                                  <>
                                    <Button
                                      variant="secondary"
                                      size="sm"
                                      onClick={() => handleUpdateStatus(r.id, 'REVIEWED')}
                                    >
                                      Mark Reviewed
                                    </Button>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => {
                                        setTargetRecId(r.id);
                                        setDismissModalOpen(true);
                                      }}
                                      style={{ color: '#b91c1c' }}
                                    >
                                      Dismiss
                                    </Button>
                                  </>
                                )}

                                {r.status === 'REVIEWED' && (
                                  <>
                                    <Button
                                      variant="primary"
                                      size="sm"
                                      onClick={() => {
                                        setTargetRecId(r.id);
                                        setImplementModalOpen(true);
                                      }}
                                      style={{ background: '#059669', borderColor: '#059669' }}
                                    >
                                      Mark Implemented
                                    </Button>
                                    <Button
                                      variant="ghost"
                                      size="sm"
                                      onClick={() => {
                                        setTargetRecId(r.id);
                                        setDismissModalOpen(true);
                                      }}
                                      style={{ color: '#b91c1c' }}
                                    >
                                      Dismiss
                                    </Button>
                                  </>
                                )}
                              </div>
                            )}
                          </div>
                        </CardContent>
                      </Card>
                    );
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: GROWTH CONTRIBUTORS & PERIOD COMPARISON */}
          {activeTab === 'trends' && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1.5rem' }}>
              {/* Top Cost Growth Contributors Chart */}
              <Card>
                <CardHeader>
                  <CardTitle style={{ fontSize: '1.125rem' }}>
                    Top Cost Growth Contributors (Trailing 30 Days)
                  </CardTitle>
                  <CardDescription>
                    Services generating the largest absolute spend increase relative to the prior period.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {growthContributors.length === 0 ? (
                    <EmptyState
                      title="No significant growth detected in trailing 30 days."
                      description="Spend across all cloud services has remained flat or decreased."
                    />
                  ) : (
                    <div style={{ height: '300px', width: '100%' }}>
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={growthContributors} layout="vertical" margin={{ top: 5, right: 30, left: 100, bottom: 5 }}>
                          <CartesianGrid strokeDasharray="3 3" horizontal={false} />
                          <XAxis type="number" tickFormatter={(v) => displayCurrency === 'USD' ? `$${v}` : `${displayCurrency} ${v}`} />
                          <YAxis type="category" dataKey="service_name" tick={{ fontSize: 12 }} />
                          <Tooltip formatter={(value: any) => [formatMoney(value, displayCurrency), 'Growth']} />
                          <Bar dataKey="absolute_growth" fill="#2563eb" radius={[0, 4, 4, 0]}>
                            {growthContributors.map((_, index) => (
                              <Cell key={`cell-${index}`} fill={COLORS[index % COLORS.length]} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  )}
                </CardContent>
              </Card>

              {/* Historical Period Comparison Table */}
              <Card>
                <CardHeader>
                  <CardTitle style={{ fontSize: '1.125rem' }}>
                    Period-over-Period Spend Comparison (Trailing 30 vs Prior 30 Days)
                  </CardTitle>
                  <CardDescription>
                    Detailed service-level variance tracking absolute and percentage spend drift.
                  </CardDescription>
                </CardHeader>
                <CardContent style={{ padding: 0 }}>
                  <div style={{ overflowX: 'auto' }}>
                    <table className="ds-table" style={{ width: '100%', borderCollapse: 'collapse', textAlign: 'left', fontSize: '0.875rem' }}>
                      <thead>
                        <tr style={{ background: '#f8fafc', borderBottom: '1px solid #e2e8f0', color: '#475569' }}>
                          <th style={{ padding: '0.75rem 1rem' }}>Service</th>
                          <th style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>Prior Period Spend</th>
                          <th style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>Current Period Spend</th>
                          <th style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>Absolute Variance</th>
                          <th style={{ padding: '0.75rem 1rem', textAlign: 'right' }}>% Change</th>
                        </tr>
                      </thead>
                      <tbody>
                        {comparisons.map((c, idx) => {
                          const prevSpend = Number(c.previous_period_spend ?? 0);
                          const currSpend = Number(c.current_period_spend ?? 0);
                          const absChange = Number(c.absolute_change ?? currSpend - prevSpend);
                          const isIncrease = absChange > 0;
                          const pctChange = c.percentage_change;
                          return (
                            <tr key={`${c.service_name}-${idx}`} style={{ borderBottom: '1px solid #f1f5f9' }}>
                              <td style={{ padding: '0.75rem 1rem', fontWeight: 600, color: '#1e293b' }}>
                                {c.service_name}
                              </td>
                              <td style={{ padding: '0.75rem 1rem', textAlign: 'right', color: '#64748b' }}>
                                {formatMoney(prevSpend, displayCurrency)}
                              </td>
                              <td style={{ padding: '0.75rem 1rem', textAlign: 'right', fontWeight: 600, color: '#0f172a' }}>
                                {formatMoney(currSpend, displayCurrency)}
                              </td>
                              <td
                                style={{
                                  padding: '0.75rem 1rem',
                                  textAlign: 'right',
                                  fontWeight: 600,
                                  color: isIncrease ? '#dc2626' : '#059669',
                                }}
                              >
                                {formatMoney(absChange, displayCurrency, true)}
                              </td>
                              <td
                                style={{
                                  padding: '0.75rem 1rem',
                                  textAlign: 'right',
                                  fontWeight: 600,
                                  color: isIncrease ? '#dc2626' : '#059669',
                                }}
                              >
                                {pctChange != null ? `${isIncrease ? '+' : ''}${Number(pctChange).toFixed(1)}%` : 'N/A'}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>
            </div>
          )}
        </>
      )}

      {/* Dismissal Reason Modal */}
      <Dialog
        isOpen={dismissModalOpen && !!targetRecId}
        onClose={() => {
          setDismissModalOpen(false);
          setTargetRecId(null);
        }}
        title="Dismiss Recommendation"
        description="Please provide an operational or business reason for dismissing this savings heuristic (recorded in audit logs)."
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => {
                setDismissModalOpen(false);
                setTargetRecId(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="danger"
              onClick={() => handleUpdateStatus(targetRecId!, 'DISMISSED', undefined, dismissReason)}
            >
              Confirm Dismissal
            </Button>
          </>
        }
      >
        <Textarea
          value={dismissReason}
          onChange={(e) => setDismissReason(e.target.value)}
          placeholder="e.g., Workload runs 24/7 continuous model training batch jobs."
          rows={3}
        />
      </Dialog>

      {/* Implementation Notes Modal */}
      <Dialog
        isOpen={implementModalOpen && !!targetRecId}
        onClose={() => {
          setImplementModalOpen(false);
          setTargetRecId(null);
        }}
        title="Mark as Implemented"
        description="Record verification notes or execution tickets for the applied optimization."
        footer={
          <>
            <Button
              variant="secondary"
              onClick={() => {
                setImplementModalOpen(false);
                setTargetRecId(null);
              }}
            >
              Cancel
            </Button>
            <Button
              variant="primary"
              style={{ background: '#059669', borderColor: '#059669' }}
              onClick={() => handleUpdateStatus(targetRecId!, 'IMPLEMENTED', implementNote)}
            >
              Confirm Implementation
            </Button>
          </>
        }
      >
        <Textarea
          value={implementNote}
          onChange={(e) => setImplementNote(e.target.value)}
          placeholder="e.g., Configured AWS Instance Scheduler policy on dev-analytics-db (Ticket FIN-402)."
          rows={3}
        />
      </Dialog>
    </div>
  );
};
