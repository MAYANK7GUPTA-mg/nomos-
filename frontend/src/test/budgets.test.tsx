/**
 * Vitest tests for Budgets and Alert Center view.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #29–35).
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { BudgetsPage } from "../pages/BudgetsPage";
import { budgetService } from "../services/budget";
import { projectService } from "../services/project";
import type { Alert, Budget } from "../types/budget";
import type { Project, Team } from "../types/project";

const mockAuthValue = {
  user: {
    id: "aaaaaaaa-1111-0000-0000-000000000002",
    full_name: "FinOps Cost Manager",
    email: "manager@primary.org",
    is_active: true,
  },
  organization: {
    id: "11111111-1111-1111-1111-111111111111",
    name: "Primary Demo Org",
    slug: "primary-org",
    default_currency: "INR",
  },
  role: "FINOPS_MANAGER" as const,
  isAuthenticated: true,
  isLoading: false,
  error: null,
  login: vi.fn(),
  logout: vi.fn(),
  refreshProfile: vi.fn(),
  clearError: vi.fn(),
};

vi.mock("../context/AuthContext", () => ({
  useAuth: () => mockAuthValue,
  AuthProvider: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
}));

const mockTeams: Team[] = [
  {
    id: "00000003-0000-0000-0000-000000000001",
    organization_id: "11111111-1111-1111-1111-111111111111",
    name: "Engineering",
    cost_center_code: "CC-ENG-01",
  },
];

const mockProjects: Project[] = [
  {
    id: "00000004-0000-0000-0000-000000000001",
    organization_id: "11111111-1111-1111-1111-111111111111",
    team_id: "00000003-0000-0000-0000-000000000001",
    name: "Cloud Platform",
    is_archived: false,
  },
];

const mockBudgets: Budget[] = [
  {
    id: "0000000b-0000-0000-0000-000000000001",
    organization_id: "11111111-1111-1111-1111-111111111111",
    scope: "ORGANIZATION",
    team_id: null,
    team_name: null,
    project_id: null,
    project_name: null,
    name: "FY24 Q1 Global Cloud Cap",
    amount: "50000.0000",
    period: "MONTHLY",
    alert_threshold_percent: 80,
    revision: 1,
    is_active: true,
    created_at: "2024-01-01T00:00:00Z",
    current_spend: "42000.0000",
    remaining_amount: "8000.0000",
    utilization_percent: "84.00",
    status: "WARNING",
    currency: "INR",
  },
  {
    id: "0000000b-0000-0000-0000-000000000002",
    organization_id: "11111111-1111-1111-1111-111111111111",
    scope: "PROJECT",
    team_id: null,
    team_name: null,
    project_id: "00000004-0000-0000-0000-000000000001",
    project_name: "Cloud Platform",
    name: "Platform Core Infrastructure",
    amount: "15000.0000",
    period: "MONTHLY",
    alert_threshold_percent: 85,
    revision: 1,
    is_active: true,
    created_at: "2024-01-01T00:00:00Z",
    current_spend: "8500.0000",
    remaining_amount: "6500.0000",
    utilization_percent: "56.67",
    status: "OK",
    currency: "INR",
  },
];

const mockAlerts: { items: Alert[]; total: number; page: number; page_size: number } = {
  items: [
    {
      id: "0000000c-0000-0000-0000-000000000001",
      organization_id: "11111111-1111-1111-1111-111111111111",
      scope: "ORGANIZATION",
      budget_id: "0000000b-0000-0000-0000-000000000001",
      budget_name: "FY24 Q1 Global Cloud Cap",
      team_id: null,
      team_name: null,
      project_id: null,
      project_name: null,
      period_start_date: "2024-03-01",
      severity: "WARNING",
      alert_type: "THRESHOLD_BREACH",
      title: "Budget Warning: FY24 Q1 Global Cloud Cap",
      message: "Budget FY24 Q1 Global Cloud Cap has exceeded warning threshold: 84.00% utilized.",
      is_acknowledged: false,
      acknowledged_by: null,
      acknowledged_by_name: null,
      created_at: "2024-03-01T10:00:00Z",
    },
  ],
  total: 1,
  page: 1,
  page_size: 20,
};

function renderBudgets() {
  return render(
    <MemoryRouter initialEntries={["/budgets"]}>
      <BudgetsPage />
    </MemoryRouter>
  );
}

describe("Budgets & Alert Center Page", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(budgetService, "listBudgets").mockResolvedValue(mockBudgets);
    vi.spyOn(budgetService, "listAlerts").mockResolvedValue(mockAlerts);
    vi.spyOn(budgetService, "getUnreadCount").mockResolvedValue({ unread_count: 1 });
    vi.spyOn(projectService, "listTeams").mockResolvedValue(mockTeams);
    vi.spyOn(projectService, "listProjects").mockResolvedValue(mockProjects);
  });

  it("renders page title, summary metrics, and budget cards with utilization progress", async () => {
    renderBudgets();

    expect(screen.getByText("Budget Management & Alert Center")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("FY24 Q1 Global Cloud Cap")).toBeInTheDocument();
      expect(screen.getByText("Platform Core Infrastructure")).toBeInTheDocument();
      expect(screen.getByText("84.0% utilized")).toBeInTheDocument();
      expect(screen.getByText("WARNING")).toBeInTheDocument();
    });
  });

  it("triggers stored procedure evaluation when clicking Evaluate Budgets Now", async () => {
    const evalSpy = vi.spyOn(budgetService, "evaluateBudgets").mockResolvedValue({
      status: "SUCCESS",
      budgets_evaluated: 2,
      alerts_generated: 1,
      message: "Stored procedure proc_evaluate_budgets executed successfully.",
    });

    renderBudgets();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Evaluate Budgets Now/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Evaluate Budgets Now/i }));

    await waitFor(() => {
      expect(evalSpy).toHaveBeenCalled();
      expect(screen.getByText(/Evaluated 2 active budgets/i)).toBeInTheDocument();
    });
  });

  it("navigates to Alert Center tab and allows acknowledging unread alert", async () => {
    const ackSpy = vi.spyOn(budgetService, "acknowledgeAlert").mockResolvedValue({
      ...mockAlerts.items[0],
      is_acknowledged: true,
      acknowledged_by_name: "Manager",
    });

    renderBudgets();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Alert Center/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Alert Center/i }));

    await waitFor(() => {
      expect(screen.getByText("Budget FY24 Q1 Global Cloud Cap has exceeded warning threshold: 84.00% utilized.")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Acknowledge" })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: "Acknowledge" }));

    await waitFor(() => {
      expect(ackSpy).toHaveBeenCalledWith("0000000c-0000-0000-0000-000000000001");
    });
  });
});
