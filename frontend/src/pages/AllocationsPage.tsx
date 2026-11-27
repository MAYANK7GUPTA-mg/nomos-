/**
 * Cost Allocation Management Page.
 * Implements priority allocation rules, automated engine execution, manual splits,
 * and reconciliation inspection.
 * Authoritative specification: docs/system-design.md v2.0.0 (§5.2, §10.2, §14.5, §16 #24–28).
 * Enterprise FinOps Redesign.
 */

import React, { useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Edit2,
  FolderKanban,
  PieChart,
  Plus,
  Scale,
  Split,
  Trash2,
  Zap,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Alert,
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "../design-system";
import { allocationService } from "../services/allocation";
import { projectService } from "../services/project";
import type {
  AllocationRule,
  AllocationSummary,
  ApplyAllocationsResponse,
  CreateAllocationRulePayload,
  UnallocatedCostRecord,
} from "../types/allocation";
import type { Project } from "../types/project";

export const AllocationsPage: React.FC = () => {
  const { role } = useAuth();
  const canManage =
    role === "OWNER" || role === "ADMIN" || role === "SYSTEM_ADMIN" || role === "FINOPS_MANAGER";

  // Tab navigation
  const [activeTab, setActiveTab] = useState<"rules" | "unallocated" | "summary">(
    role === "VIEWER" ? "summary" : "rules"
  );

  // State: Rules
  const [rules, setRules] = useState<AllocationRule[]>([]);
  const [rulesLoading, setRulesLoading] = useState(false);
  const [ruleError, setRuleError] = useState<string | null>(null);

  // State: Unallocated
  const [unallocated, setUnallocated] = useState<UnallocatedCostRecord[]>([]);
  const [unallocLoading, setUnallocLoading] = useState(false);
  const [unallocTotal, setUnallocTotal] = useState(0);
  const [unallocPage, setUnallocPage] = useState(1);

  // State: Summary
  const [summary, setSummary] = useState<AllocationSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);

  // Reference data
  const [projects, setProjects] = useState<Project[]>([]);

  // Modals
  const [isRuleModalOpen, setIsRuleModalOpen] = useState(false);
  const [editingRuleId, setEditingRuleId] = useState<string | null>(null);
  const [isApplyModalOpen, setIsApplyModalOpen] = useState(false);
  const [applyResult, setApplyResult] = useState<ApplyAllocationsResponse | null>(null);
  const [isApplying, setIsApplying] = useState(false);

  // Manual split modal
  const [manualRecord, setManualRecord] = useState<UnallocatedCostRecord | null>(null);
  const [manualSplits, setManualSplits] = useState<{ project_id: string; allocation_percentage: number }[]>([]);
  const [manualSplitError, setManualSplitError] = useState<string | null>(null);
  const [isSplitting, setIsSplitting] = useState(false);

  // Quick Project create / edit modal
  const [isProjectModalOpen, setIsProjectModalOpen] = useState(false);
  const [editingProjectId, setEditingProjectId] = useState<string | null>(null);
  const [newProjectName, setNewProjectName] = useState("");
  const [newProjectDesc, setNewProjectDesc] = useState("");
  const [projectError, setProjectError] = useState<string | null>(null);
  const [isCreatingProject, setIsCreatingProject] = useState(false);

  // Rule Form state
  const [ruleForm, setRuleForm] = useState<CreateAllocationRulePayload>({
    rule_name: "",
    priority: 100,
    rule_type: "DIRECT",
    match_provider: null,
    match_service_pattern: "",
    match_tag_key: "",
    match_tag_value: "",
    is_active: true,
    targets: [{ project_id: "", allocation_percentage: 100 }],
  });

  // Load projects & initial unallocated count
  useEffect(() => {
    if (!canManage) return;
    projectService.listProjects().then(setProjects).catch(console.error);
    allocationService
      .getUnallocatedCosts(1, 1)
      .then((res) => setUnallocTotal(res.total))
      .catch(console.error);
  }, [canManage]);

  // Load active tab data
  useEffect(() => {
    if (activeTab === "rules") {
      if (canManage) void loadRules();
    } else if (activeTab === "unallocated") {
      if (canManage) void loadUnallocated(unallocPage);
    } else if (activeTab === "summary") {
      void loadSummary();
    }
  }, [activeTab, unallocPage, canManage]);

  const loadRules = async () => {
    setRulesLoading(true);
    setRuleError(null);
    try {
      const data = await allocationService.listRules();
      setRules(data);
    } catch (err: unknown) {
      setRuleError(err instanceof Error ? err.message : "Failed to load allocation rules");
    } finally {
      setRulesLoading(false);
    }
  };

  const loadUnallocated = async (page: number) => {
    setUnallocLoading(true);
    try {
      const res = await allocationService.getUnallocatedCosts(page, 20);
      setUnallocated(res.items);
      setUnallocTotal(res.total);
    } catch (err: unknown) {
      console.error(err);
    } finally {
      setUnallocLoading(false);
    }
  };

  const loadSummary = async () => {
    setSummaryLoading(true);
    try {
      const data = await allocationService.getAllocationSummary();
      setSummary(data);
    } catch (err: unknown) {
      console.error(err);
    } finally {
      setSummaryLoading(false);
    }
  };

  // Sync default project_id on open modal once projects load
  useEffect(() => {
    if (projects.length === 0) return;
    setRuleForm((prev) => {
      const needsDefault = prev.targets.some((t) => !t.project_id);
      if (!needsDefault) return prev;
      return {
        ...prev,
        targets: prev.targets.map((t) =>
          t.project_id ? t : { ...t, project_id: projects[0].id }
        ),
      };
    });
  }, [projects]);

  const handleOpenCreateRule = () => {
    setEditingRuleId(null);
    setRuleError(null);
    setRuleForm({
      rule_name: "",
      priority: 100,
      rule_type: "DIRECT",
      match_provider: null,
      match_service_pattern: "",
      match_tag_key: "",
      match_tag_value: "",
      is_active: true,
      targets: [{ project_id: projects[0]?.id || "", allocation_percentage: 100 }],
    });
    setIsRuleModalOpen(true);
  };

  const handleTargetChange = (index: number, field: "project_id" | "allocation_percentage", val: string | number) => {
    setRuleForm((prev) => {
      const updated = [...prev.targets];
      updated[index] = { ...updated[index], [field]: val };
      return { ...prev, targets: updated };
    });
  };

  const handleAddTarget = () => {
    setRuleForm((prev) => {
      const usedIds = new Set(prev.targets.map((t) => t.project_id));
      const nextProj = projects.find((p) => !usedIds.has(p.id))?.id || projects[0]?.id || "";
      const currentSum = prev.targets.reduce((acc, t) => acc + (Number(t.allocation_percentage) || 0), 0);
      const remaining = Math.max(0, Number((100 - currentSum).toFixed(2)));
      return {
        ...prev,
        targets: [...prev.targets, { project_id: nextProj, allocation_percentage: remaining }],
      };
    });
  };

  const handleRemoveTarget = (index: number) => {
    setRuleForm((prev) => ({
      ...prev,
      targets: prev.targets.filter((_, i) => i !== index),
    }));
  };

  const handleSaveRule = async (e: React.FormEvent) => {
    e.preventDefault();
    setRuleError(null);

    const sanitizedTargets = ruleForm.targets.map((t) => ({
      project_id: t.project_id || projects[0]?.id || "",
      allocation_percentage: Number(t.allocation_percentage) || 0,
    }));

    if (sanitizedTargets.some((t) => !t.project_id)) {
      setRuleError("Please select a valid target project for each split row.");
      return;
    }

    const totalPct = sanitizedTargets.reduce((sum, t) => sum + t.allocation_percentage, 0);
    if (ruleForm.rule_type === "DIRECT" && totalPct !== 100) {
      setRuleError("DIRECT rules must allocate exactly 100% to a single project.");
      return;
    }
    if (ruleForm.rule_type === "SHARED_SPLIT" && (totalPct <= 0 || totalPct > 100)) {
      setRuleError(`SHARED_SPLIT total must be between 0.01% and 100% (currently ${totalPct.toFixed(2)}%).`);
      return;
    }

    const payload: CreateAllocationRulePayload = {
      ...ruleForm,
      targets: sanitizedTargets,
    };

    try {
      if (editingRuleId) {
        await allocationService.updateRule(editingRuleId, payload);
      } else {
        await allocationService.createRule(payload);
      }
      setIsRuleModalOpen(false);
      loadRules();
    } catch (err: unknown) {
      setRuleError(err instanceof Error ? err.message : "Failed to save allocation rule");
    }
  };

  const handleDeleteRule = async (ruleId: string) => {
    if (!window.confirm("Are you sure you want to delete this allocation rule?")) return;
    try {
      await allocationService.deleteRule(ruleId);
      loadRules();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to delete rule");
    }
  };

  const handleToggleRuleActive = async (rule: AllocationRule) => {
    try {
      await allocationService.updateRule(rule.id, { is_active: !rule.is_active });
      loadRules();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Failed to toggle rule state");
    }
  };

  const handleApplyAllocations = async () => {
    setIsApplying(true);
    try {
      const res = await allocationService.applyAllocations();
      setApplyResult(res);
      loadRules();
      if (activeTab === "unallocated") loadUnallocated(unallocPage);
      if (activeTab === "summary") loadSummary();
    } catch (err: unknown) {
      alert(err instanceof Error ? err.message : "Allocation execution failed");
    } finally {
      setIsApplying(false);
    }
  };

  const handleOpenManualSplit = (rec: UnallocatedCostRecord) => {
    setManualRecord(rec);
    setManualSplits([
      { project_id: projects[0]?.id || "", allocation_percentage: 60 },
      { project_id: projects[1]?.id || projects[0]?.id || "", allocation_percentage: 40 },
    ]);
    setManualSplitError(null);
  };

  const handleSaveManualSplit = async () => {
    if (!manualRecord) return;
    const totalPct = manualSplits.reduce((acc, s) => acc + Number(s.allocation_percentage), 0);
    if (totalPct > 100) {
      setManualSplitError(`Total split percentage (${totalPct}%) cannot exceed 100.00%`);
      return;
    }
    setIsSplitting(true);
    setManualSplitError(null);
    try {
      await allocationService.manualSplit(manualRecord.cost_record_id, { splits: manualSplits });
      setManualRecord(null);
      loadUnallocated(unallocPage);
    } catch (err: unknown) {
      setManualSplitError(err instanceof Error ? err.message : "Manual split failed");
    } finally {
      setIsSplitting(false);
    }
  };

  const handleSaveProject = async (e: React.FormEvent) => {
    e.preventDefault();
    if (newProjectName.trim().length < 2) {
      setProjectError("Project name must be at least 2 characters.");
      return;
    }
    setIsCreatingProject(true);
    setProjectError(null);
    try {
      if (editingProjectId) {
        const updated = await projectService.updateProject(editingProjectId, {
          name: newProjectName.trim(),
          description: newProjectDesc.trim(),
        });
        setProjects((prev) =>
          prev
            .map((p) => (p.id === updated.id ? updated : p))
            .sort((a, b) => a.name.localeCompare(b.name))
        );
        setEditingProjectId(null);
        setNewProjectName("");
        setNewProjectDesc("");
        if (activeTab === "summary") {
          void loadSummary();
        }
      } else {
        const created = await projectService.createProject({
          name: newProjectName.trim(),
          description: newProjectDesc.trim() || undefined,
        });
        setProjects((prev) => [...prev, created].sort((a, b) => a.name.localeCompare(b.name)));
        setNewProjectName("");
        setNewProjectDesc("");
      }
    } catch (err: unknown) {
      setProjectError(
        err instanceof Error
          ? err.message
          : editingProjectId
            ? "Failed to update project"
            : "Failed to create project"
      );
    } finally {
      setIsCreatingProject(false);
    }
  };

  return (
    <div className="allocations-page page-container space-y-6">
      {/* Header */}
      <PageHeader
        tag="FinOps Cost Attribution"
        title="Cost Allocation Management"
        subtitle="Attribute shared and unallocated infrastructure spend to business projects using priority rules, tag matching, and TRUNC largest-remainder splits."
        actions={
          canManage ? (
            <div className="flex flex-wrap gap-2 header-actions">
              <Button
                variant="primary"
                size="sm"
                onClick={() => setIsApplyModalOpen(true)}
                leftIcon={<Zap className="w-4 h-4" />}
              >
                Run Allocation Engine
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={handleOpenCreateRule}
                leftIcon={<Plus className="w-4 h-4" />}
              >
                New Allocation Rule
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={() => {
                  setProjectError(null);
                  setEditingProjectId(null);
                  setNewProjectName("");
                  setNewProjectDesc("");
                  setIsProjectModalOpen(true);
                }}
                leftIcon={<FolderKanban className="w-4 h-4" />}
              >
                Manage Projects
              </Button>
            </div>
          ) : undefined
        }
      />

      {/* Navigation Tabs */}
      <div className="tab-nav flex items-center gap-2 border-b border-slate-200 overflow-x-auto overflow-y-hidden whitespace-nowrap">
        {canManage && <>
        <button
          type="button"
          className={`tab-btn flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "rules"
              ? "active border-[#1B4332] text-[#1B4332] font-semibold"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
          onClick={() => setActiveTab("rules")}
        >
          <Scale className="w-4 h-4" />
          <span>Allocation Rules</span>
          <Badge variant="secondary" size="sm" className="tab-badge ml-1">
            {rules.length}
          </Badge>
        </button>
        <button
          type="button"
          className={`tab-btn flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "unallocated"
              ? "active border-[#1B4332] text-[#1B4332] font-semibold"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
          onClick={() => setActiveTab("unallocated")}
        >
          <Split className="w-4 h-4" />
          <span>Unallocated Cost Lines</span>
          <Badge variant="secondary" size="sm" className="tab-badge ml-1">
            {unallocTotal}
          </Badge>
        </button>
        </>}
        <button
          type="button"
          className={`tab-btn flex items-center gap-2 px-4 py-2.5 text-sm font-medium border-b-2 transition-colors ${
            activeTab === "summary"
              ? "active border-[#1B4332] text-[#1B4332] font-semibold"
              : "border-transparent text-slate-500 hover:text-slate-800"
          }`}
          onClick={() => setActiveTab("summary")}
        >
          <PieChart className="w-4 h-4" />
          <span>Reconciliation Summary</span>
        </button>
      </div>

      {/* Tab 1: Allocation Rules */}
      {activeTab === "rules" && (
        <div className="tab-content space-y-4">
          {rulesLoading ? (
            <div className="p-8 text-center text-xs text-slate-400">Loading allocation rules...</div>
          ) : ruleError ? (
            <div className="alert-error" role="alert">
              <Alert variant="destructive">{ruleError}</Alert>
            </div>
          ) : rules.length === 0 ? (
            <EmptyState
              title="No Allocation Rules Configured"
              description="Create priority rules to automatically map unallocated cloud charges to business projects."
              action={
                canManage ? (
                  <Button variant="primary" size="sm" onClick={handleOpenCreateRule} leftIcon={<Plus className="w-4 h-4" />}>
                    Create First Rule
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <div className="rules-grid grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {rules.map((rule) => (
                <Card
                  key={rule.id}
                  className={`rule-card transition-all ${
                    !rule.is_active ? "opacity-60 bg-slate-50" : "bg-white"
                  }`}
                >
                  <CardHeader className="p-4 pb-2">
                    <div className="flex items-start justify-between gap-2">
                      <div className="space-y-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <Badge variant="secondary" size="sm" className="priority-badge font-mono">
                            Priority #{rule.priority}
                          </Badge>
                          <Badge
                            variant={rule.rule_type === "DIRECT" ? "default" : "secondary"}
                            size="sm"
                            className="rule-type-badge font-semibold"
                          >
                            {rule.rule_type}
                          </Badge>
                        </div>
                        <h3 className="rule-name text-base font-bold text-slate-900 mt-1">
                          {rule.rule_name}
                        </h3>
                      </div>
                      {canManage && (
                        <div className="card-actions flex items-center gap-1">
                          <button
                            type="button"
                            className="btn-toggle text-xs p-1 rounded hover:bg-slate-100"
                            title={rule.is_active ? "Deactivate Rule" : "Activate Rule"}
                            onClick={() => handleToggleRuleActive(rule)}
                          >
                            {rule.is_active ? (
                              <Badge variant="success" size="sm">Active</Badge>
                            ) : (
                              <Badge variant="secondary" size="sm">Inactive</Badge>
                            )}
                          </button>
                          <button
                            type="button"
                            className="btn-delete text-slate-400 hover:text-rose-600 p-1 rounded"
                            title="Delete Rule"
                            onClick={() => handleDeleteRule(rule.id)}
                            aria-label={`Delete ${rule.rule_name}`}
                          >
                            <Trash2 className="w-4 h-4" />
                          </button>
                        </div>
                      )}
                    </div>
                  </CardHeader>

                  <CardContent className="p-4 pt-2 space-y-3">
                    <div className="rule-criteria text-xs text-slate-600 space-y-1 bg-slate-50 p-2.5 rounded border border-slate-200">
                      <span className="font-semibold text-slate-700 block">Match Criteria:</span>
                      <ul className="space-y-0.5 pl-3 list-disc">
                        {rule.match_provider && (
                          <li>
                            Provider: <code className="font-mono text-slate-800">{rule.match_provider}</code>
                          </li>
                        )}
                        {rule.match_service_pattern && (
                          <li>
                            Service: <code className="font-mono text-slate-800">{rule.match_service_pattern}</code>
                          </li>
                        )}
                        {rule.match_tag_key && (
                          <li>
                            Tag: <code className="font-mono text-slate-800">{rule.match_tag_key}</code>
                            {rule.match_tag_value && (
                              <> = <code className="font-mono text-slate-800">{rule.match_tag_value}</code></>
                            )}
                          </li>
                        )}
                        {!rule.match_provider && !rule.match_service_pattern && !rule.match_tag_key && (
                          <li>Catch-all default match</li>
                        )}
                      </ul>
                    </div>

                    <div className="rule-targets text-xs space-y-1.5">
                      <span className="font-semibold text-slate-700 block">Target Project Splits:</span>
                      <div className="splits-list space-y-1">
                        {rule.targets.map((t) => (
                          <div
                            key={t.id}
                            className="split-item flex items-center justify-between p-2 rounded bg-slate-100 border border-slate-200"
                          >
                            <span className="proj-name font-medium text-slate-800">
                              {t.project_name || t.project_id}
                            </span>
                            <span className="proj-pct font-bold font-mono text-blue-700">
                              {Number(t.allocation_percentage).toFixed(2)}%
                            </span>
                          </div>
                        ))}
                      </div>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Tab 2: Unallocated Cost Lines */}
      {activeTab === "unallocated" && (
        <div className="tab-content space-y-4">
          <Card className="table-card">
            <CardHeader className="pb-2">
              <CardTitle>Unallocated & Residual Cost Lines</CardTitle>
              <p className="text-xs text-slate-500">
                Line items with positive spend or negative credits remaining to be allocated to organizational projects.
              </p>
            </CardHeader>
            <CardContent className="p-0">
              {unallocLoading ? (
                <div className="p-8 text-center text-xs text-slate-400">Loading unallocated records...</div>
              ) : unallocated.length === 0 ? (
                <div className="p-6">
                  <EmptyState
                    title="All Costs Fully Reconciled"
                    description="Zero unallocated residual balances remain for this organization."
                  />
                </div>
              ) : (
                <>
                  <Table containerClassName="border-0 shadow-none rounded-none">
                    <TableHeader>
                      <TableRow>
                        <TableHead>Date</TableHead>
                        <TableHead>Service Name</TableHead>
                        <TableHead>Resource ID</TableHead>
                        <TableHead className="text-right">Original Cost</TableHead>
                        <TableHead className="text-right">Converted Cost</TableHead>
                        <TableHead className="text-right">Allocated</TableHead>
                        <TableHead className="text-right">Residual Balance</TableHead>
                        {canManage && <TableHead>Action</TableHead>}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {unallocated.map((rec) => (
                        <TableRow key={rec.cost_record_id}>
                          <TableCell className="font-mono text-xs">{rec.billing_date}</TableCell>
                          <TableCell className="font-semibold text-xs text-slate-900">
                            <strong>{rec.service_name}</strong>
                          </TableCell>
                          <TableCell>
                            <code className="text-[11px] font-mono text-slate-600 bg-slate-100 px-1 py-0.5 rounded">
                              {rec.resource_id}
                            </code>
                          </TableCell>
                          <TableCell className="text-right font-mono text-xs text-slate-500">
                            {rec.original_currency} {Number(rec.original_cost_amount).toFixed(4)}
                          </TableCell>
                          <TableCell className="text-right font-mono text-xs text-slate-700 font-medium">
                            {rec.converted_currency} {Number(rec.converted_cost_amount).toFixed(4)}
                          </TableCell>
                          <TableCell className="text-right font-mono text-xs text-emerald-600">
                            {rec.converted_currency} {Number(rec.allocated_amount).toFixed(4)}
                          </TableCell>
                          <TableCell className="text-right font-mono text-xs font-bold text-amber-600 text-warning">
                            <strong>
                              {rec.converted_currency} {Number(rec.residual_amount).toFixed(4)}
                            </strong>
                          </TableCell>
                          {canManage && (
                            <TableCell>
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => handleOpenManualSplit(rec)}
                                className="btn btn-sm btn-outline text-xs h-7 px-2"
                              >
                                Manual Split
                              </Button>
                            </TableCell>
                          )}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>

                  <div className="pagination-bar flex items-center justify-between p-4 bg-slate-50 border-t border-slate-200 text-xs text-slate-600">
                    <span>
                      Showing page {unallocPage} ({unallocated.length} of {unallocTotal} lines)
                    </span>
                    <div className="flex gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={unallocPage <= 1}
                        onClick={() => setUnallocPage((p) => Math.max(1, p - 1))}
                        leftIcon={<ChevronLeft className="w-3 h-3" />}
                        className="btn btn-sm btn-secondary"
                      >
                        Previous
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        disabled={unallocated.length < 20 || unallocPage * 20 >= unallocTotal}
                        onClick={() => setUnallocPage((p) => p + 1)}
                        rightIcon={<ChevronRight className="w-3 h-3" />}
                        className="btn btn-sm btn-secondary"
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </CardContent>
          </Card>
        </div>
      )}

      {/* Tab 3: Reconciliation Summary */}
      {activeTab === "summary" && (
        <div className="tab-content space-y-6">
          {summaryLoading ? (
            <div className="p-8 text-center text-xs text-slate-400">Loading allocation reconciliation metrics...</div>
          ) : !summary ? (
            <EmptyState title="No Allocation Summary Available" />
          ) : (
            <>
              <div className="metrics-grid grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                <Card className="metric-card">
                  <CardHeader className="pb-1 pt-4 px-5">
                    <span className="metric-label text-xs font-bold uppercase tracking-wider text-slate-500">
                      Total Converted Spend
                    </span>
                  </CardHeader>
                  <CardContent className="px-5 pb-4">
                    <div className="metric-value text-2xl font-bold text-slate-900">
                      {summary.currency}{" "}
                      {Number(summary.total_converted_amount).toLocaleString(undefined, {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })}
                    </div>
                    <span className="metric-sub text-xs text-slate-500 mt-1 block">
                      {summary.total_cost_records} billing records
                    </span>
                  </CardContent>
                </Card>

                <Card className="metric-card">
                  <CardHeader className="pb-1 pt-4 px-5">
                    <span className="metric-label text-xs font-bold uppercase tracking-wider text-slate-500">
                      Allocated Spend
                    </span>
                  </CardHeader>
                  <CardContent className="px-5 pb-4">
                    <div className="metric-value text-success text-2xl font-bold text-emerald-600">
                      {summary.currency}{" "}
                      {Number(summary.total_allocated_amount).toLocaleString(undefined, {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })}
                    </div>
                    <span className="metric-sub text-xs text-slate-500 mt-1 block">
                      {summary.allocated_cost_records} allocated lines
                    </span>
                  </CardContent>
                </Card>

                <Card className="metric-card">
                  <CardHeader className="pb-1 pt-4 px-5">
                    <span className="metric-label text-xs font-bold uppercase tracking-wider text-slate-500">
                      Unallocated Balance
                    </span>
                  </CardHeader>
                  <CardContent className="px-5 pb-4">
                    <div className="metric-value text-warning text-2xl font-bold text-amber-600">
                      {summary.currency}{" "}
                      {Number(summary.total_unallocated_amount).toLocaleString(undefined, {
                        minimumFractionDigits: 2,
                        maximumFractionDigits: 2,
                      })}
                    </div>
                    <span className="metric-sub text-xs text-slate-500 mt-1 block">
                      {summary.unallocated_cost_records} lines with residuals
                    </span>
                  </CardContent>
                </Card>

                <Card className="metric-card">
                  <CardHeader className="pb-1 pt-4 px-5">
                    <span className="metric-label text-xs font-bold uppercase tracking-wider text-slate-500">
                      Allocation Rate
                    </span>
                  </CardHeader>
                  <CardContent className="px-5 pb-4">
                    <div className="metric-value text-2xl font-bold text-blue-600">
                      {Number(summary.allocation_percentage).toFixed(1)}%
                    </div>
                    <span className="metric-sub text-xs text-slate-500 mt-1 block">
                      Attributed to projects
                    </span>
                  </CardContent>
                </Card>
              </div>

              <div className="breakdown-grid grid grid-cols-1 lg:grid-cols-2 gap-6">
                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Allocated Spend by Project</CardTitle>
                  </CardHeader>
                  <CardContent className="p-0">
                    <Table containerClassName="border-0 shadow-none rounded-none">
                      <TableHeader>
                        <TableRow>
                          <TableHead>Project</TableHead>
                          <TableHead className="text-right">Allocated Amount</TableHead>
                          <TableHead className="text-right">Share (%)</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {summary.by_project.map((p) => (
                          <TableRow key={p.id}>
                            <TableCell className="font-semibold text-slate-900 text-xs">
                              <strong>{p.name}</strong>
                            </TableCell>
                            <TableCell className="text-right font-mono text-xs">
                              {summary.currency}{" "}
                              {Number(p.allocated_amount).toLocaleString(undefined, {
                                minimumFractionDigits: 2,
                              })}
                            </TableCell>
                            <TableCell className="text-right">
                              <Badge variant="default" size="sm">
                                {Number(p.percentage_of_total).toFixed(2)}%
                              </Badge>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle className="text-base">Allocated Spend by Team</CardTitle>
                  </CardHeader>
                  <CardContent className="p-0">
                    <Table containerClassName="border-0 shadow-none rounded-none">
                      <TableHeader>
                        <TableRow>
                          <TableHead>Team</TableHead>
                          <TableHead className="text-right">Allocated Amount</TableHead>
                          <TableHead className="text-right">Share (%)</TableHead>
                        </TableRow>
                      </TableHeader>
                      <TableBody>
                        {summary.by_team.map((t) => (
                          <TableRow key={t.id}>
                            <TableCell className="font-semibold text-slate-900 text-xs">
                              <strong>{t.name}</strong>
                            </TableCell>
                            <TableCell className="text-right font-mono text-xs">
                              {summary.currency}{" "}
                              {Number(t.allocated_amount).toLocaleString(undefined, {
                                minimumFractionDigits: 2,
                              })}
                            </TableCell>
                            <TableCell className="text-right">
                              <Badge variant="default" size="sm">
                                {Number(t.percentage_of_total).toFixed(2)}%
                              </Badge>
                            </TableCell>
                          </TableRow>
                        ))}
                      </TableBody>
                    </Table>
                  </CardContent>
                </Card>
              </div>
            </>
          )}
        </div>
      )}

      {/* Modal 1: Create / Edit Rule */}
      <Dialog
        isOpen={isRuleModalOpen}
        onClose={() => setIsRuleModalOpen(false)}
        title={editingRuleId ? "Edit Allocation Rule" : "Create Priority Allocation Rule"}
        description="Define rule conditions and target project splits for automatic billing line attribution."
        maxWidth="lg"
      >
        {ruleError && <div className="alert-error mb-4"><Alert variant="destructive">{ruleError}</Alert></div>}
        <form onSubmit={handleSaveRule} className="space-y-4">
          <Input
            id="rule_name"
            label="Rule Name"
            placeholder="e.g. Core API Shared Cluster"
            required
            value={ruleForm.rule_name}
            onChange={(e) => setRuleForm({ ...ruleForm, rule_name: e.target.value })}
          />

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Input
              id="priority"
              type="number"
              min="1"
              label="Evaluation Priority (1 = Highest)"
              required
              value={ruleForm.priority}
              onChange={(e) =>
                setRuleForm({ ...ruleForm, priority: parseInt(e.target.value, 10) || 100 })
              }
            />
            <Select
              id="rule_type"
              label="Rule Type"
              value={ruleForm.rule_type}
              onChange={(e) => {
                const t = e.target.value as "DIRECT" | "SHARED_SPLIT";
                setRuleForm({
                  ...ruleForm,
                  rule_type: t,
                  targets:
                    t === "DIRECT"
                      ? [{ project_id: projects[0]?.id || "", allocation_percentage: 100 }]
                      : ruleForm.targets,
                });
              }}
              options={[
                { value: "DIRECT", label: "DIRECT (Single project @ 100%)" },
                { value: "SHARED_SPLIT", label: "SHARED_SPLIT (Multi-project split <= 100%)" },
              ]}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Select
              id="match_provider"
              label="Match Provider"
              value={ruleForm.match_provider || ""}
              onChange={(e) =>
                setRuleForm({
                  ...ruleForm,
                  match_provider: e.target.value ? (e.target.value as any) : null,
                })
              }
              options={[
                { value: "", label: "Any Provider" },
                { value: "AWS", label: "AWS" },
                { value: "AZURE", label: "Azure" },
              ]}
            />
            <Input
              id="match_service_pattern"
              label="Service Pattern (SQL LIKE)"
              placeholder="e.g. %EKS% or %Kubernetes%"
              value={ruleForm.match_service_pattern || ""}
              onChange={(e) =>
                setRuleForm({ ...ruleForm, match_service_pattern: e.target.value || null })
              }
            />
          </div>

          <div className="border-t border-slate-200 pt-4 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="text-xs font-bold uppercase text-slate-700 tracking-wider m-0">
                Target Project Splits
              </h4>
              {ruleForm.rule_type === "DIRECT" ? (
                <button
                  type="button"
                  onClick={() => {
                    const secondProj = projects[1]?.id || projects[0]?.id || "";
                    setRuleForm({
                      ...ruleForm,
                      rule_type: "SHARED_SPLIT",
                      targets: [
                        { project_id: ruleForm.targets[0]?.project_id || projects[0]?.id || "", allocation_percentage: 50 },
                        { project_id: secondProj, allocation_percentage: 50 },
                      ],
                    });
                  }}
                  className="text-xs font-semibold text-[#1B4332] hover:underline bg-transparent border-0 p-0 cursor-pointer"
                >
                  Enable Multi-Project Split
                </button>
              ) : (
                <span
                  className={`text-xs font-semibold tabular-nums ${
                    ruleForm.targets.reduce((sum, t) => sum + (Number(t.allocation_percentage) || 0), 0) > 100
                      ? "text-rose-600"
                      : "text-[#1B4332]"
                  }`}
                >
                  Total:{" "}
                  {ruleForm.targets
                    .reduce((sum, t) => sum + (Number(t.allocation_percentage) || 0), 0)
                    .toFixed(0)}
                  % / 100%
                </span>
              )}
            </div>

            {ruleForm.rule_type === "DIRECT" && (
              <p className="text-[11px] text-slate-500 m-0">
                DIRECT rules assign 100% to one project. Click <strong>Enable Multi-Project Split</strong> or set Rule Type to <strong>SHARED_SPLIT</strong> to edit percentages.
              </p>
            )}

            {ruleForm.targets.map((tgt, idx) => (
              <div key={idx} className="target-row flex items-center gap-3">
                <Select
                  value={tgt.project_id}
                  onChange={(e) => handleTargetChange(idx, "project_id", e.target.value)}
                  containerClassName="flex-1"
                  className="text-xs"
                  required
                >
                  {projects.length === 0 && <option value="">No projects yet — click + Create Project</option>}
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </Select>
                <div className="flex items-center w-28 ds-input-wrapper">
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    max="100.00"
                    aria-label={`Target split percentage ${idx + 1}`}
                    value={tgt.allocation_percentage || ""}
                    placeholder="0"
                    onChange={(e) => {
                      const raw = e.target.value;
                      handleTargetChange(
                        idx,
                        "allocation_percentage",
                        raw === "" ? 0 : parseFloat(raw)
                      );
                    }}
                    disabled={ruleForm.rule_type === "DIRECT"}
                    className="ds-input text-xs text-right pr-7"
                    required
                  />
                  <span className="ds-input-icon ds-input-icon-right text-xs text-slate-500">%</span>
                </div>
                {ruleForm.rule_type === "SHARED_SPLIT" && ruleForm.targets.length > 1 && (
                  <button
                    type="button"
                    className="btn-icon text-slate-400 hover:text-rose-600 p-1"
                    onClick={() => handleRemoveTarget(idx)}
                    title="Remove target"
                  >
                    ✕
                  </button>
                )}
              </div>
            ))}
            {ruleForm.rule_type === "SHARED_SPLIT" && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleAddTarget}
                leftIcon={<Plus className="w-3.5 h-3.5" />}
              >
                Add Target Project
              </Button>
            )}
          </div>

          <div className="modal-actions flex justify-end gap-2 pt-4 border-t border-slate-200">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsRuleModalOpen(false)}
              className="btn btn-secondary"
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" className="btn btn-primary">
              Save Rule
            </Button>
          </div>
        </form>
      </Dialog>

      {/* Modal 2: Run Allocation Engine */}
      <Dialog
        isOpen={isApplyModalOpen}
        onClose={() => {
          setIsApplyModalOpen(false);
          setApplyResult(null);
        }}
        title="Execute Allocation Engine"
        description="Evaluate unallocated cost records against active direct tag matches and priority rules. Splits are calculated with sign-aware 4-decimal TRUNC largest-remainder math."
        footer={
          <div className="modal-actions flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setIsApplyModalOpen(false);
                setApplyResult(null);
              }}
              className="btn btn-secondary"
            >
              Close
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={isApplying}
              isLoading={isApplying}
              onClick={handleApplyAllocations}
              className="btn btn-primary"
            >
              {isApplying ? "Evaluating..." : "Run Allocation Now"}
            </Button>
          </div>
        }
      >
        <div className="space-y-4">
          {applyResult && (
            <div className="alert-success">
              <Alert variant="success" title="Execution Complete">
                <div className="space-y-1 text-xs mt-1">
                  <p>Total Processed: {applyResult.total_processed}</p>
                  <p>
                    Allocated Records: {applyResult.allocated_count} (
                    {applyResult.direct_tag_matched_count} via Tag,{" "}
                    {applyResult.rule_matched_count} via Rules)
                  </p>
                  <p>Remaining Unallocated: {applyResult.remaining_unallocated}</p>
                </div>
              </Alert>
            </div>
          )}
          <p className="text-xs text-slate-500">
            Click &quot;Run Allocation Now&quot; to execute the automated engine across all unallocated records.
          </p>
        </div>
      </Dialog>

      {/* Modal 3: Manual Cost Split */}
      <Dialog
        isOpen={Boolean(manualRecord)}
        onClose={() => setManualRecord(null)}
        title="Manual Cost Record Split"
        description={
          manualRecord
            ? `Split ${manualRecord.service_name} (${manualRecord.resource_id}) totaling ${manualRecord.converted_currency} ${Number(manualRecord.converted_cost_amount).toFixed(4)}.`
            : ""
        }
        footer={
          <div className="modal-actions flex justify-end gap-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setManualRecord(null)}
              className="btn btn-secondary"
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="primary"
              size="sm"
              disabled={isSplitting}
              isLoading={isSplitting}
              onClick={handleSaveManualSplit}
              className="btn btn-primary"
            >
              {isSplitting ? "Saving..." : "Apply Manual Split"}
            </Button>
          </div>
        }
      >
        <div className="space-y-4">
          {manualSplitError && (
            <div className="alert-error">
              <Alert variant="destructive">{manualSplitError}</Alert>
            </div>
          )}

          <div className="form-section space-y-3">
            <h4 className="text-xs font-bold uppercase text-slate-700 tracking-wider">
              Project Allocations
            </h4>
            {manualSplits.map((s, idx) => (
              <div key={idx} className="target-row flex items-center gap-3">
                <select
                  value={s.project_id}
                  onChange={(e) => {
                    const updated = [...manualSplits];
                    updated[idx].project_id = e.target.value;
                    setManualSplits(updated);
                  }}
                  className="ds-select text-xs flex-1"
                >
                  {projects.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name}
                    </option>
                  ))}
                </select>
                <div className="flex items-center gap-1 w-28">
                  <input
                    type="number"
                    step="0.01"
                    min="0.01"
                    max="100.00"
                    value={s.allocation_percentage}
                    onChange={(e) => {
                      const updated = [...manualSplits];
                      updated[idx].allocation_percentage = parseFloat(e.target.value) || 0;
                      setManualSplits(updated);
                    }}
                    className="ds-input text-xs text-right"
                  />
                  <span className="unit text-xs text-slate-500">%</span>
                </div>
                {manualSplits.length > 1 && (
                  <button
                    type="button"
                    className="btn-icon text-slate-400 hover:text-rose-600 p-1"
                    onClick={() => setManualSplits(manualSplits.filter((_, i) => i !== idx))}
                    title="Remove split"
                  >
                    ✕
                  </button>
                )}
              </div>
            ))}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                setManualSplits([
                  ...manualSplits,
                  { project_id: projects[0]?.id || "", allocation_percentage: 0 },
                ])
              }
              leftIcon={<Plus className="w-3.5 h-3.5" />}
            >
              Add Target Project
            </Button>
          </div>
        </div>
      </Dialog>

      {/* Modal 4: Manage Projects (Create & Edit) */}
      <Dialog
        isOpen={isProjectModalOpen}
        onClose={() => {
          if (!isCreatingProject) {
            setIsProjectModalOpen(false);
            setEditingProjectId(null);
          }
        }}
        title={editingProjectId ? "Edit Project" : "Manage Projects"}
        description="Create or rename projects used as allocation targets and monthly project budgets."
        maxWidth="sm"
      >
        <div className="space-y-4">
          {projects.length > 0 && (
            <div className="space-y-1.5 max-h-48 overflow-y-auto pr-1">
              <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Existing Projects ({projects.length})
              </div>
              {projects.map((proj) => (
                <div
                  key={proj.id}
                  className={`flex items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs ${
                    editingProjectId === proj.id
                      ? "border-[#1B4332] bg-[#1B4332]/[0.04]"
                      : "border-slate-200 bg-slate-50/60"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="font-semibold text-slate-900 truncate">{proj.name}</div>
                    {proj.description && (
                      <div className="text-[11px] text-slate-500 truncate">{proj.description}</div>
                    )}
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => {
                      setProjectError(null);
                      setEditingProjectId(proj.id);
                      setNewProjectName(proj.name);
                      setNewProjectDesc(proj.description || "");
                    }}
                    leftIcon={<Edit2 className="w-3 h-3" />}
                    className="h-7 px-2 text-xs text-slate-700 shrink-0"
                  >
                    Edit
                  </Button>
                </div>
              ))}
            </div>
          )}

          <form onSubmit={handleSaveProject} className="space-y-3 border-t border-slate-200 pt-3">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
              {editingProjectId ? "Rename Selected Project" : "Add New Project"}
            </div>
            {projectError && (
              <Alert variant="destructive">{projectError}</Alert>
            )}
            <Input
              id="new_project_name"
              label="Project Name"
              placeholder="e.g. Cloud Platform"
              value={newProjectName}
              onChange={(e) => setNewProjectName(e.target.value)}
              required
            />
            <Input
              id="new_project_desc"
              label="Description (optional)"
              placeholder="Core infrastructure and shared compute"
              value={newProjectDesc}
              onChange={(e) => setNewProjectDesc(e.target.value)}
            />
            <div className="flex justify-end gap-2 pt-1">
              {editingProjectId && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={isCreatingProject}
                  onClick={() => {
                    setEditingProjectId(null);
                    setNewProjectName("");
                    setNewProjectDesc("");
                    setProjectError(null);
                  }}
                >
                  Cancel Edit
                </Button>
              )}
              <Button
                type="button"
                variant="outline"
                size="sm"
                disabled={isCreatingProject}
                onClick={() => {
                  setEditingProjectId(null);
                  setIsProjectModalOpen(false);
                }}
              >
                Close
              </Button>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                disabled={isCreatingProject}
                isLoading={isCreatingProject}
              >
                {isCreatingProject
                  ? "Saving..."
                  : editingProjectId
                    ? "Save Changes"
                    : "Create Project"}
              </Button>
            </div>
          </form>
        </div>
      </Dialog>
    </div>
  );
};
