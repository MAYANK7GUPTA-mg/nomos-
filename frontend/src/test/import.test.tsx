/**
 * Vitest tests for Billing CSV Ingestion view.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../design-system";
import { ImportPage } from "../pages/ImportPage";
import * as costService from "../services/cost";
import { CloudAccount, IngestionBatch } from "../types/cost";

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

const mockBatches: IngestionBatch[] = [
  {
    id: "batch-1111-2222-3333-444455556666",
    organization_id: "11111111-1111-1111-1111-111111111111",
    source_type: "CSV_UPLOAD",
    dedup_confidence: "PROVIDER_ID_EXACT",
    restatement_mode: "PRESERVE_EXISTING",
    file_name: "sample_billing.csv",
    status: "COMPLETED",
    total_rows: 23,
    ingested_rows: 20,
    revised_rows: 0,
    duplicate_rows: 1,
    conflict_skipped_rows: 0,
    unallocated_rows: 20,
    created_at: "2024-01-15T10:00:00Z",
  },
];

function renderImportPage() {
  return render(
    <MemoryRouter initialEntries={["/import"]}>
      <ToastProvider>
        <ImportPage />
      </ToastProvider>
    </MemoryRouter>
  );
}

describe("Billing CSV Ingestion View", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockAuthValue.role = "FINOPS_MANAGER";
    vi.spyOn(costService, "getCloudAccounts").mockResolvedValue(mockAccounts);
    vi.spyOn(costService, "getIngestionBatches").mockResolvedValue(mockBatches);
  });

  it("renders upload form and recent batches audit log for FINOPS_MANAGER", async () => {
    renderImportPage();

    expect(screen.getByText("Billing Data Ingestion")).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText(/Target Cloud Account:/i)).toBeInTheDocument();
      expect(screen.getByText("Recent Ingestion Batches")).toBeInTheDocument();
      expect(screen.getByText("sample_billing.csv")).toBeInTheDocument();
      expect(screen.getByText("COMPLETED")).toBeInTheDocument();
    });
  });

  it("handles CSV file upload and displays ingestion summary", async () => {
    const mockUploadResponse = {
      batch_id: "new-batch-1234-5678",
      status: "COMPLETED",
      total_rows: 23,
      ingested_rows: 20,
      duplicate_rows: 1,
      error_rows: 2,
      message: "Successfully processed 23 rows: 20 ingested, 1 duplicates skipped, 2 errors.",
      errors: [
        {
          id: 1,
          row_number: 23,
          raw_snippet: '{"billing_date": "invalid"}',
          error_message: "Invalid billing_date format; expected YYYY-MM-DD.",
          created_at: "2024-01-15T10:05:00Z",
        },
      ],
    };

    vi.spyOn(costService, "uploadCostCsv").mockResolvedValue(mockUploadResponse);

    renderImportPage();

    await waitFor(() => {
      expect(screen.getByText("sample_billing.csv")).toBeInTheDocument();
    });

    const fileLabel = screen.getByText("Select CSV File");
    expect(fileLabel).toBeInTheDocument();

    const hiddenInput = document.getElementById("csv-file-input") as HTMLInputElement;
    const testFile = new File([
      "billing_date,service_name,resource_id,original_cost_amount,original_currency\n2024-01-01,EC2,i-123,1.25,USD",
    ], "test.csv", {
      type: "text/csv",
    });

    fireEvent.change(hiddenInput, { target: { files: [testFile] } });

    await waitFor(() => {
      expect(screen.getByText("test.csv")).toBeInTheDocument();
    });

    const uploadBtn = screen.getByText("Upload & Ingest Billing Data");
    fireEvent.click(uploadBtn);

    await waitFor(() => {
      expect(screen.getByText(/Ingestion Complete/i)).toBeInTheDocument();
      expect(screen.getByText("Row-Level Validation Errors Captured (1)")).toBeInTheDocument();
      expect(screen.getByText("Invalid billing_date format; expected YYYY-MM-DD.")).toBeInTheDocument();
    });
  });

  it("shows access restricted alert when role is VIEWER", async () => {
    // Set role to VIEWER
    (mockAuthValue as { role: string }).role = "VIEWER";

    renderImportPage();

    expect(screen.getByText("Access Restricted")).toBeInTheDocument();
    expect(screen.getByText(/does not have permission to ingest billing files/i)).toBeInTheDocument();
  });

  it("removes a previously uploaded CSV batch after confirmation", async () => {
    vi.spyOn(costService, "deleteIngestionBatch").mockResolvedValue({
      batch_id: "batch-1111-2222-3333-444455556666",
      file_name: "sample_billing.csv",
      deleted_cost_records: 20,
      message: "Removed 'sample_billing.csv' and deleted 20 cost record(s).",
    });

    renderImportPage();

    await waitFor(() => {
      expect(screen.getByText("sample_billing.csv")).toBeInTheDocument();
    });

    const removeBtn = screen.getByRole("button", { name: /Remove batch sample_billing\.csv/i });
    fireEvent.click(removeBtn);

    expect(screen.getByText("Remove Uploaded CSV Batch")).toBeInTheDocument();

    const confirmBtn = screen.getByRole("button", { name: /Remove CSV Batch/i });
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(costService.deleteIngestionBatch).toHaveBeenCalledWith(
        "batch-1111-2222-3333-444455556666"
      );
      expect(screen.queryByText("sample_billing.csv")).not.toBeInTheDocument();
    });
  });
});
