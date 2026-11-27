/**
 * Vitest tests for Cost Allocations management view.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #24–28).
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AllocationsPage } from "../pages/AllocationsPage";
import { allocationService } from "../services/allocation";
import { projectService } from "../services/project";
import type { AllocationRule, AllocationSummary, UnallocatedCostRecord } from "../types/allocation";
import type { Project } from "../types/project";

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

const mockProjects: Project[] = [
  {
    id: "00000004-0000-0000-0000-000000000001",
    organization_id: "11111111-1111-1111-1111-111111111111",
    team_id: "00000003-0000-0000-0000-000000000001",
    name: "Cloud Platform",
    is_archived: false,
  },
  {
    id: "00000004-0000-0000-0000-000000000002",
    organization_id: "11111111-1111-1111-1111-111111111111",
    team_id: "00000003-0000-0000-0000-000000000002",
    name: "Customer Analytics",
    is_archived: false,
  },
];

const mockRules: AllocationRule[] = [
  {
    id: "00000008-0000-0000-0000-000000000001",
    organization_id: "11111111-1111-1111-1111-111111111111",
    priority: 10,
    rule_name: "Production Shared DB Split",
    rule_type: "SHARED_SPLIT",
    match_provider: "AWS",
    match_service_pattern: "rds.*",
    match_tag_key: "Environment",
    match_tag_value: "Production",
    is_active: true,
    created_at: "2024-01-01T00:00:00Z",
    targets: [
      {
        id: "00000009-0000-0000-0000-000000000001",
        project_id: "00000004-0000-0000-0000-000000000001",
        project_name: "Cloud Platform",
        allocation_percentage: "60.00",
      },
      {
        id: "00000009-0000-0000-0000-000000000002",
        project_id: "00000004-0000-0000-0000-000000000002",
        project_name: "Customer Analytics",
        allocation_percentage: "40.00",
      },
    ],
  },
];

const mockSummary: AllocationSummary = {
  total_cost_records: 50,
  allocated_cost_records: 45,
  unallocated_cost_records: 5,
  total_converted_amount: "50000.0000",
  total_allocated_amount: "45000.0000",
  total_unallocated_amount: "5000.0000",
  allocation_percentage: "90.00",
  currency: "INR",
  by_team: [],
  by_project: [],
};

const mockUnallocatedResponse = {
  items: [
    {
      cost_record_id: 101,
      billing_date: "2024-03-01",
      service_name: "AmazonS3",
      resource_id: "shared-backup-bucket",
      resource_name: "shared-backup-bucket",
      original_cost_amount: "100.0000",
      original_currency: "USD",
      converted_cost_amount: "8350.0000",
      converted_currency: "INR",
      allocated_amount: "0.0000",
      residual_amount: "8350.0000",
      tags_json: { Type: "SharedStorage" },
    } as UnallocatedCostRecord,
  ],
  total: 1,
  page: 1,
  page_size: 20,
};

function renderAllocations() {
  return render(
    <MemoryRouter initialEntries={["/allocations"]}>
      <AllocationsPage />
    </MemoryRouter>
  );
}

describe("Cost Allocations Page", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(allocationService, "listRules").mockResolvedValue(mockRules);
    vi.spyOn(allocationService, "getAllocationSummary").mockResolvedValue(mockSummary);
    vi.spyOn(allocationService, "getUnallocatedCosts").mockResolvedValue(mockUnallocatedResponse);
    vi.spyOn(projectService, "listProjects").mockResolvedValue(mockProjects);
  });

  it("renders page header and rules list with targets", async () => {
    renderAllocations();

    expect(screen.getByText("Cost Allocation Management")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Production Shared DB Split")).toBeInTheDocument();
      expect(screen.getByText("Cloud Platform")).toBeInTheDocument();
      expect(screen.getByText("60.00%")).toBeInTheDocument();
      expect(screen.getByText("Customer Analytics")).toBeInTheDocument();
      expect(screen.getByText("40.00%")).toBeInTheDocument();
    });
  });

  it("switches to unallocated lines tab and renders unallocated line items", async () => {
    renderAllocations();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Unallocated Cost Lines/i })).toBeInTheDocument();
    });

    const unallocTab = screen.getByRole("button", { name: /Unallocated Cost Lines/i });
    fireEvent.click(unallocTab);

    await waitFor(() => {
      expect(screen.getByText("shared-backup-bucket")).toBeInTheDocument();
      expect(screen.getByText("AmazonS3")).toBeInTheDocument();
    });
  });

  it("opens automated run allocation modal and executes allocation engine", async () => {
    const applySpy = vi.spyOn(allocationService, "applyAllocations").mockResolvedValue({
      status: "SUCCESS",
      total_processed: 5,
      allocated_count: 4,
      remaining_unallocated: 1,
      direct_tag_matched_count: 2,
      rule_matched_count: 2,
    });

    renderAllocations();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Run Allocation Engine/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Run Allocation Engine/i }));

    expect(screen.getByText("Execute Allocation Engine")).toBeInTheDocument();

    const executeBtn = screen.getByRole("button", { name: "Run Allocation Now" });
    fireEvent.click(executeBtn);

    await waitFor(() => {
      expect(applySpy).toHaveBeenCalled();
    });
  });

  it("edits an existing project name from the Manage Projects dialog", async () => {
    const updateSpy = vi.spyOn(projectService, "updateProject").mockResolvedValue({
      ...mockProjects[0],
      name: "Cloud Platform Core",
      description: "Renamed project",
    });

    renderAllocations();

    await waitFor(() => {
      expect(screen.getByRole("button", { name: /Manage Projects/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Manage Projects/i }));

    expect(await screen.findByText("Existing Projects (2)")).toBeInTheDocument();
    const editButtons = screen.getAllByRole("button", { name: /^Edit$/i });
    fireEvent.click(editButtons[0]);

    const nameInput = screen.getByLabelText(/Project Name/i);
    fireEvent.change(nameInput, { target: { value: "Cloud Platform Core" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Changes" }));

    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith("00000004-0000-0000-0000-000000000001", {
        name: "Cloud Platform Core",
        description: "",
      });
    });
  });
});
