/**
 * Executive Spend Dashboard View.
 * Styled with Aurora-inspired crisp hairline grid dividers, soft pastel KPI icons,
 * interactive multi-metric trend switcher, service/team charts, paginated breakdown tables,
 * and FinOps governance actions. Preserves all analytics API integrations and RBAC semantics.
 */

import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Coins,
  Layers,
  ShieldAlert,
  TrendingDown,
  TrendingUp,
  UploadCloud,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { useAuth } from "../context/AuthContext";
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Skeleton,
} from "../design-system";
import { allocationService } from "../services/allocation";
import { budgetService } from "../services/budget";
import {
  getCostSummary,
  getMonthlyTrends,
  getProjectBreakdown,
  getServiceBreakdown,
  getTeamBreakdown,
} from "../services/cost";
import { AllocationSummary } from "../types/allocation";
import { Budget } from "../types/budget";
import {
  CostSummary,
  MonthlySpendingTrendItem,
  SpendingBreakdownItem,
} from "../types/cost";

type PresetKey = "ALL" | "Q1_2024" | "JAN_2024" | "FEB_2024" | "MAR_2024" | "CUSTOM";
type PrimaryChartTab = "spend" | "allocation" | "unallocated" | "budgets";
type BreakdownChartMode = "service" | "team";

const PAGE_SIZE = 5;

function formatCurrency(value: string | number | undefined, currencyCode = "USD"): string {
  const num = Number(value ?? 0);
  if (Number.isNaN(num)) return `$0.00`;
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency: currencyCode,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(num);
  } catch {
    return `$${num.toFixed(2)}`;
  }
}

function formatCompactAxis(val: number): string {
  if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(1)}M`;
  if (val >= 1_000) return `${(val / 1_000).toFixed(0)}k`;
  return String(val);
}

export const DashboardPage = () => {
  const { organization, role } = useAuth();
  const currencyCode = organization?.default_currency ?? "USD";
  const canIngest =
    role === "OWNER" || role === "ADMIN" || role === "SYSTEM_ADMIN" || role === "FINOPS_MANAGER";

  // Date Filters State
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");
  const [filterPreset, setFilterPreset] = useState<PresetKey>("ALL");

  // UI View Toggles
  const [activeChartTab, setActiveChartTab] = useState<PrimaryChartTab>("spend");
  const [barDimension, setBarDimension] = useState<BreakdownChartMode>("service");
  const [teamPage, setTeamPage] = useState<number>(1);
  const [projectPage, setProjectPage] = useState<number>(1);
  const [showAllTeams, setShowAllTeams] = useState<boolean>(false);
  const [showAllProjects, setShowAllProjects] = useState<boolean>(false);

  // Analytics Data State
  const [summary, setSummary] = useState<CostSummary | null>(null);
  const [trends, setTrends] = useState<MonthlySpendingTrendItem[]>([]);
  const [serviceBreakdown, setServiceBreakdown] = useState<SpendingBreakdownItem[]>([]);
  const [teamBreakdown, setTeamBreakdown] = useState<SpendingBreakdownItem[]>([]);
  const [projectBreakdown, setProjectBreakdown] = useState<SpendingBreakdownItem[]>([]);

  // Allocation & Budget Governance State
  const [allocationSummary, setAllocationSummary] = useState<AllocationSummary | null>(null);
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [unreadAlerts, setUnreadAlerts] = useState<number>(0);

  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const applyPreset = (preset: Exclude<PresetKey, "CUSTOM">) => {
    setFilterPreset(preset);
    if (preset === "ALL") {
      setStartDate("");
      setEndDate("");
    } else if (preset === "Q1_2024") {
      setStartDate("2024-01-01");
      setEndDate("2024-03-31");
    } else if (preset === "JAN_2024") {
      setStartDate("2024-01-01");
      setEndDate("2024-01-31");
    } else if (preset === "FEB_2024") {
      setStartDate("2024-02-01");
      setEndDate("2024-02-29");
    } else if (preset === "MAR_2024") {
      setStartDate("2024-03-01");
      setEndDate("2024-03-31");
    }
  };

  const fetchAnalytics = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    const params = {
      startDate: startDate || undefined,
      endDate: endDate || undefined,
    };

    try {
      const [
        summaryRes,
        trendsRes,
        svcRes,
        teamRes,
        projRes,
        allocRes,
        budgetsRes,
        alertsRes,
      ] = await Promise.all([
        getCostSummary(params),
        getMonthlyTrends(params),
        getServiceBreakdown({ ...params, limit: 8 }),
        getTeamBreakdown(params),
        getProjectBreakdown(params),
        allocationService.getAllocationSummary().catch(() => null),
        budgetService.listBudgets().catch(() => []),
        budgetService.getUnreadCount().catch(() => ({ unread_count: 0 })),
      ]);

      setSummary(summaryRes);
      setTrends(
        (Array.isArray(trendsRes) ? trendsRes : []).map((t) => ({
          ...t,
          total_spend: Number(t.total_spend ?? 0),
        }))
      );
      setServiceBreakdown(
        (Array.isArray(svcRes) ? svcRes : []).map((i) => ({
          ...i,
          spend: Number(i.spend ?? 0),
        }))
      );
      setTeamBreakdown(
        (Array.isArray(teamRes) ? teamRes : []).map((i) => ({
          ...i,
          spend: Number(i.spend ?? 0),
        }))
      );
      setProjectBreakdown(
        (Array.isArray(projRes) ? projRes : []).map((i) => ({
          ...i,
          spend: Number(i.spend ?? 0),
        }))
      );
      setAllocationSummary(allocRes);
      setBudgets(Array.isArray(budgetsRes) ? budgetsRes : []);
      setUnreadAlerts(alertsRes.unread_count ?? 0);
      setTeamPage(1);
      setProjectPage(1);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to load cost analytics.";
      setErrorMessage(message);
    } finally {
      setIsLoading(false);
    }
  }, [startDate, endDate]);

  useEffect(() => {
    void fetchAnalytics();
  }, [fetchAnalytics]);

  const momDelta = summary?.mom_percentage_change ?? 0;
  const isSpendIncrease = momDelta > 0;
  const isSpendDecrease = momDelta < 0;

  const criticalBudgets = budgets.filter((b) => b.status === "CRITICAL").length;
  const warningBudgets = budgets.filter((b) => b.status === "WARNING").length;
  const healthyBudgets = budgets.filter((b) => b.status === "OK").length;

  const activeBarData = barDimension === "service" ? serviceBreakdown : teamBreakdown.slice(0, 8);

  // Pagination helpers for breakdown tables
  const teamTotalPages = Math.max(1, Math.ceil(teamBreakdown.length / PAGE_SIZE));
  const safeTeamPage = Math.min(teamPage, teamTotalPages);
  const visibleTeams = showAllTeams
    ? teamBreakdown
    : teamBreakdown.slice((safeTeamPage - 1) * PAGE_SIZE, safeTeamPage * PAGE_SIZE);

  const projectTotalPages = Math.max(1, Math.ceil(projectBreakdown.length / PAGE_SIZE));
  const safeProjectPage = Math.min(projectPage, projectTotalPages);
  const visibleProjects = showAllProjects
    ? projectBreakdown
    : projectBreakdown.slice((safeProjectPage - 1) * PAGE_SIZE, safeProjectPage * PAGE_SIZE);

  const allocationRate = Number(allocationSummary?.allocation_percentage ?? 0);

  return (
    <div className="aurora-flush-page bg-white min-h-full">
      {/* Crisp Page Title Row */}
      <div className="px-5 sm:px-7 pt-6 pb-4 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-[22px] sm:text-2xl font-bold tracking-tight text-slate-900 m-0">
            Executive Spend Dashboard
          </h1>
          <p className="text-xs sm:text-sm text-slate-500 mt-1 mb-0">
            Multi-cloud spend analytics and cost allocation coverage
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <Link to="/costs" className="no-underline">
            <Button variant="outline" size="sm" leftIcon={<BarChart3 size={14} />}>
              Cost Explorer
            </Button>
          </Link>
          {canIngest && (
            <Link to="/import" className="no-underline">
              <Button variant="primary" size="sm" leftIcon={<UploadCloud size={14} />}>
                Ingest CSV
              </Button>
            </Link>
          )}
        </div>
      </div>

      {/* Dedicated Single-Row Timeframe & Date Filter Strip */}
      <div className="px-5 sm:px-7 py-2.5 bg-[#FAFBFD] border-y border-[#EAEEF4] flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3">
        <div
          className="inline-flex flex-wrap items-center gap-1 rounded-lg bg-[#EFF3F8] p-1 border border-[#E5EAF0] self-start"
          role="group"
          aria-label="Timeframe presets"
        >
          {(
            [
              ["ALL", "All Data"],
              ["Q1_2024", "Q1 2024 (Demo)"],
              ["JAN_2024", "Jan 2024"],
              ["FEB_2024", "Feb 2024"],
              ["MAR_2024", "Mar 2024"],
            ] as const
          ).map(([key, label]) => {
            const isActive = filterPreset === key;
            return (
              <button
                key={key}
                type="button"
                className={`px-2.5 py-1 rounded-md text-xs transition-all border-0 cursor-pointer ${
                  isActive
                    ? "active bg-white text-[#1B4332] font-semibold shadow-xs"
                    : "bg-transparent text-slate-600 hover:text-slate-900 font-medium"
                }`}
                onClick={() => applyPreset(key)}
              >
                {label}
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-500">
          <span className="font-medium text-slate-500 hidden sm:inline">Period:</span>
          <label htmlFor="start-date-input" className="sr-only">
            Filter start date
          </label>
          <input
            id="start-date-input"
            type="date"
            aria-label="Filter start date"
            className="h-8 rounded-md border border-[#E2E8F0] bg-white px-2.5 text-xs text-slate-700 outline-none focus:border-[#1B4332]"
            value={startDate}
            onChange={(e) => {
              setStartDate(e.target.value);
              setFilterPreset("CUSTOM");
            }}
          />
          <span className="text-slate-400">to</span>
          <label htmlFor="end-date-input" className="sr-only">
            Filter end date
          </label>
          <input
            id="end-date-input"
            type="date"
            aria-label="Filter end date"
            className="h-8 rounded-md border border-[#E2E8F0] bg-white px-2.5 text-xs text-slate-700 outline-none focus:border-[#1B4332]"
            value={endDate}
            onChange={(e) => {
              setEndDate(e.target.value);
              setFilterPreset("CUSTOM");
            }}
          />
        </div>
      </div>

      {errorMessage && (
        <div className="px-4 sm:px-7 pt-5">
          <ErrorState
            title="Failed to Load Dashboard Telemetry"
            message={errorMessage}
            onRetry={fetchAnalytics}
          />
        </div>
      )}

      {/* Row 1: Flush 4-Column Hairline KPI Strip (Aurora Image 1 Top Section) */}
      <section aria-label="Key Spend Metrics">
        <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 border-b border-[#EAEEF4] divide-y sm:divide-y-0 sm:divide-x divide-[#EAEEF4]">
          {/* KPI 1: Total Cloud Spend */}
          <div className="p-5 sm:p-6 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-slate-800">Total Cloud Spend</span>
              <span className="text-[11px] font-medium text-slate-400">
                {startDate || endDate ? "Filtered" : "All-time"}
              </span>
            </div>
            <div className="flex items-start gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-[#1B4332]/[0.08] border border-[#1B4332]/15 text-[#1B4332] flex items-center justify-center shrink-0">
                <Coins className="w-5 h-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                {isLoading ? (
                  <Skeleton width="125px" height="2rem" />
                ) : (
                  <div className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900 tabular-nums leading-tight">
                    {formatCurrency(summary?.total_expenditure, currencyCode)}
                  </div>
                )}
                <p className="text-xs text-slate-500 mt-1 mb-0">
                  Normalized in <span className="font-semibold text-slate-700">{currencyCode}</span>
                </p>
              </div>
            </div>
            <div className="pt-1">
              <Link
                to="/costs"
                className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-[#1B4332] no-underline transition-colors"
              >
                <span>See itemized</span>
                <span className="text-[#1B4332] font-semibold">Cost Explorer</span>
                <ArrowRight className="w-3 h-3 text-[#1B4332]" aria-hidden="true" />
              </Link>
            </div>
          </div>

          {/* KPI 2: Latest Month Spend */}
          <div className="p-5 sm:p-6 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-slate-800">Latest Month Spend</span>
              {!isLoading && summary && (
                <span
                  className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                    isSpendIncrease
                      ? "bg-rose-50 text-rose-700"
                      : isSpendDecrease
                        ? "bg-[#1B4332]/[0.08] text-[#1B4332]"
                        : "bg-slate-100 text-slate-600"
                  }`}
                >
                  {isSpendIncrease && <TrendingUp className="w-3 h-3" aria-hidden="true" />}
                  {isSpendDecrease && <TrendingDown className="w-3 h-3" aria-hidden="true" />}
                  {isSpendIncrease ? `+${momDelta}%` : `${momDelta}%`}
                </span>
              )}
            </div>
            <div className="flex items-start gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-amber-50 border border-amber-100/80 text-amber-600 flex items-center justify-center shrink-0">
                <Activity className="w-5 h-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                {isLoading ? (
                  <Skeleton width="125px" height="2rem" />
                ) : (
                  <div className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900 tabular-nums leading-tight">
                    {formatCurrency(summary?.current_month_expenditure, currencyCode)}
                  </div>
                )}
                <p className="text-xs text-slate-500 mt-1 mb-0">
                  Month-over-month velocity
                </p>
              </div>
            </div>
            <div className="pt-1">
              <Link
                to="/intelligence"
                className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-[#1B4332] no-underline transition-colors"
              >
                <span>See anomalies &amp;</span>
                <span className="text-[#1B4332] font-semibold">Cost Intelligence</span>
                <ArrowRight className="w-3 h-3 text-[#1B4332]" aria-hidden="true" />
              </Link>
            </div>
          </div>

          {/* KPI 3: Preceding Month Spend */}
          <div className="p-5 sm:p-6 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-slate-800">Preceding Month Spend</span>
              <span className="text-[11px] font-medium text-slate-400">Baseline</span>
            </div>
            <div className="flex items-start gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-[#1B4332]/[0.08] border border-[#1B4332]/15 text-[#1B4332] flex items-center justify-center shrink-0">
                <CheckCircle2 className="w-5 h-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                {isLoading ? (
                  <Skeleton width="125px" height="2rem" />
                ) : (
                  <div className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900 tabular-nums leading-tight">
                    {formatCurrency(summary?.previous_month_expenditure, currencyCode)}
                  </div>
                )}
                <p className="text-xs text-slate-500 mt-1 mb-0">
                  Prior billing cycle benchmark
                </p>
              </div>
            </div>
            <div className="pt-1">
              <Link
                to="/allocations"
                className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-[#1B4332] no-underline transition-colors"
              >
                <span>Review</span>
                <span className="text-[#1B4332] font-semibold">Allocation Rules</span>
                <ArrowRight className="w-3 h-3 text-[#1B4332]" aria-hidden="true" />
              </Link>
            </div>
          </div>

          {/* KPI 4: Platform Footprint */}
          <div className="p-5 sm:p-6 flex flex-col justify-between gap-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm font-semibold text-slate-800">Platform Footprint</span>
              <span className="text-[11px] font-medium text-slate-400">
                {summary?.active_cloud_accounts ?? 0} accts · {summary?.total_ingestion_batches ?? 0} batches
              </span>
            </div>
            <div className="flex items-start gap-3.5">
              <div className="w-10 h-10 rounded-xl bg-slate-100 border border-slate-200/80 text-slate-700 flex items-center justify-center shrink-0">
                <Layers className="w-5 h-5" aria-hidden="true" />
              </div>
              <div className="min-w-0">
                {isLoading ? (
                  <Skeleton width="90px" height="2rem" />
                ) : (
                  <div className="text-2xl sm:text-[26px] font-bold tracking-tight text-slate-900 tabular-nums leading-tight">
                    {summary?.total_cost_records ?? 0}
                  </div>
                )}
                <p className="text-xs text-slate-500 mt-1 mb-0">
                  Normalized billing line items
                </p>
              </div>
            </div>
            <div className="pt-1">
              <Link
                to={canIngest ? "/import" : "/budgets"}
                className="inline-flex items-center gap-1 text-xs font-medium text-slate-500 hover:text-[#1B4332] no-underline transition-colors"
              >
                <span>See all</span>
                <span className="text-[#1B4332] font-semibold">
                  {canIngest ? "Cloud Accounts" : "Budget Guardrails"}
                </span>
                <ArrowRight className="w-3 h-3 text-[#1B4332]" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Row 2: Two-Column Chart Grid with Interactive Metric Tabs (Aurora Image 1 Bottom) */}
      <section aria-label="Analytics Charts" className="grid grid-cols-1 xl:grid-cols-12 border-b border-[#EAEEF4]">
        {/* Left 7 cols: Tabbed Governance KPI Strip + Smooth Monthly Spend AreaChart */}
        <div className="xl:col-span-7 xl:border-r border-[#EAEEF4] flex flex-col">
          {/* Interactive Aurora-style Metric Tab Header */}
          <div className="grid grid-cols-2 sm:grid-cols-4 border-b border-[#EAEEF4]">
            <button
              type="button"
              onClick={() => setActiveChartTab("spend")}
              className={`text-left px-4 sm:px-5 py-4 bg-transparent border-0 border-b-2 cursor-pointer transition-colors ${
                activeChartTab === "spend"
                  ? "border-[#1B4332] bg-[#1B4332]/[0.02]"
                  : "border-transparent hover:bg-slate-50"
              }`}
            >
              <span
                className={`block text-xs font-semibold ${
                  activeChartTab === "spend" ? "text-[#1B4332]" : "text-slate-500"
                }`}
              >
                Monthly Trend
              </span>
              <span className="block mt-1 text-base sm:text-[17px] font-bold text-slate-900 tabular-nums break-words">
                {formatCurrency(summary?.total_expenditure, currencyCode)}
              </span>
            </button>

            <button
              type="button"
              onClick={() => setActiveChartTab("allocation")}
              className={`text-left px-4 sm:px-5 py-4 bg-transparent border-0 border-b-2 cursor-pointer transition-colors ${
                activeChartTab === "allocation"
                  ? "border-[#1B4332] bg-[#1B4332]/[0.02]"
                  : "border-transparent hover:bg-slate-50"
              }`}
            >
              <span
                className={`block text-xs font-semibold ${
                  activeChartTab === "allocation" ? "text-[#1B4332]" : "text-slate-500"
                }`}
              >
                Cost Allocation Rate
              </span>
              <span className="block mt-1 text-base sm:text-[17px] font-bold text-slate-900 tabular-nums">
                {allocationRate}%
              </span>
            </button>

            <button
              type="button"
              onClick={() => setActiveChartTab("unallocated")}
              className={`text-left px-4 sm:px-5 py-4 bg-transparent border-0 border-b-2 cursor-pointer transition-colors ${
                activeChartTab === "unallocated"
                  ? "border-[#1B4332] bg-[#1B4332]/[0.02]"
                  : "border-transparent hover:bg-slate-50"
              }`}
            >
              <span
                className={`block text-xs font-semibold ${
                  activeChartTab === "unallocated" ? "text-[#1B4332]" : "text-slate-500"
                }`}
              >
                Unallocated Residual
              </span>
              <span className="block mt-1 text-base sm:text-[17px] font-bold text-slate-900 tabular-nums break-words">
                {formatCurrency(allocationSummary?.total_unallocated_amount, currencyCode)}
              </span>
            </button>

            <button
              type="button"
              onClick={() => setActiveChartTab("budgets")}
              className={`text-left px-4 sm:px-5 py-4 bg-transparent border-0 border-b-2 cursor-pointer transition-colors ${
                activeChartTab === "budgets"
                  ? "border-[#1B4332] bg-[#1B4332]/[0.02]"
                  : "border-transparent hover:bg-slate-50"
              }`}
            >
              <span
                className={`block text-xs font-semibold ${
                  activeChartTab === "budgets" ? "text-[#1B4332]" : "text-slate-500"
                }`}
              >
                Active Budgets ({budgets.length})
              </span>
              <span className="block mt-1 text-base sm:text-[17px] font-bold tabular-nums">
                {criticalBudgets > 0 ? (
                  <span className="text-rose-600">{criticalBudgets} Breached</span>
                ) : warningBudgets > 0 ? (
                  <span className="text-amber-600">{warningBudgets} Warning</span>
                ) : (
                  <span className="text-[#1B4332]">All Healthy</span>
                )}
              </span>
            </button>
          </div>

          {/* Primary Chart / Governance View Body */}
          <div className="p-5 sm:p-6 flex-1 flex flex-col">
            <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
              <div>
                <h2 className="text-sm font-semibold text-slate-900 m-0">
                  {activeChartTab === "spend" && "Monthly Expenditure Trend"}
                  {activeChartTab === "allocation" && "Cost Attribution Coverage"}
                  {activeChartTab === "unallocated" && "Unallocated Spend Inspection"}
                  {activeChartTab === "budgets" && "Budget Guardrails & Alert Center"}
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 mb-0">
                  {activeChartTab === "spend" && "Multi-cloud normalized monthly trajectory"}
                  {activeChartTab === "allocation" &&
                    `${formatCurrency(allocationSummary?.total_allocated_amount, currencyCode)} mapped across teams & projects`}
                  {activeChartTab === "unallocated" &&
                    "Remaining residual requiring tag rules or manual split assignment"}
                  {activeChartTab === "budgets" &&
                    `${healthyBudgets} healthy budgets · ${unreadAlerts} unread alert notification${unreadAlerts === 1 ? "" : "s"}`}
                </p>
              </div>

              {activeChartTab === "spend" && (
                <div className="flex items-center gap-3 text-xs text-slate-500">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-3 h-0.5 bg-[#1B4332] inline-block rounded" />
                    Actual Spend ({currencyCode})
                  </span>
                </div>
              )}

              {activeChartTab !== "spend" && (
                <Link
                  to={activeChartTab === "budgets" ? "/budgets" : "/allocations"}
                  className="text-xs font-semibold text-[#1B4332] hover:underline no-underline"
                >
                  Open Full View →
                </Link>
              )}
            </div>

            {activeChartTab === "spend" ? (
              <div className="w-full h-[270px]">
                {isLoading ? (
                  <div className="h-full flex items-center justify-center">
                    <Skeleton width="100%" height="240px" />
                  </div>
                ) : trends.length === 0 ? (
                  <EmptyState
                    title="No Spending Records"
                    description="No cost records available in the selected date range."
                  />
                ) : (
                  <ResponsiveContainer width="100%" height="100%">
                    <AreaChart data={trends} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
                      <defs>
                        <linearGradient id="nomosSpendFill" x1="0" y1="0" x2="0" y2="1">
                          <stop offset="5%" stopColor="#1B4332" stopOpacity={0.14} />
                          <stop offset="95%" stopColor="#1B4332" stopOpacity={0.01} />
                        </linearGradient>
                      </defs>
                      <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F6" vertical={false} />
                      <XAxis
                        dataKey="billing_month"
                        stroke="#94A3B8"
                        fontSize={12}
                        tickLine={false}
                        axisLine={{ stroke: "#EAEEF4" }}
                      />
                      <YAxis
                        stroke="#94A3B8"
                        fontSize={12}
                        tickLine={false}
                        axisLine={false}
                        tickFormatter={formatCompactAxis}
                      />
                      <Tooltip
                        formatter={(val: number) => [formatCurrency(val, currencyCode), "Total Spend"]}
                        labelFormatter={(label: string) => `Billing Month: ${label}`}
                        contentStyle={{
                          backgroundColor: "#ffffff",
                          borderColor: "#EAEEF4",
                          borderRadius: "10px",
                          boxShadow: "0 8px 20px -4px rgba(15, 23, 42, 0.08)",
                          fontSize: "12px",
                        }}
                      />
                      <Area
                        type="monotone"
                        dataKey="total_spend"
                        name={`Total Spend (${currencyCode})`}
                        stroke="#1B4332"
                        strokeWidth={2.4}
                        fillOpacity={1}
                        fill="url(#nomosSpendFill)"
                        dot={{ r: 3.5, fill: "#1B4332", strokeWidth: 2, stroke: "#FFFFFF" }}
                        activeDot={{ r: 5.5, fill: "#143326" }}
                      />
                    </AreaChart>
                  </ResponsiveContainer>
                )}
              </div>
            ) : activeChartTab === "budgets" ? (
              <div className="space-y-3 my-auto">
                {budgets.length === 0 ? (
                  <EmptyState
                    title="No Monthly Budgets Configured"
                    description="Create organization, team, or project budgets to monitor spend thresholds."
                  />
                ) : (
                  budgets.slice(0, 4).map((b) => {
                    const pct = Math.min(100, Math.round(Number(b.utilization_percent ?? 0)));
                    return (
                      <div key={b.id} className="rounded-xl border border-[#EAEEF4] p-3.5 bg-[#FAFBFD]">
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="font-semibold text-slate-800 truncate">{b.name}</span>
                          <Badge
                            variant={
                              b.status === "CRITICAL"
                                ? "destructive"
                                : b.status === "WARNING"
                                  ? "warning"
                                  : "success"
                            }
                            size="sm"
                          >
                            {b.utilization_percent}%
                          </Badge>
                        </div>
                        <div className="w-full h-2 rounded-full bg-slate-200 mt-2 overflow-hidden">
                          <div
                            className={`h-full rounded-full ${
                              b.status === "CRITICAL"
                                ? "bg-rose-500"
                                : b.status === "WARNING"
                                  ? "bg-amber-500"
                                  : "bg-emerald-500"
                            }`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                        <div className="flex justify-between text-[11px] text-slate-500 mt-1.5">
                          <span>Actual: {formatCurrency(b.current_spend, currencyCode)}</span>
                          <span>Limit: {formatCurrency(b.amount, currencyCode)}</span>
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            ) : (
              <div className="space-y-4 my-auto">
                <div className="rounded-xl border border-[#EAEEF4] bg-[#FAFBFD] p-5 space-y-3">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500">
                      Allocation Coverage Progress
                    </span>
                    <span className="text-base font-bold text-slate-900 tabular-nums">
                      {allocationRate}%
                    </span>
                  </div>
                  <div className="w-full h-3 rounded-full bg-slate-200 overflow-hidden">
                    <div
                      className="h-full rounded-full bg-[#1B4332]"
                      style={{ width: `${Math.min(100, allocationRate)}%` }}
                    />
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
                    <div className="rounded-lg bg-white border border-[#EAEEF4] p-3">
                      <span className="text-[11px] font-medium text-slate-500 block">
                        Allocated Spend
                      </span>
                      <span className="text-base font-bold text-[#1B4332] tabular-nums">
                        {formatCurrency(allocationSummary?.total_allocated_amount, currencyCode)}
                      </span>
                    </div>
                    <div className="rounded-lg bg-white border border-[#EAEEF4] p-3">
                      <span className="text-[11px] font-medium text-slate-500 block">
                        Unallocated Residual
                      </span>
                      <span className="text-base font-bold text-amber-700 tabular-nums">
                        {formatCurrency(allocationSummary?.total_unallocated_amount, currencyCode)}
                      </span>
                    </div>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <Link to="/allocations" className="no-underline">
                    <Button variant="primary" size="sm">
                      Inspect &amp; Run Allocation Engine
                    </Button>
                  </Link>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right 5 cols: Top Cloud Services / Teams BarChart (Aurora Image 1 Bottom-Right) */}
        <div className="xl:col-span-5 p-5 sm:p-6 flex flex-col">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-4">
            <div>
              <h2 className="text-base font-bold text-slate-900 m-0">
                {barDimension === "service" ? "Spend by Cloud Service" : "Spend by Team"}
              </h2>
              <p className="text-xs text-slate-500 mt-0.5 mb-0">
                {barDimension === "service"
                  ? "Distribution across major cloud services"
                  : "Top organizational teams by cost share"}
              </p>
            </div>

            <select
              aria-label="Breakdown chart dimension"
              value={barDimension}
              onChange={(e) => setBarDimension(e.target.value as BreakdownChartMode)}
              className="rounded-lg border border-[#EAEEF4] bg-[#F8FAFC] text-xs font-semibold text-slate-700 px-3 py-1.5 outline-none cursor-pointer"
            >
              <option value="service">By Cloud Service</option>
              <option value="team">By Team</option>
            </select>
          </div>

          <div className="w-full h-[290px] my-auto">
            {isLoading ? (
              <div className="h-full flex items-center justify-center">
                <Skeleton width="100%" height="240px" />
              </div>
            ) : activeBarData.length === 0 ? (
              <EmptyState
                title="No Breakdown Data"
                description="No cloud expenditure items registered in this billing timeframe."
              />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={activeBarData} margin={{ top: 10, right: 10, left: 0, bottom: 28 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#EEF2F6" vertical={false} />
                  <XAxis
                    dataKey="label"
                    stroke="#94A3B8"
                    angle={-22}
                    textAnchor="end"
                    interval={0}
                    height={36}
                    fontSize={11}
                    tickLine={false}
                    axisLine={{ stroke: "#EAEEF4" }}
                  />
                  <YAxis
                    stroke="#94A3B8"
                    fontSize={12}
                    tickLine={false}
                    axisLine={false}
                    tickFormatter={formatCompactAxis}
                  />
                  <Tooltip
                    formatter={(val: number, _name: string, props: { payload?: SpendingBreakdownItem }) => [
                      `${formatCurrency(val, currencyCode)} (${props.payload?.percentage ?? 0}%)`,
                      barDimension === "service" ? "Service Spend" : "Team Spend",
                    ]}
                    contentStyle={{
                      backgroundColor: "#ffffff",
                      borderColor: "#EAEEF4",
                      borderRadius: "10px",
                      boxShadow: "0 8px 20px -4px rgba(15, 23, 42, 0.08)",
                      fontSize: "12px",
                    }}
                  />
                  <Bar
                    dataKey="spend"
                    name="Spend Amount"
                    fill="#1B4332"
                    fillOpacity={0.82}
                    radius={[6, 6, 0, 0]}
                    maxBarSize={42}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </section>

      {/* Compact Governance Summary Strip (Accessible status overview) */}
      <section
        aria-label="FinOps Allocation & Budget Health"
        className="px-4 sm:px-7 py-4 bg-[#FAFBFD] border-b border-[#EAEEF4] flex flex-wrap items-center justify-between gap-3 text-xs"
      >
        <div className="flex flex-wrap items-center gap-4">
          <div className="flex items-center gap-1.5 text-slate-600">
            <ShieldAlert className="w-4 h-4 text-[#1B4332]" aria-hidden="true" />
            <span className="font-semibold text-slate-800">FinOps Allocation &amp; Budget Health:</span>
          </div>
          <span className="text-slate-600">
            Allocated: <strong className="text-slate-900">{allocationRate}%</strong>
          </span>
          <span className="text-slate-600">
            Alert Notifications:{" "}
            <strong className={unreadAlerts > 0 ? "text-rose-600" : "text-slate-900"}>
              {unreadAlerts} Unread
            </strong>
          </span>
        </div>

        <div className="flex items-center gap-3">
          <Link to="/allocations" className="font-semibold text-[#1B4332] hover:underline no-underline">
            Manage Allocations
          </Link>
          <span className="text-slate-300">|</span>
          <Link to="/budgets?tab=alerts" className="font-semibold text-[#1B4332] hover:underline no-underline">
            Open Alert Center
          </Link>
        </div>
      </section>

      {/* Row 3: Aurora-style Hairline Breakdown Tables with Pagination (Image 2 Style) */}
      <section className="px-4 sm:px-7 py-6 space-y-6">
        <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
          {/* Department & Team Allocation Table */}
          <div className="rounded-xl border border-[#EAEEF4] bg-white overflow-hidden flex flex-col">
            <div className="px-5 py-4 border-b border-[#EAEEF4] flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-slate-900 m-0">
                  Department &amp; Team Allocation
                </h2>
                <p className="text-xs text-slate-500 mt-0.5 mb-0">
                  Expenditure attributed to organizational cost centers
                </p>
              </div>
              <Badge variant="secondary" size="sm">
                Organizational
              </Badge>
            </div>

            <div className="overflow-x-auto flex-1">
              <table className="w-full text-left border-collapse text-sm" aria-label="Team spend breakdown">
                <thead>
                  <tr className="border-b border-[#EAEEF4] bg-[#FAFBFD] text-xs font-semibold text-slate-500">
                    <th className="py-3 px-4 w-10">#</th>
                    <th className="py-3 px-4">Department / Team</th>
                    <th className="py-3 px-4">Cost Center</th>
                    <th className="py-3 px-4 text-right">Spend ({currencyCode})</th>
                    <th className="py-3 px-4 text-right">Share</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {isLoading ? (
                    <tr>
                      <td colSpan={5} className="text-center p-6 text-slate-400">
                        Loading team allocations...
                      </td>
                    </tr>
                  ) : visibleTeams.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="text-center p-6 text-slate-400">
                        No team data available.
                      </td>
                    </tr>
                  ) : (
                    visibleTeams.map((item, idx) => {
                      const rank = showAllTeams ? idx + 1 : (safeTeamPage - 1) * PAGE_SIZE + idx + 1;
                      return (
                        <tr key={item.key} className="hover:bg-[#FAFBFD] transition-colors">
                          <td className="py-3.5 px-4 text-slate-400 text-xs tabular-nums">{rank}</td>
                          <td className="py-3.5 px-4 font-semibold text-slate-900">{item.label}</td>
                          <td className="py-3.5 px-4">
                            <code className="text-xs bg-slate-100 text-slate-600 px-2 py-0.5 rounded-md border border-slate-200/80">
                              {item.secondary_label || "—"}
                            </code>
                          </td>
                          <td className="py-3.5 px-4 text-right font-semibold text-slate-800 tabular-nums">
                            {formatCurrency(item.spend, currencyCode)}
                          </td>
                          <td className="py-3.5 px-4 text-right">
                            <span className="inline-flex items-center rounded-full bg-[#1B4332]/[0.07] text-[#1B4332] border border-[#1B4332]/15 px-2.5 py-0.5 text-xs font-semibold tabular-nums">
                              {item.percentage}%
                            </span>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {teamBreakdown.length > 0 && (
              <div className="px-4 py-3 border-t border-[#EAEEF4] bg-[#FAFBFD] flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <div className="flex items-center gap-2">
                  <span>
                    Showing {showAllTeams ? 1 : (safeTeamPage - 1) * PAGE_SIZE + 1}–
                    {showAllTeams
                      ? teamBreakdown.length
                      : Math.min(safeTeamPage * PAGE_SIZE, teamBreakdown.length)}{" "}
                    of {teamBreakdown.length} items
                  </span>
                  {teamBreakdown.length > PAGE_SIZE && (
                    <button
                      type="button"
                      onClick={() => setShowAllTeams((prev) => !prev)}
                      className="text-[#1B4332] font-semibold bg-transparent border-0 p-0 cursor-pointer hover:underline"
                    >
                      {showAllTeams ? "Show paged" : "View all"}
                    </button>
                  )}
                </div>

                {!showAllTeams && teamTotalPages > 1 && (
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      disabled={safeTeamPage <= 1}
                      onClick={() => setTeamPage((p) => Math.max(1, p - 1))}
                      className="text-slate-600 font-medium bg-transparent border-0 p-0 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed hover:text-slate-900"
                    >
                      ‹ Previous
                    </button>
                    <button
                      type="button"
                      disabled={safeTeamPage >= teamTotalPages}
                      onClick={() => setTeamPage((p) => Math.min(teamTotalPages, p + 1))}
                      className="text-[#1B4332] font-semibold bg-transparent border-0 p-0 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed hover:text-[#143326]"
                    >
                      Next ›
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Project Cost Allocation Table */}
          <div className="rounded-xl border border-[#EAEEF4] bg-white overflow-hidden flex flex-col">
            <div className="px-5 py-4 border-b border-[#EAEEF4] flex items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-bold text-slate-900 m-0">Project Cost Allocation</h2>
                <p className="text-xs text-slate-500 mt-0.5 mb-0">
                  Expenditure mapped to tracked engineering projects
                </p>
              </div>
              <Badge variant="secondary" size="sm">
                Allocated Projects
              </Badge>
            </div>

            <div className="overflow-x-auto flex-1">
              <table className="w-full text-left border-collapse text-sm" aria-label="Project spend breakdown">
                <thead>
                  <tr className="border-b border-[#EAEEF4] bg-[#FAFBFD] text-xs font-semibold text-slate-500">
                    <th className="py-3 px-4 w-10">#</th>
                    <th className="py-3 px-4">Project Name</th>
                    <th className="py-3 px-4">Owner Team</th>
                    <th className="py-3 px-4 text-right">Spend ({currencyCode})</th>
                    <th className="py-3 px-4 text-right">Share</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F1F5F9]">
                  {isLoading ? (
                    <tr>
                      <td colSpan={5} className="text-center p-6 text-slate-400">
                        Loading project breakdown...
                      </td>
                    </tr>
                  ) : visibleProjects.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="text-center p-6 text-slate-400">
                        No project allocations configured yet. Unallocated spend is tracked in teams.
                      </td>
                    </tr>
                  ) : (
                    visibleProjects.map((item, idx) => {
                      const rank = showAllProjects
                        ? idx + 1
                        : (safeProjectPage - 1) * PAGE_SIZE + idx + 1;
                      return (
                        <tr key={item.key} className="hover:bg-[#FAFBFD] transition-colors">
                          <td className="py-3.5 px-4 text-slate-400 text-xs tabular-nums">{rank}</td>
                          <td className="py-3.5 px-4 font-semibold text-slate-900">{item.label}</td>
                          <td className="py-3.5 px-4 text-slate-600 text-xs">
                            {item.secondary_label || "—"}
                          </td>
                          <td className="py-3.5 px-4 text-right font-semibold text-slate-800 tabular-nums">
                            {formatCurrency(item.spend, currencyCode)}
                          </td>
                          <td className="py-3.5 px-4 text-right">
                            <span className="inline-flex items-center rounded-full bg-slate-100 text-slate-700 border border-slate-200/80 px-2.5 py-0.5 text-xs font-semibold tabular-nums">
                              {item.percentage}%
                            </span>
                          </td>
                        </tr>
                      );
                    })
                  )}
                </tbody>
              </table>
            </div>

            {projectBreakdown.length > 0 && (
              <div className="px-4 py-3 border-t border-[#EAEEF4] bg-[#FAFBFD] flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500">
                <div className="flex items-center gap-2">
                  <span>
                    Showing {showAllProjects ? 1 : (safeProjectPage - 1) * PAGE_SIZE + 1}–
                    {showAllProjects
                      ? projectBreakdown.length
                      : Math.min(safeProjectPage * PAGE_SIZE, projectBreakdown.length)}{" "}
                    of {projectBreakdown.length} items
                  </span>
                  {projectBreakdown.length > PAGE_SIZE && (
                    <button
                      type="button"
                      onClick={() => setShowAllProjects((prev) => !prev)}
                      className="text-[#1B4332] font-semibold bg-transparent border-0 p-0 cursor-pointer hover:underline"
                    >
                      {showAllProjects ? "Show paged" : "View all"}
                    </button>
                  )}
                </div>

                {!showAllProjects && projectTotalPages > 1 && (
                  <div className="flex items-center gap-3">
                    <button
                      type="button"
                      disabled={safeProjectPage <= 1}
                      onClick={() => setProjectPage((p) => Math.max(1, p - 1))}
                      className="text-slate-600 font-medium bg-transparent border-0 p-0 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed hover:text-slate-900"
                    >
                      ‹ Previous
                    </button>
                    <button
                      type="button"
                      disabled={safeProjectPage >= projectTotalPages}
                      onClick={() => setProjectPage((p) => Math.min(projectTotalPages, p + 1))}
                      className="text-[#1B4332] font-semibold bg-transparent border-0 p-0 cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed hover:text-[#143326]"
                    >
                      Next ›
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Row 4: Neutral Action Banner with Restrained Brand CTA */}
        <div className="rounded-2xl border border-[#EAEEF4] bg-[#FAFBFD] px-6 py-8 sm:py-9 text-center flex flex-col items-center justify-center gap-4">
          <div className="max-w-xl space-y-1.5">
            <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 m-0">
              Audit &amp; Govern Every Cloud Dollar
            </h2>
            <p className="text-xs sm:text-sm text-slate-600 m-0">
              Ingest AWS &amp; Azure exports, execute tag-based cost attribution, and detect spending anomalies across {organization?.name ?? "your workspace"}.
            </p>
          </div>
          <div className="flex flex-wrap items-center justify-center gap-3">
            <Link
              to={canIngest ? "/import" : "/costs"}
              className="inline-flex items-center gap-2 rounded-lg bg-[#1B4332] hover:bg-[#143326] text-white text-xs sm:text-sm font-semibold px-5 py-2.5 no-underline transition-colors"
            >
              {canIngest ? <UploadCloud className="w-4 h-4" /> : <BarChart3 className="w-4 h-4" />}
              <span>{canIngest ? "Ingest Billing CSV" : "Browse Cost Explorer"}</span>
            </Link>
            <Link
              to="/allocations"
              className="inline-flex items-center gap-2 rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-slate-800 text-xs sm:text-sm font-semibold px-5 py-2.5 no-underline transition-colors"
            >
              <span>Configure Allocation Rules</span>
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
};
