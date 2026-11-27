/**
 * Vitest tests for Cost Records Explorer view.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AuthProvider } from "../context/AuthContext";
import { CostRecordsPage } from "../pages/CostRecordsPage";
import * as costService from "../services/cost";
import { CloudAccount, CostRecordsPaginatedResponse } from "../types/cost";

const mockAccounts: CloudAccount[] = [
  {
    id: "00000007-1111-0000-0000-000000000001",
    organization_id: "11111111-1111-1111-1111-111111111111",
    provider: "AWS",
    connection_mode: "SYNTHETIC",
    account_name: "Primary AWS Production",
    account_identifier: "123456789012",
    is_active: true,
    created_at: "2024-01-01T00:00:00Z",
  },
];

const mockPaginatedRecords: CostRecordsPaginatedResponse = {
  items: [
    {
      id: 1,
      organization_id: "11111111-1111-1111-1111-111111111111",
      cloud_account_id: "00000007-1111-0000-0000-000000000001",
      billing_date: "2024-01-15",
      service_name: "AmazonEC2",
      resource_id: "i-0a1b2c3d4e5f67890",
      resource_name: "prod-api-server-01",
      region: "ap-south-1",
      usage_quantity: "720.000000",
      pricing_unit: "Hrs",
      original_cost_amount: "120.5000",
      original_currency: "USD",
      converted_cost_amount: "10061.7500",
      converted_currency: "INR",
      exchange_rate: "83.500000",
      tags_json: { Environment: "Production", Project: "Cloud Platform" },
      created_at: "2024-01-15T12:00:00Z",
    },
  ],
  total: 1,
  page: 1,
  page_size: 25,
  total_pages: 1,
};

function renderCostRecords() {
  return render(
    <MemoryRouter initialEntries={["/costs"]}>
      <AuthProvider>
        <CostRecordsPage />
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("Cost Records Explorer View", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(costService, "getCloudAccounts").mockResolvedValue(mockAccounts);
    vi.spyOn(costService, "getCostRecords").mockResolvedValue(mockPaginatedRecords);
  });

  it("renders filter toolbar and paginated cost records table", async () => {
    renderCostRecords();

    expect(screen.getByText("Cost Records Explorer")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("prod-api-server-01")).toBeInTheDocument();
      expect(screen.getByText("AmazonEC2")).toBeInTheDocument();
      expect(screen.getByText("ap-south-1")).toBeInTheDocument();
      expect(screen.getByText(/Showing/)).toBeInTheDocument();
      expect(screen.getByText(/1 to 1/)).toBeInTheDocument();
    });
  });

  it("triggers search and filter queries on user input", async () => {
    renderCostRecords();

    await waitFor(() => {
      expect(screen.getByText("AmazonEC2")).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText(/Filter by resource ID/i);
    fireEvent.change(searchInput, { target: { value: "prod-api" } });

    await waitFor(() => {
      expect(costService.getCostRecords).toHaveBeenCalledWith(
        expect.objectContaining({
          search: "prod-api",
        })
      );
    });
  });
});
