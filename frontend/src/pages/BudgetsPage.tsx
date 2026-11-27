/**
 * Budget Management & Alert Center Page.
 * Implements hierarchical monthly budgets (Org, Team, Project), stored procedure
 * evaluation, alert center, and acknowledgement workflow.
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.3, §10.3, §12.4, §14.3, §16 #29–35).
 * Enterprise FinOps Redesign.
 */

import React, { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import {
  Bell,
  CheckCircle2,
  Clock,
  Edit2,
  FolderKanban,
  Plus,
  Target,
  Trash2,
  Users,
  Zap,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Alert as DSAlert,
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Dialog,
  EmptyState,
  Input,
  PageHeader,
  Select,
} from "../design-system";
import { budgetService } from "../services/budget";
import { projectService } from "../services/project";
import type { Alert, Budget, CreateBudgetPayload } from "../types/budget";
import type { Project, Team } from "../types/project";

export const BudgetsPage: React.FC = () => {
  const { role } = useAuth();
  const [searchParams] = useSearchParams();
  const canManage =
    role === "OWNER" || role === "ADMIN" || role === "SYSTEM_ADMIN" || role === "FINOPS_MANAGER";

  // Tab navigation
  const [activeTab, setActiveTab] = useState<"budgets" | "alerts">(
    searchParams.get("tab") === "alerts" ? "alerts" : "budgets"
  );

  useEffect(() => {
    const tabParam = searchParams.get("tab");
    if (tabParam === "alerts" || tabParam === "budgets") {
      setActiveTab(tabParam);
    }
  }, [searchParams]);

  // State: Budgets
  const [budgets, setBudgets] = useState<Budget[]>([]);
  const [budgetsLoading, setBudgetsLoading] = useState(false);
  const [budgetError, setBudgetError] = useState<string | null>(null);

  // State: Alerts
  const [alerts, setAlerts] = useState<Alert[]>([]);
  const [alertsLoading, setAlertsLoading] = useState(false);
  const [alertFilterAck, setAlertFilterAck] = useState<boolean | undefined>(undefined);
  const [unreadCount, setUnreadCount] = useState(0);

  // Reference data
  const [teams, setTeams] = useState<Team[]>([]);
  const [projects, setProjects] = useState<Project[]>([]);

  // Modals & Evaluation
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [editingBudgetId, setEditingBudgetId] = useState<string | null>(null);
  const [isEvaluating, setIsEvaluating] = useState(false);
  const [evalResult, setEvalResult] = useState<string | null>(null);

  // Form state
  const [budgetForm, setBudgetForm] = useState<CreateBudgetPayload>({
    name: "",
    scope: "ORGANIZATION",
    team_id: null,
    project_id: null,
    amount: 1000,
    alert_threshold_percent: 80,
  });

  useEffect(() => {
    projectService.listTeams().then(setTeams).catch(console.error);
    projectService.listProjects().then(setProjects).catch(console.error);
    refreshUnreadCount();
  }, []);

  useEffect(() => {
    if (activeTab === "budgets") {
      loadBudgets();
    } else if (activeTab === "alerts") {
      loadAlerts();
    }
  }, [activeTab, alertFilterAck]);

  const refreshUnreadCount = async () => {
    try {
      const res = await budgetService.getUnreadCount();
      setUnreadCount(res.unread_count);
    } catch (err: unknown) {
      console.error(err);
    }
  };

  const loadBudgets = async () => {
    setBudgetsLoading(true);
    setBudgetError(null);
    try {
      const data = await budgetService.listBudgets();
      setBudgets(data);
    } catch (err: unknown) {
      setBudgetError(err instanceof Error ? err.message : "Failed to load budgets");
    } finally {
      setBudgetsLoading(false);
    }
  };

  const loadAlerts = async () => {
    setAlertsLoading(true);
    try {
      const res = await budgetService.listAlerts({
        is_acknowledged: alertFilterAck,
        page_size: 50,
      });
      setAlerts(res.items);
      refreshUnreadCount();
    } catch (err: unknown) {
      console.error(err);
    } finally {
      setAlertsLoading(false);
    }
  };

  const handleOpenCreateBudget = () => {
    setEditingBudgetId(null);
    setBudgetForm({
      name: "",
      scope: "ORGANIZATION",
      team_id: null,
      project_id: null,
      amount: 1000,
      alert_threshold_percent: 80,
    });
    setIsCreateModalOpen(true);
  };

  const handleOpenEditBudget = (b: Budget) => {
    setEditingBudgetId(b.id);
    setBudgetForm({
      name: b.name,
      scope: b.scope,
      team_id: b.team_id,
      project_id: b.project_id,
      amount: Number(b.amount),
      alert_threshold_percent: b.alert_threshold_percent,
    });
    setIsCreateModalOpen(true);
  };

  const handleSaveBudget = async (e: React.FormEvent) => {
    e.preventDefault();
    setBudgetError(null);
    try {
      if (editingBudgetId) {
        await budgetService.updateBudget(editingBudgetId, {
          name: budgetForm.name,
          amount: budgetForm.amount,
          alert_threshold_percent: budgetForm.alert_threshold_percent,
        });
      } else {
        await budgetService.createBudget(budgetForm);
      }
      setIsCreateModalOpen(false);
      try {
        const evalRes = await budgetService.evaluateBudgets();
        if (evalRes.alerts_generated > 0) {
          setEvalResult(
            `Evaluated ${evalRes.budgets_evaluated} active budgets. Released ${evalRes.alerts_generated} new alert(s).`
          );
          window.dispatchEvent(
            new CustomEvent("nomos:alerts-updated", {
              detail: { releasedCount: evalRes.alerts_generated },
            })
          );
        }
        if (activeTab === "alerts") loadAlerts();
      } catch {
        // Ignore auto-evaluate error cleanly
      }
      loadBudgets();
      refreshUnreadCount();
    } catch (err: unknown) {
      setBudgetError(err instanceof Error ? err.message : "Failed to save budget");
    }
  };

  const handleDeleteBudget = async (budgetId: string) => {
    if (!window.confirm("Are you sure you want to delete this budget?")) return;
    try {
      await budgetService.deleteBudget(budgetId);
      loadBudgets();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to delete budget");
    }
  };

  const handleEvaluateBudgets = async () => {
    setIsEvaluating(true);
    setEvalResult(null);
    try {
      const res = await budgetService.evaluateBudgets();
      const countRes = await budgetService.getUnreadCount().catch(() => ({ unread_count: unreadCount }));
      const latestUnread = countRes?.unread_count ?? unreadCount;
      setUnreadCount(latestUnread);

      if (res.alerts_generated > 0) {
        setEvalResult(
          `Evaluated ${res.budgets_evaluated} active budgets. Released ${res.alerts_generated} new alert${res.alerts_generated === 1 ? "" : "s"}.`
        );
        window.dispatchEvent(
          new CustomEvent("nomos:alerts-updated", {
            detail: { releasedCount: res.alerts_generated },
          })
        );
      } else if (latestUnread > 0) {
        setEvalResult(
          `Evaluated ${res.budgets_evaluated} active budgets. All threshold breaches are already active (${latestUnread} unread alert${latestUnread === 1 ? "" : "s"} in Notifications).`
        );
        window.dispatchEvent(new Event("nomos:alerts-updated"));
      } else {
        setEvalResult(
          `Evaluated ${res.budgets_evaluated} active budgets. All budgets are within threshold (0 alerts).`
        );
        window.dispatchEvent(new Event("nomos:alerts-updated"));
      }
      loadBudgets();
      if (activeTab === "alerts") loadAlerts();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Stored procedure evaluation failed");
    } finally {
      setIsEvaluating(false);
    }
  };

  const handleAcknowledgeAlert = async (alertId: string) => {
    try {
      await budgetService.acknowledgeAlert(alertId);
      loadAlerts();
      refreshUnreadCount();
      window.dispatchEvent(new Event("nomos:alerts-updated"));
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to acknowledge alert");
    }
  };

  return (
    <div className="budgets-page page-container space-y-6">
      {/* Header */}
      <PageHeader
        tag="Financial Governance & Thresholds"
        title="Budget Management & Alert Center"
        subtitle="Configure monthly spending limits across Organization, Team, and Project scopes. Evaluate spend atomically via stored procedure proc_evaluate_budgets."
        actions={
          canManage ? (
            <div className="flex flex-wrap gap-2 header-actions">
              <Button
                variant="primary"
                size="sm"
                disabled={isEvaluating}
                isLoading={isEvaluating}
                onClick={handleEvaluateBudgets}
                leftIcon={<Zap className="w-4 h-4" />}
              >
                {isEvaluating ? "Evaluating..." : "Evaluate Budgets Now"}
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={handleOpenCreateBudget}
                leftIcon={<Plus className="w-4 h-4" />}
              >
                New Monthly Budget
              </Button>
            </div>
          ) : undefined
        }
      />

      {evalResult && (
        <div className="alert-success" role="status">
          <DSAlert variant="success" title="Evaluation Executed">
            {evalResult}
          </DSAlert>
        </div>
      )}

      {/* Tabs */}
      <div className="tab-nav flex flex-wrap items-center gap-1 sm:gap-2 border-b border-slate-200">
        <button
          type="button"
          className={`tab-btn flex items-center gap-2 px-3 sm:px-4 py-2.5 text-xs sm:text-sm font-medium border-b-2 transition-colors ${
            activeTab === "budgets"
              ? "active border-[#1B4332] text-[#1B4332] font-semibold"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
          onClick={() => setActiveTab("budgets")}
        >
          <Target className="w-4 h-4 shrink-0" />
          <span>Monthly Budgets</span>
          <Badge variant="secondary" size="sm" className="ml-1">
            {budgets.length}
          </Badge>
        </button>
        <button
          type="button"
          className={`tab-btn flex items-center gap-2 px-3 sm:px-4 py-2.5 text-xs sm:text-sm font-medium border-b-2 transition-colors ${
            activeTab === "alerts"
              ? "active border-[#1B4332] text-[#1B4332] font-semibold"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
          onClick={() => setActiveTab("alerts")}
        >
          <Bell className="w-4 h-4 shrink-0" />
          <span>Alert Center</span>
          {unreadCount > 0 && (
            <Badge variant="destructive" size="sm" className="badge-alert-count ml-1">
              {unreadCount}
            </Badge>
          )}
        </button>
      </div>

      {/* Tab 1: Budgets */}
      {activeTab === "budgets" && (
        <div className="tab-content space-y-4">
          {budgetsLoading ? (
            <div className="p-8 text-center text-xs text-slate-400">Loading monthly budgets...</div>
          ) : budgetError ? (
            <div className="alert-error" role="alert">
              <DSAlert variant="destructive">{budgetError}</DSAlert>
            </div>
          ) : budgets.length === 0 ? (
            <EmptyState
              title="No Monthly Budgets Configured"
              description="Set spending targets for your organization, teams, or projects to monitor burn rate and trigger alerts."
              action={
                canManage ? (
                  <Button variant="primary" size="sm" onClick={handleOpenCreateBudget} leftIcon={<Plus className="w-4 h-4" />}>
                    Create First Budget
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <div className="budgets-grid grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-5">
              {budgets.map((b) => {
                const util = Number(b.utilization_percent);
                const progressWidth = Math.min(util, 100);
                const isOverBudget = util >= 100;
                const isWarning = util >= b.alert_threshold_percent && !isOverBudget;
                const statusStr = b.status || "OK";

                return (
                  <Card
                    key={b.id}
                    className={`budget-card transition-all ${
                      isOverBudget
                        ? "border-rose-300 bg-rose-50/10"
                        : isWarning
                        ? "border-amber-300 bg-amber-50/10"
                        : "border-[#EAEEF4] bg-white"
                    }`}
                  >
                    <CardHeader className="p-5 pb-3">
                      <div className="flex items-start justify-between gap-2">
                        <div className="space-y-1 min-w-0">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <Badge variant="secondary" size="sm" className="scope-badge font-mono">
                              {b.scope}
                            </Badge>
                            <span className="revision-tag text-[10px] text-slate-400 font-mono">
                              Rev #{b.revision}
                            </span>
                          </div>
                          <h3 className="budget-name text-base font-bold text-slate-900 mt-1 break-words">
                            {b.name}
                          </h3>
                          <div className="min-h-[1.25rem]">
                            {b.scope === "TEAM" ? (
                              <span className="target-label text-xs text-slate-500 flex items-center gap-1">
                                <Users className="w-3 h-3 text-slate-400 shrink-0" />
                                <span className="truncate">Team: {b.team_name}</span>
                              </span>
                            ) : b.scope === "PROJECT" ? (
                              <span className="target-label text-xs text-slate-500 flex items-center gap-1">
                                <FolderKanban className="w-3 h-3 text-slate-400 shrink-0" />
                                <span className="truncate">Project: {b.project_name}</span>
                              </span>
                            ) : (
                              <span className="target-label text-xs text-slate-400">
                                Organization-wide limit
                              </span>
                            )}
                          </div>
                        </div>
                        <Badge
                          variant={
                            statusStr === "CRITICAL"
                              ? "destructive"
                              : statusStr === "WARNING"
                              ? "warning"
                              : "success"
                          }
                          size="sm"
                          className="status-pill uppercase tracking-wider shrink-0"
                        >
                          {statusStr}
                        </Badge>
                      </div>
                    </CardHeader>

                    <CardContent className="p-5 pt-1 space-y-4">
                      {/* Clean 3-row ledger figures (eliminates horizontal collisions & overflow) */}
                      <div className="budget-figures bg-[#FAFBFD] px-3.5 py-1 rounded-lg border border-[#EAEEF4] divide-y divide-[#EAEEF4]">
                        <div className="figure-block flex items-center justify-between gap-3 py-2">
                          <span className="figure-label text-[11px] font-medium text-slate-500">
                            Current Spend
                          </span>
                          <span className="figure-value text-xs font-bold text-slate-900 font-mono tabular-nums text-right">
                            {b.currency}{" "}
                            {Number(b.current_spend).toLocaleString(undefined, {
                              minimumFractionDigits: 2,
                              maximumFractionDigits: 2,
                            })}
                          </span>
                        </div>
                        <div className="figure-block flex items-center justify-between gap-3 py-2">
                          <span className="figure-label text-[11px] font-medium text-slate-500">
                            Monthly Limit
                          </span>
                          <span className="figure-value text-xs font-bold text-slate-900 font-mono tabular-nums text-right">
                            {b.currency}{" "}
                            {Number(b.amount).toLocaleString(undefined, {
                              minimumFractionDigits: 2,
                              maximumFractionDigits: 2,
                            })}
                          </span>
                        </div>
                        <div className="figure-block flex items-center justify-between gap-3 py-2">
                          <span className="figure-label text-[11px] font-medium text-slate-500">
                            Remaining
                          </span>
                          <span
                            className={`figure-value text-xs font-bold font-mono tabular-nums text-right ${
                              Number(b.remaining_amount) < 0 ? "text-rose-600 text-danger" : "text-[#1B4332]"
                            }`}
                          >
                            {b.currency}{" "}
                            {Number(b.remaining_amount).toLocaleString(undefined, {
                              minimumFractionDigits: 2,
                              maximumFractionDigits: 2,
                            })}
                          </span>
                        </div>
                      </div>

                      {/* Progress Bar with Threshold Marker */}
                      <div className="progress-container space-y-1.5">
                        <div className="progress-bar-bg relative h-2 bg-slate-200 rounded-full overflow-hidden">
                          <div
                            className={`progress-fill h-full rounded-full transition-all duration-300 ${
                              isOverBudget
                                ? "bg-rose-600 fill-critical"
                                : isWarning
                                ? "bg-amber-500 fill-warning"
                                : "bg-[#1B4332] fill-ok"
                            }`}
                            style={{ width: `${progressWidth}%` }}
                          />
                          <div
                            className="threshold-marker absolute top-0 bottom-0 w-0.5 bg-slate-700 z-10"
                            style={{ left: `${b.alert_threshold_percent}%` }}
                            title={`Warning Threshold: ${b.alert_threshold_percent}%`}
                          />
                        </div>
                        <div className="progress-labels flex items-center justify-between text-[11px] text-slate-500 font-medium">
                          <span>{util.toFixed(1)}% utilized</span>
                          <span>Threshold: {b.alert_threshold_percent}%</span>
                        </div>
                      </div>

                      {canManage && (
                        <div className="card-footer-actions flex items-center justify-end gap-4 pt-2 border-t border-[#F1F5F9] text-xs">
                          <button
                            type="button"
                            className="btn-link text-[#1B4332] hover:underline font-semibold inline-flex items-center gap-1"
                            onClick={() => handleOpenEditBudget(b)}
                          >
                            <Edit2 className="w-3 h-3" />
                            Edit Limit
                          </button>
                          <button
                            type="button"
                            className="btn-link text-danger text-rose-600 hover:underline font-medium inline-flex items-center gap-1"
                            onClick={() => handleDeleteBudget(b.id)}
                          >
                            <Trash2 className="w-3 h-3" />
                            Delete
                          </button>
                        </div>
                      )}
                    </CardContent>
                  </Card>
                );
              })}
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Alert Center */}
      {activeTab === "alerts" && (
        <div className="tab-content space-y-4">
          <Card>
            <CardHeader className="flex flex-row items-center justify-between pb-3 flex-wrap gap-2">
              <div>
                <CardTitle>In-App Alert Center</CardTitle>
                <p className="text-xs text-slate-500">
                  Threshold breach events and budget telemetry generated by proc_evaluate_budgets.
                </p>
              </div>
              <div className="filter-group flex gap-2">
                <Button
                  variant={alertFilterAck === undefined ? "primary" : "outline"}
                  size="sm"
                  onClick={() => setAlertFilterAck(undefined)}
                  className="btn-filter"
                >
                  All Alerts
                </Button>
                <Button
                  variant={alertFilterAck === false ? "primary" : "outline"}
                  size="sm"
                  onClick={() => setAlertFilterAck(false)}
                  className="btn-filter"
                >
                  Unacknowledged Only
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              {alertsLoading ? (
                <div className="p-8 text-center text-xs text-slate-400">Loading alerts...</div>
              ) : alerts.length === 0 ? (
                <EmptyState
                  title="No Alerts Found"
                  description="No budget threshold breaches or notifications match your filter criteria."
                />
              ) : (
                <div className="alerts-list space-y-3">
                  {alerts.map((alert) => (
                    <div
                      key={alert.id}
                      className={`alert-card p-4 rounded-xl border flex items-start gap-3 transition-colors ${
                        alert.severity === "CRITICAL"
                          ? "border-rose-300 bg-rose-50/20"
                          : "border-amber-300 bg-amber-50/20"
                      } ${alert.is_acknowledged ? "opacity-70 bg-slate-50 border-slate-200" : ""}`}
                    >
                      <div className="alert-badge-col pt-0.5">
                        <Badge
                          variant={alert.severity === "CRITICAL" ? "destructive" : "warning"}
                          size="sm"
                          className="severity-tag font-bold"
                        >
                          {alert.severity}
                        </Badge>
                      </div>
                      <div className="alert-content-col flex-1 min-w-0 space-y-1">
                        <div className="alert-meta flex items-center flex-wrap gap-2 text-xs text-slate-500">
                          <span className="alert-scope font-mono font-semibold">[{alert.scope}]</span>
                          <span>•</span>
                          <span className="alert-date flex items-center gap-1 whitespace-nowrap">
                            <Clock className="w-3 h-3 shrink-0" />
                            {alert.period_start_date}
                          </span>
                          {alert.is_acknowledged && (
                            <span className="ack-tag text-emerald-700 font-medium ml-2">
                              ✓ Acknowledged by {alert.acknowledged_by_name || "Manager"}
                            </span>
                          )}
                        </div>
                        <h4 className="alert-title text-sm font-bold text-slate-900">{alert.title}</h4>
                        <p className="alert-message text-xs text-slate-600">{alert.message}</p>
                      </div>
                      <div className="alert-action-col">
                        {!alert.is_acknowledged && canManage && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => handleAcknowledgeAlert(alert.id)}
                            leftIcon={<CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />}
                            className="btn btn-sm btn-outline text-xs"
                          >
                            Acknowledge
                          </Button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Modal: Create / Edit Budget */}
      <Dialog
        isOpen={isCreateModalOpen}
        onClose={() => setIsCreateModalOpen(false)}
        title={editingBudgetId ? "Edit Monthly Budget" : "Create Monthly Budget"}
        description="Set spending limits and automated breach alert thresholds across Organization, Team, or Project scopes."
        footer={
          <div className="modal-actions flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsCreateModalOpen(false)}
              className="btn btn-secondary"
            >
              Cancel
            </Button>
            <Button
              type="submit"
              variant="primary"
              size="sm"
              form="budget-form"
              className="btn btn-primary"
            >
              Save Budget
            </Button>
          </div>
        }
      >
        <form id="budget-form" onSubmit={handleSaveBudget} className="space-y-4">
          {budgetError && <div className="alert-error"><DSAlert variant="destructive">{budgetError}</DSAlert></div>}
          <Input
            id="budget_name"
            label="Budget Name"
            placeholder="e.g. Q1 Engineering Infrastructure"
            required
            value={budgetForm.name}
            onChange={(e) => setBudgetForm({ ...budgetForm, name: e.target.value })}
          />

          {!editingBudgetId && (
            <Select
              id="scope"
              label="Budget Scope"
              value={budgetForm.scope}
              onChange={(e) => {
                const sc = e.target.value as "ORGANIZATION" | "TEAM" | "PROJECT";
                setBudgetForm({
                  ...budgetForm,
                  scope: sc,
                  team_id: sc === "TEAM" ? teams[0]?.id || null : null,
                  project_id: sc === "PROJECT" ? projects[0]?.id || null : null,
                });
              }}
              options={[
                { value: "ORGANIZATION", label: "Organization-Wide" },
                { value: "TEAM", label: "Departmental Team" },
                { value: "PROJECT", label: "Project-Specific" },
              ]}
            />
          )}

          {budgetForm.scope === "TEAM" && !editingBudgetId && (
            <Select
              id="team_id"
              label="Target Team"
              value={budgetForm.team_id || ""}
              onChange={(e) => setBudgetForm({ ...budgetForm, team_id: e.target.value })}
              required
            >
              {teams.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name} ({t.cost_center_code || "No CC"})
                </option>
              ))}
            </Select>
          )}

          {budgetForm.scope === "PROJECT" && !editingBudgetId && (
            <Select
              id="project_id"
              label="Target Project"
              value={budgetForm.project_id || ""}
              onChange={(e) => setBudgetForm({ ...budgetForm, project_id: e.target.value })}
              required
            >
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          )}

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              id="amount"
              type="number"
              step="0.01"
              min="1"
              label="Monthly Limit Amount"
              required
              value={budgetForm.amount}
              onChange={(e) =>
                setBudgetForm({ ...budgetForm, amount: parseFloat(e.target.value) || 0 })
              }
            />
            <Input
              id="alert_threshold_percent"
              type="number"
              min="1"
              max="200"
              label="Alert Warning Threshold (%)"
              required
              value={budgetForm.alert_threshold_percent}
              onChange={(e) =>
                setBudgetForm({
                  ...budgetForm,
                  alert_threshold_percent: parseInt(e.target.value, 10) || 80,
                })
              }
            />
          </div>
        </form>
      </Dialog>
    </div>
  );
};
