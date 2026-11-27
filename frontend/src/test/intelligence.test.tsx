/**
 * Vitest tests for Cost Intelligence & Analytics view (M-07).
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.4, §16 #36–41).
 */

import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import React from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { IntelligencePage } from '../pages/IntelligencePage';
import { intelligenceService } from '../services/intelligence';
import type {
  AnomalyAlert,
  CostRecommendation,
  HistoricalComparisonItem,
  CostGrowthContributorItem,
  SavingsSummaryResponse,
} from '../types/intelligence';

// Mock AuthContext
const mockAuthValue = {
  user: {
    id: 'user-0001',
    full_name: 'FinOps Manager',
    email: 'finops@example.com',
    is_active: true,
  },
  organization: {
    id: 'org-0001',
    name: 'Acme Corp',
    slug: 'acme-corp',
    default_currency: 'USD',
  },
  role: 'FINOPS_MANAGER' as const,
  isAuthenticated: true,
  isLoading: false,
  error: null,
  login: vi.fn(),
  logout: vi.fn(),
  refreshProfile: vi.fn(),
  clearError: vi.fn(),
};

vi.mock('../context/AuthContext', () => ({
  useAuth: () => mockAuthValue,
  AuthProvider: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

// Mock ResponsiveContainer for recharts
vi.mock('recharts', async () => {
  const actual = await vi.importActual<typeof import('recharts')>('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div style={{ width: 800, height: 300 }}>{children}</div>
    ),
  };
});

const mockAnomalies: AnomalyAlert[] = [
  {
    id: 'anom-0001',
    organization_id: 'org-0001',
    alert_type: 'ANOMALY_SPIKE',
    severity: 'CRITICAL',
    title: 'Spend Spike Detected: AmazonEC2',
    message: 'Daily spend of $500.00 exceeds 14-day trailing baseline ($100.00)',
    status: 'TRIGGERED',
    created_at: '2024-03-14T00:00:00Z',
    rationale_json: {
      rule_code: 'INTEL-01',
      service_name: 'AmazonEC2',
      anomaly_date: '2024-03-14',
      spend_usd: 500.0,
      rolling_14d_mean: 100.0,
      rolling_14d_stddev: 15.0,
      rolling_7d_mean: 100.0,
      z_score: 26.67,
      pct_increase_over_7d_mean: 400.0,
      trigger_reason: 'Z-score 26.67 exceeds threshold 2.5',
    },
  },
];

const mockRecommendations: CostRecommendation[] = [
  {
    id: 'rec-0001',
    organization_id: 'org-0001',
    rule_code: 'INTEL-02',
    scope: 'ORGANIZATION',
    service_name: 'AmazonRDS',
    resource_id: 'db-dev-instance-01',
    title: 'Off-Hours Schedule Analysis: AmazonRDS',
    description: 'Resource is tagged as non-production and incurs continuous 24/7 charges. Operational scheduling analysis required.',
    estimated_monthly_savings_usd: 0.0,
    currency: 'USD',
    is_advisory_only: true,
    status: 'OPEN',
    rationale_json: {
      is_illustrative_savings: true,
      illustrative_monthly_savings: 121.43,
      illustrative_scenario_pct: 40.48,
    },
    created_at: '2024-03-14T00:00:00Z',
    updated_at: '2024-03-14T00:00:00Z',
  },
  {
    id: 'rec-0002',
    organization_id: 'org-0001',
    rule_code: 'INTEL-04',
    scope: 'ORGANIZATION',
    service_name: 'AmazonEC2',
    resource_id: 'i-baseline-01',
    title: 'Commitment Evaluation Candidate: AmazonEC2',
    description: 'Workload displays continuous utilization across 30 days.',
    estimated_monthly_savings_usd: 0.0,
    currency: 'USD',
    is_advisory_only: true,
    status: 'REVIEWED',
    rationale_json: {
      is_illustrative_savings: true,
      illustrative_monthly_savings: 75.0,
      illustrative_discount_pct: 25.0,
    },
    created_at: '2024-03-14T00:00:00Z',
    updated_at: '2024-03-14T00:00:00Z',
  },
];

const mockSavingsSummary: SavingsSummaryResponse = {
  total_potential_monthly_savings: 0.0,
  total_illustrative_monthly_savings: 196.43,
  total_realized_monthly_savings: 0.0,
  open_recommendations_count: 1,
  reviewed_recommendations_count: 1,
  implemented_recommendations_count: 0,
  dismissed_recommendations_count: 0,
  savings_by_category: {},
  illustrative_savings_by_category: {
    'INTEL-02': 121.43,
    'INTEL-04': 75.0,
  },
  currency: 'USD',
};

const mockComparisons: HistoricalComparisonItem[] = [
  {
    service_name: 'AmazonEC2',
    previous_period_spend: 1400.0,
    current_period_spend: 1800.0,
    absolute_change: 400.0,
    percentage_change: 28.57,
  },
];

const mockGrowthContributors: CostGrowthContributorItem[] = [
  {
    service_name: 'AmazonEC2',
    previous_period_spend: 1400.0,
    current_period_spend: 1800.0,
    absolute_growth: 400.0,
    percentage_growth: 28.57,
    contribution_to_total_growth_pct: 100.0,
  },
];

describe('IntelligencePage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(intelligenceService, 'getAnomalies').mockResolvedValue(mockAnomalies);
    vi.spyOn(intelligenceService, 'getRecommendations').mockResolvedValue(mockRecommendations);
    vi.spyOn(intelligenceService, 'getSavingsSummary').mockResolvedValue(mockSavingsSummary);
    vi.spyOn(intelligenceService, 'getHistoricalComparison').mockResolvedValue(mockComparisons);
    vi.spyOn(intelligenceService, 'getCostGrowthContributors').mockResolvedValue(mockGrowthContributors);
    vi.spyOn(intelligenceService, 'acknowledgeAnomaly').mockResolvedValue({
      ...mockAnomalies[0],
      status: 'ACKNOWLEDGED',
    });
    vi.spyOn(intelligenceService, 'runAnalysis').mockResolvedValue({
      message: 'Analysis completed successfully',
      anomalies_detected: 1,
      recommendations_generated: 2,
      timestamp: '2024-03-14T00:00:00Z',
    });
    vi.spyOn(intelligenceService, 'updateRecommendationStatus').mockResolvedValue({
      ...mockRecommendations[0],
      status: 'REVIEWED',
    });
  });

  it('renders page header, KPI cards, and potential savings correctly', async () => {
    render(<IntelligencePage />);

    expect(screen.getByText('Loading Cost Intelligence telemetry...')).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText('Cost Intelligence & Analytics')).toBeInTheDocument();
    });

    // Check KPI cards (Defensible potential savings is 0.00, Illustrative is 196.43)
    expect(screen.getAllByText('$0.00').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('$196.43')).toBeInTheDocument();
    expect(screen.getByText('1 Open')).toBeInTheDocument();
    expect(screen.getByText('1 Reviewed')).toBeInTheDocument();
  });

  it('displays anomaly cards with mathematical z-scores and triggers acknowledge action', async () => {
    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('Spend Spike Detected: AmazonEC2')).toBeInTheDocument();
    });

    // Verify statistical metrics
    expect(screen.getByText('+26.67 σ')).toBeInTheDocument();
    expect(screen.getByText('+400.0%')).toBeInTheDocument();

    // Acknowledge button
    const ackButton = screen.getByRole('button', { name: /Acknowledge/i });
    expect(ackButton).toBeInTheDocument();

    fireEvent.click(ackButton);

    await waitFor(() => {
      expect(intelligenceService.acknowledgeAnomaly).toHaveBeenCalledWith('anom-0001');
      expect(screen.getByText(/Anomaly acknowledged/i)).toBeInTheDocument();
    });
  });

  it('switches to recommendations tab, verifies advisory disclaimer and lifecycle buttons', async () => {
    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('Cost Intelligence & Analytics')).toBeInTheDocument();
    });

    const recTab = screen.getByRole('button', { name: /Advisory Recommendations/i });
    fireEvent.click(recTab);

    // Verify mandatory advisory notice banner
    await waitFor(() => {
      expect(screen.getByText(/Mandatory Advisory Notice:/i)).toBeInTheDocument();
      expect(screen.getByText('Off-Hours Schedule Analysis: AmazonRDS')).toBeInTheDocument();
    });

    // Verify lifecycle buttons for OPEN recommendation
    expect(screen.getByRole('button', { name: /Mark Reviewed/i })).toBeInTheDocument();

    // Test transition to REVIEWED
    fireEvent.click(screen.getByRole('button', { name: /Mark Reviewed/i }));

    await waitFor(() => {
      expect(intelligenceService.updateRecommendationStatus).toHaveBeenCalledWith('rec-0001', {
        status: 'REVIEWED',
        note: undefined,
        reason: undefined,
      });
    });
  });

  it('handles recommendation dismissal with operational reason modal', async () => {
    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('Cost Intelligence & Analytics')).toBeInTheDocument();
    });

    const recTab = screen.getByRole('button', { name: /Advisory Recommendations/i });
    fireEvent.click(recTab);

    await waitFor(() => {
      expect(screen.getByText('Off-Hours Schedule Analysis: AmazonRDS')).toBeInTheDocument();
    });

    const dismissBtns = screen.getAllByRole('button', { name: /Dismiss/i });
    fireEvent.click(dismissBtns[0]);

    // Modal opens
    expect(screen.getByText('Dismiss Recommendation')).toBeInTheDocument();
    const textarea = screen.getByPlaceholderText(/workload runs 24\/7/i);
    fireEvent.change(textarea, { target: { value: 'Workload runs critical nightly batch jobs' } });

    const confirmBtn = screen.getByRole('button', { name: /Confirm Dismissal/i });
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(intelligenceService.updateRecommendationStatus).toHaveBeenCalledWith('rec-0001', {
        status: 'DISMISSED',
        note: undefined,
        reason: 'Workload runs critical nightly batch jobs',
      });
    });
  });

  it('triggers manual spend analysis when clicking Run Analysis Now', async () => {
    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('Cost Intelligence & Analytics')).toBeInTheDocument();
    });

    const runBtn = screen.getByRole('button', { name: /Run Analysis Now/i });
    fireEvent.click(runBtn);

    await waitFor(() => {
      expect(intelligenceService.runAnalysis).toHaveBeenCalled();
      expect(screen.getByText(/Analysis complete: 1 anomalies detected/i)).toBeInTheDocument();
    });
  });

  it('switches to trends tab and displays historical comparison table', async () => {
    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('Cost Intelligence & Analytics')).toBeInTheDocument();
    });

    const trendsTab = screen.getByRole('button', { name: /Growth & Period Comparisons/i });
    fireEvent.click(trendsTab);

    await waitFor(() => {
      expect(screen.getByText(/Period-over-Period Spend Comparison/i)).toBeInTheDocument();
      expect(screen.getByText('+$400.00')).toBeInTheDocument();
      expect(screen.getByText('+28.6%')).toBeInTheDocument();
    });
  });

  it('safely formats stringified Decimal savings values from backend JSON without crashing', async () => {
    vi.spyOn(intelligenceService, 'getSavingsSummary').mockResolvedValue({
      ...mockSavingsSummary,
      total_potential_monthly_savings: '0.00' as unknown as number,
      total_illustrative_monthly_savings: '196.43' as unknown as number,
      total_realized_monthly_savings: '0.00' as unknown as number,
      illustrative_savings_by_category: {
        'INTEL-02': '121.43' as unknown as number,
        'INTEL-04': '75.00' as unknown as number,
      },
    });

    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('$196.43')).toBeInTheDocument();
      expect(screen.getByText('$121.43')).toBeInTheDocument();
      expect(screen.getByText('$75.00')).toBeInTheDocument();
    });
  });

  it('renders live backend rationale_json keys and workspace INR currency accurately', async () => {
    vi.spyOn(intelligenceService, 'getSavingsSummary').mockResolvedValue({
      ...mockSavingsSummary,
      total_illustrative_monthly_savings: 13622.43,
      illustrative_savings_by_category: { 'INTEL-02': 8111.43, 'INTEL-04': 5511.0 },
      currency: 'INR',
    });
    vi.spyOn(intelligenceService, 'getAnomalies').mockResolvedValue([
      {
        ...mockAnomalies[0],
        rationale_json: {
          rule_code: 'INTEL-01',
          service_name: 'AmazonEC2',
          analysis_date: '2026-11-27',
          observed_spend: 40080.0,
          rolling_mean_14d: 1513.86,
          stddev_14d: 18.48,
          z_score: 2086.52,
          pct_increase_vs_7d: 2545.67,
        },
      },
    ]);

    render(<IntelligencePage />);

    await waitFor(() => {
      expect(screen.getByText('INR 13,622.43')).toBeInTheDocument();
      expect(screen.getByText('INR 40,080.00')).toBeInTheDocument();
      expect(screen.getByText('INR 1,513.86')).toBeInTheDocument();
      expect(screen.getByText('INR 18.48')).toBeInTheDocument();
      expect(screen.getByText('+2545.7%')).toBeInTheDocument();
    });
  });
});
