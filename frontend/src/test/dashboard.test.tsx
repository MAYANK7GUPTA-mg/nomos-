/**
 * Vitest tests for Executive Spend Dashboard component.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import React from "react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { DashboardPage } from "../pages/DashboardPage";
import * as costService from "../services/cost";

// Mock Recharts ResponsiveContainer for jsdom environment
vi.mock("recharts", async () => {
  const original = await vi.importActual<Record<string, unknown>>("recharts");
  return {
    ...original,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div className="recharts-mock-container" style={{ width: 500, height: 300 }}>
        {children}
      </div>
    ),
  };
});

const mockSummary = {
  total_expenditure: "15540.5000",
  current_month_expenditure: "6250.2500",
  previous_month_expenditure: "4800.0000",
  mom_percentage_change: 30.21,
  total_cost_records: 145,
  active_cloud_accounts: 3,
  total_ingestion_batches: 5,
  currency: "INR",
};

const mockTrends = [
  { billing_month: "2024-01", total_spend: "4490.2500", currency: "INR" },
  { billing_month: "2024-02", total_spend: "4800.0000", currency: "INR" },
  { billing_month: "2024-03", total_spend: "6250.2500", currency: "INR" },
];

const mockServiceBreakdown = [
  { key: "AmazonEC2", label: "AmazonEC2", spend: "8200.0000", percentage: 52.76, currency: "INR" },
  { key: "Storage", label: "Storage", spend: "4100.0000", percentage: 26.38, currency: "INR" },
];

const mockTeamBreakdown = [
  { key: "Engineering", label: "Engineering", spend: "11500.0000", percentage: 74.0, currency: "INR", secondary_label: "CC-ENG-01" },
  { key: "Data Science", label: "Data Science", spend: "4040.5000", percentage: 26.0, currency: "INR", secondary_label: "CC-DS-01" },
];

const mockProjectBreakdown = [
  { key: "Cloud Platform", label: "Cloud Platform", spend: "8200.0000", percentage: 52.76, currency: "INR", secondary_label: "Engineering" },
];

function renderDashboard() {
  return render(
    <MemoryRouter initialEntries={["/dashboard"]}>
      <AuthProvider>
        <DashboardPage />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("Executive Spend Dashboard", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(costService, "getCostSummary").mockResolvedValue(mockSummary);
    vi.spyOn(costService, "getMonthlyTrends").mockResolvedValue(mockTrends);
    vi.spyOn(costService, "getServiceBreakdown").mockResolvedValue(mockServiceBreakdown);
    vi.spyOn(costService, "getTeamBreakdown").mockResolvedValue(mockTeamBreakdown);
    vi.spyOn(costService, "getProjectBreakdown").mockResolvedValue(mockProjectBreakdown);
  });

  it("renders page title and executive KPI metric cards", async () => {
    renderDashboard();

    expect(screen.getByText("Executive Spend Dashboard")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("Total Cloud Spend")).toBeInTheDocument();
      expect(screen.getByText("Latest Month Spend")).toBeInTheDocument();
      expect(screen.getByText("Preceding Month Spend")).toBeInTheDocument();
      expect(screen.getByText("Platform Footprint")).toBeInTheDocument();
      expect(screen.getByText("145")).toBeInTheDocument(); // total records
    });
  });

  it("renders breakdown tables and interactive preset buttons", async () => {
    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Spend by Cloud Service")).toBeInTheDocument();
      expect(screen.getByText("Department & Team Allocation")).toBeInTheDocument();
      expect(screen.getAllByText("Engineering").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("Data Science")).toBeInTheDocument();
    });

    // Click Q1 2024 preset
    const q1Btn = screen.getByText("Q1 2024 (Demo)");
    fireEvent.click(q1Btn);

    const startInput = screen.getByLabelText("Filter start date") as HTMLInputElement;
    const endInput = screen.getByLabelText("Filter end date") as HTMLInputElement;
    expect(startInput.value).toBe("2024-01-01");
    expect(endInput.value).toBe("2024-03-31");
  });

  it("handles and renders API error state gracefully", async () => {
    vi.spyOn(costService, "getCostSummary").mockRejectedValue(new Error("Database connection timed out"));
    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText("Database connection timed out")).toBeInTheDocument();
    });
  });
});
