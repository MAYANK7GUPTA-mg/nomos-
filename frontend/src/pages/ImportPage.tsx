/**
 * Cost CSV Ingestion and Batch Audit view.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 * Restricted to SYSTEM_ADMIN and FINOPS_MANAGER roles (§4.2).
 * Enterprise FinOps Redesign.
 */

import React, { useCallback, useEffect, useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import {
  CheckCircle2,
  Cloud,
  CreditCard,
  FileSpreadsheet,
  Plus,
  RotateCcw,
  ShieldAlert,
  Trash2,
  Upload,
  UploadCloud,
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
  SkeletonTableRows,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  useToast,
} from "../design-system";
import {
  createCloudAccount,
  deleteIngestionBatch,
  getBatchRowErrors,
  getCloudAccounts,
  getIngestionBatches,
  uploadCostCsv,
} from "../services/cost";
import {
  CloudAccount,
  CsvIngestResponse,
  IngestionBatch,
  IngestionRowError,
} from "../types/cost";

const MAX_CSV_BYTES = 50 * 1024 * 1024;
const REQUIRED_CSV_COLUMNS = [
  "billing_date",
  "service_name",
  "resource_id",
  "original_cost_amount",
  "original_currency",
];
const ACCEPTED_CSV_MIME_TYPES = new Set([
  "text/csv",
  "application/csv",
  "application/vnd.ms-excel",
  "text/plain",
  "application/octet-stream",
]);

function parseCsvHeader(line: string): string[] {
  const columns: string[] = [];
  let value = "";
  let quoted = false;
  for (let index = 0; index < line.length; index += 1) {
    const character = line[index];
    if (character === '\"') {
      if (quoted && line[index + 1] === '\"') {
        value += '\"';
        index += 1;
      } else {
        quoted = !quoted;
      }
    } else if (character === "," && !quoted) {
      columns.push(value.trim().replace(/^\uFEFF/, "").toLowerCase());
      value = "";
    } else {
      value += character;
    }
  }
  columns.push(value.trim().replace(/^\uFEFF/, "").toLowerCase());
  return columns;
}

async function validateCsvFile(file: File): Promise<string | null> {
  if (!file.name.toLowerCase().endsWith(".csv") && !file.name.toLowerCase().endsWith(".txt")) {
    return "Only CSV files (.csv or .txt) are accepted.";
  }
  if (file.size > MAX_CSV_BYTES) {
    return "The selected file exceeds the 50 MB upload limit.";
  }
  if (file.type && !ACCEPTED_CSV_MIME_TYPES.has(file.type.toLowerCase())) {
    return "The selected file must use a CSV-compatible file type.";
  }
  try {
    const headerSlice = file.slice(0, 64 * 1024);
    const preview = typeof headerSlice.text === "function"
      ? await headerSlice.text()
      : await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result ?? ""));
          reader.onerror = () => reject(reader.error);
          reader.readAsText(headerSlice, "UTF-8");
        });
    const firstLine = preview.replace(/^\uFEFF/, "").split(/\r?\n/, 1)[0];
    const headers = new Set(parseCsvHeader(firstLine));
    const missing = REQUIRED_CSV_COLUMNS.filter((column) => !headers.has(column));
    return missing.length ? `Missing required CSV column(s): ${missing.join(", ")}.` : null;
  } catch {
    return "The file could not be read. Please select a UTF-8 CSV file.";
  }
}

export const ImportPage = () => {
  const { role, organization } = useAuth();
  const { toast } = useToast();
  const location = useLocation();
  const navigate = useNavigate();

  // Cloud accounts state
  const [cloudAccounts, setCloudAccounts] = useState<CloudAccount[]>([]);
  const [selectedAccountId, setSelectedAccountId] = useState<string>("");
  const [isAddAccountOpen, setIsAddAccountOpen] = useState<boolean>(false);
  const [newProvider, setNewProvider] = useState<"AWS" | "AZURE">("AZURE");
  const [newConnectionMode, setNewConnectionMode] = useState<"CSV_ONLY" | "SYNTHETIC">("SYNTHETIC");
  const [newAccountName, setNewAccountName] = useState<string>("");
  const [newAccountIdentifier, setNewAccountIdentifier] = useState<string>("");
  const [accountFormError, setAccountFormError] = useState<string | null>(null);
  const [isCreatingAccount, setIsCreatingAccount] = useState<boolean>(false);

  // File upload state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploadResult, setUploadResult] = useState<CsvIngestResponse | null>(null);

  // Batches, removal, and error inspection state
  const [batches, setBatches] = useState<IngestionBatch[]>([]);
  const [batchesLoading, setBatchesLoading] = useState<boolean>(true);
  const [inspectedBatchId, setInspectedBatchId] = useState<string | null>(null);
  const [batchErrors, setBatchErrors] = useState<IngestionRowError[]>([]);
  const [errorsLoading, setErrorsLoading] = useState<boolean>(false);
  const [batchToDelete, setBatchToDelete] = useState<IngestionBatch | null>(null);
  const [isDeletingBatch, setIsDeletingBatch] = useState<boolean>(false);
  const [deleteBatchError, setDeleteBatchError] = useState<string | null>(null);

  const isAuthorized =
    role === "OWNER" || role === "ADMIN" || role === "SYSTEM_ADMIN" || role === "FINOPS_MANAGER";

  const activeCloudAccounts = cloudAccounts.filter((acc) => acc.is_active);

  const loadData = useCallback(async () => {
    if (!isAuthorized) return;
    setBatchesLoading(true);
    try {
      const [accs, batchList] = await Promise.all([
        getCloudAccounts(true),
        getIngestionBatches(20),
      ]);
      setCloudAccounts(accs);
      setBatches(batchList);
      const firstActive = accs.find((a) => a.is_active);
      if (firstActive && !selectedAccountId) {
        setSelectedAccountId(firstActive.id);
      }
    } catch (err) {
      console.error("Failed to load cloud accounts or batches:", err);
    } finally {
      setBatchesLoading(false);
    }
  }, [isAuthorized, selectedAccountId]);

  const handleCreateAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setAccountFormError(null);
    if (newAccountName.trim().length < 2 || newAccountIdentifier.trim().length < 2) {
      setAccountFormError("Account name and identifier must each be at least 2 characters.");
      return;
    }

    setIsCreatingAccount(true);
    try {
      const created = await createCloudAccount({
        provider: newProvider,
        connection_mode: newConnectionMode,
        account_name: newAccountName.trim(),
        account_identifier: newAccountIdentifier.trim(),
      });
      setCloudAccounts((prev) => [...prev, created]);
      setSelectedAccountId(created.id);
      setNewAccountName("");
      setNewAccountIdentifier("");
      setIsAddAccountOpen(false);
      toast({
        title: "Cloud Account Registered",
        message: `[${created.provider}] ${created.account_name} (${created.account_identifier}) is active for imports.`,
        variant: "success",
      });
    } catch (err) {
      setAccountFormError(
        err instanceof Error ? err.message : "Failed to register cloud account."
      );
    } finally {
      setIsCreatingAccount(false);
    }
  };

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    const state = location.state as { preselectedFile?: File } | null;
    const preselected = state?.preselectedFile;
    if (!preselected) return;

    setSelectedFile(null);
    setUploadResult(null);
    void validateCsvFile(preselected).then((validationError) => {
      setUploadError(validationError);
      setSelectedFile(validationError ? null : preselected);
    });
    navigate(location.pathname, { replace: true, state: null });
  }, [location.state, location.pathname, navigate]);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSelectedFile(null);
    const validationError = await validateCsvFile(file);
    setUploadError(validationError);
    setSelectedFile(validationError ? null : file);
    setUploadResult(null);
  };

  const handleDrop = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      const file = e.dataTransfer.files[0];
      setSelectedFile(null);
      setUploadError(null);
      void validateCsvFile(file).then((validationError) => {
        setUploadError(validationError);
        setSelectedFile(validationError ? null : file);
      });
      setUploadResult(null);
    }
  };

  const handleDragOver = (e: React.DragEvent<HTMLDivElement>) => {
    e.preventDefault();
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFile) {
      setUploadError("Please select a CSV file to upload.");
      return;
    }

    const validationError = await validateCsvFile(selectedFile);
    if (validationError) {
      setUploadError(validationError);
      setSelectedFile(null);
      return;
    }

    setIsUploading(true);
    setUploadError(null);
    setUploadResult(null);

    try {
      const result = await uploadCostCsv(selectedFile, selectedAccountId || undefined);
      setUploadResult(result);
      setSelectedFile(null);
      // Reload batches list
      const updatedBatches = await getIngestionBatches(20);
      setBatches(updatedBatches);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "CSV upload failed.");
    } finally {
      setIsUploading(false);
    }
  };

  const handleInspectErrors = async (batchId: string) => {
    setInspectedBatchId(batchId);
    setErrorsLoading(true);
    try {
      const errors = await getBatchRowErrors(batchId, 200);
      setBatchErrors(errors);
    } catch (err) {
      console.error("Failed to fetch batch errors:", err);
      setBatchErrors([]);
    } finally {
      setErrorsLoading(false);
    }
  };

  const handleConfirmDeleteBatch = async () => {
    if (!batchToDelete || isDeletingBatch) return;
    setIsDeletingBatch(true);
    setDeleteBatchError(null);
    try {
      const result = await deleteIngestionBatch(batchToDelete.id);
      setBatches((prev) => prev.filter((item) => item.id !== batchToDelete.id));
      if (uploadResult?.batch_id === batchToDelete.id) {
        setUploadResult(null);
      }
      if (inspectedBatchId === batchToDelete.id) {
        setInspectedBatchId(null);
        setBatchErrors([]);
      }
      setBatchToDelete(null);
      toast({
        title: "CSV Batch Removed",
        message: result.message,
        variant: "success",
      });
    } catch (err) {
      setDeleteBatchError(
        err instanceof Error ? err.message : "Failed to remove ingestion batch."
      );
    } finally {
      setIsDeletingBatch(false);
    }
  };

  if (!isAuthorized) {
    return (
      <div className="unauthorized-view py-12">
        <Card className="max-w-xl mx-auto border-rose-200 bg-rose-50/50">
          <CardContent className="p-8 text-center space-y-4">
            <div className="w-12 h-12 rounded-full bg-rose-100 text-rose-600 flex items-center justify-center mx-auto">
              <ShieldAlert className="w-6 h-6" />
            </div>
            <h2 className="text-xl font-bold text-slate-900">Access Restricted</h2>
            <p className="text-sm text-slate-600">
              Your role (<strong>{role}</strong>) does not have permission to ingest billing files.
              Only <strong>FINOPS_MANAGER</strong> or <strong>SYSTEM_ADMIN</strong> can initiate CSV imports.
            </p>
            <Link to="/dashboard">
              <Button variant="primary" size="md" className="mt-4">
                Return to Dashboard
              </Button>
            </Link>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="import-view space-y-6">
      {/* Page Header */}
      <PageHeader
        tag="Data Ingestion & Normalization"
        title="Billing Data Ingestion"
        subtitle={
          <span>
            Upload multi-cloud cost CSV files into <strong>{organization?.name}</strong>.
            All line items are validated, deduplicated, and converted to {organization?.default_currency}.
          </span>
        }
        actions={
          <div className="flex items-center gap-2 flex-wrap">
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Plus className="w-4 h-4" />}
              onClick={() => {
                setAccountFormError(null);
                setIsAddAccountOpen(true);
              }}
            >
              Add Cloud Account
            </Button>
            <Link to="/costs" className="btn btn-secondary" aria-label="View Cost Records">
              <Button variant="outline" size="sm" leftIcon={<CreditCard className="w-4 h-4" />}>
                View Cost Records
              </Button>
            </Link>
          </div>
        }
      />

      {/* Registered Cloud Accounts Card */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2">
              <Cloud className="w-4 h-4 text-blue-600" aria-hidden="true" />
              <CardTitle>Registered Cloud Accounts</CardTitle>
            </div>
            <Badge variant={activeCloudAccounts.length > 0 ? "success" : "warning"}>
              {activeCloudAccounts.length} Active
            </Badge>
          </div>
        </CardHeader>
        <CardContent>
          {cloudAccounts.length === 0 ? (
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-lg border border-amber-200 bg-amber-50 p-4 text-xs text-amber-900">
              <span>
                No cloud accounts are registered in <strong>{organization?.name}</strong> yet. Register an
                AWS or Azure account (CSV Only or Synthetic) before importing billing CSVs.
              </span>
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Plus className="w-3.5 h-3.5" />}
                onClick={() => {
                  setAccountFormError(null);
                  setIsAddAccountOpen(true);
                }}
              >
                Add Cloud Account
              </Button>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {cloudAccounts.map((acc) => {
                const isSelected = acc.id === selectedAccountId;
                return (
                  <button
                    key={acc.id}
                    type="button"
                    disabled={!acc.is_active}
                    onClick={() => acc.is_active && setSelectedAccountId(acc.id)}
                    className={`text-left rounded-lg border p-3 transition-colors cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed ${
                      isSelected
                        ? "border-blue-500 bg-blue-50/50"
                        : "border-slate-200 bg-white hover:border-slate-300"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2 mb-1">
                      <Badge variant="info">{acc.provider}</Badge>
                      <Badge variant={acc.is_active ? "success" : "neutral"}>
                        {acc.is_active ? "Active" : "Inactive"}
                      </Badge>
                    </div>
                    <p className="text-xs font-semibold text-slate-900 truncate">{acc.account_name}</p>
                    <p className="text-[11px] text-slate-500 font-mono truncate">
                      {acc.account_identifier} · {acc.connection_mode}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Upload Form Card */}
      <Card className="upload-card">
        <CardHeader>
          <CardTitle>Upload Billing Dataset</CardTitle>
          <p className="text-xs text-slate-500">
            Select a target cloud account and drop your standardized billing CSV.
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleUpload} className="space-y-4">
            <div className="form-group max-w-lg">
              <label htmlFor="cloud-account-select" className="ds-label font-semibold text-slate-700 text-xs">
                Target Cloud Account:
              </label>
              <select
                id="cloud-account-select"
                value={selectedAccountId}
                onChange={(e) => setSelectedAccountId(e.target.value)}
                className="ds-select select-control text-xs mt-1"
              >
                {activeCloudAccounts.length === 0 ? (
                  <option value="">No active cloud accounts registered</option>
                ) : (
                  activeCloudAccounts.map((acc) => (
                    <option key={acc.id} value={acc.id}>
                      [{acc.provider}] {acc.account_name} ({acc.account_identifier})
                    </option>
                  ))
                )}
              </select>
              <span className="field-hint text-xs text-slate-500 block mt-1">
                Cost line items in the CSV without an explicit cloud_account_id will map to this account.
              </span>
            </div>

            {/* Drag & Drop Zone */}
            <div
              className={`dropzone border-2 border-dashed rounded-xl p-8 text-center transition-colors cursor-pointer ${
                selectedFile
                  ? "border-blue-500 bg-blue-50/50 dropzone-active"
                  : "border-slate-300 hover:border-blue-400 bg-slate-50"
              }`}
              onDrop={handleDrop}
              onDragOver={handleDragOver}
            >
              <div className="dropzone-content flex flex-col items-center justify-center space-y-3">
                <div className="w-12 h-12 rounded-full bg-blue-100 text-blue-600 flex items-center justify-center shadow-sm">
                  <FileSpreadsheet className="w-6 h-6" aria-hidden="true" />
                </div>
                {selectedFile ? (
                  <div className="space-y-1">
                    <p className="dropzone-filename text-sm font-semibold text-slate-900">
                      <strong>{selectedFile.name}</strong> ({(selectedFile.size / 1024).toFixed(1)} KB)
                    </p>
                    <button
                      type="button"
                      className="btn-link text-xs text-blue-600 hover:underline font-medium"
                      onClick={() => setSelectedFile(null)}
                    >
                      Change File
                    </button>
                  </div>
                ) : (
                  <div className="space-y-2">
                    <p className="dropzone-prompt text-sm font-medium text-slate-700">
                      Drag and drop your cost billing CSV file here, or browse
                    </p>
                    <label
                      htmlFor="csv-file-input"
                      className="ds-btn ds-btn-secondary ds-btn-sm text-xs cursor-pointer inline-flex items-center gap-1.5"
                    >
                      <Upload className="w-3.5 h-3.5" />
                      Select CSV File
                    </label>
                    <input
                      id="csv-file-input"
                      type="file"
                      accept=".csv,.txt,text/csv"
                      onChange={handleFileChange}
                      style={{ display: "none" }}
                    />
                    <p className="dropzone-subtext text-[11px] text-slate-400">
                      Max file size: 50MB. Format: RFC 4180 UTF-8 CSV
                    </p>
                  </div>
                )}
              </div>
            </div>

            {uploadError && (
              <div className="alert-box alert-error">
                <Alert variant="destructive" title="Upload Validation Error">
                  {uploadError}
                </Alert>
              </div>
            )}

            <div className="form-actions pt-2">
              <Button
                type="submit"
                variant="primary"
                size="md"
                disabled={!selectedFile || isUploading}
                isLoading={isUploading}
                leftIcon={<UploadCloud className="w-4 h-4" />}
                className="btn btn-primary"
              >
                {isUploading ? "Validating & Ingesting..." : "Upload & Ingest Billing Data"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      {/* Upload Success Banner */}
      {uploadResult && (
        <Card className="result-card border-emerald-200 bg-emerald-50/20">
          <CardHeader className="flex flex-row items-center justify-between pb-2">
            <Badge variant="admin">Batch: {uploadResult.batch_id.slice(0, 8)}...</Badge>
            <Badge variant="success">{uploadResult.status}</Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            <div>
              <h2 className="card-title text-xl font-bold text-emerald-800 flex items-center gap-2">
                <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                Ingestion Complete
              </h2>
              <p className="text-xs text-slate-600 mt-1">{uploadResult.message}</p>
            </div>

            <div className="metrics-grid grid grid-cols-2 sm:grid-cols-4 gap-3">
              <div className="p-3 bg-white rounded-lg border border-slate-200">
                <span className="card-tag text-[10px] font-bold uppercase text-slate-400">Total Rows</span>
                <h3 className="card-title text-lg font-bold text-slate-900 mt-0.5">{uploadResult.total_rows}</h3>
              </div>
              <div className="p-3 bg-white rounded-lg border border-slate-200">
                <span className="card-tag text-[10px] font-bold uppercase text-slate-400">Ingested Rows</span>
                <h3 className="card-title text-lg font-bold text-emerald-600 mt-0.5">{uploadResult.ingested_rows}</h3>
              </div>
              <div className="p-3 bg-white rounded-lg border border-slate-200">
                <span className="card-tag text-[10px] font-bold uppercase text-slate-400">Duplicate Rows</span>
                <h3 className="card-title text-lg font-bold text-amber-600 mt-0.5">{uploadResult.duplicate_rows}</h3>
              </div>
              <div className="p-3 bg-white rounded-lg border border-slate-200">
                <span className="card-tag text-[10px] font-bold uppercase text-slate-400">Validation Errors</span>
                <h3 className="card-title text-lg font-bold text-rose-600 mt-0.5">{uploadResult.error_rows}</h3>
              </div>
            </div>

            {uploadResult.errors.length > 0 && (
              <div className="mt-4 pt-4 border-t border-slate-200">
                <h4 className="text-xs font-semibold text-slate-800 uppercase tracking-wider mb-2">
                  Row-Level Validation Errors Captured ({uploadResult.errors.length})
                </h4>
                <Table>
                  <TableHeader>
                    <TableRow>
                      <TableHead>Row #</TableHead>
                      <TableHead>Error Description</TableHead>
                      <TableHead>Raw Snippet</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {uploadResult.errors.map((err) => (
                      <TableRow key={err.id}>
                        <TableCell className="font-semibold text-xs text-slate-900">
                          <strong>Line {err.row_number}</strong>
                        </TableCell>
                        <TableCell className="text-xs text-rose-600">{err.error_message}</TableCell>
                        <TableCell>
                          <code className="text-xs bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded">
                            {err.raw_snippet || "—"}
                          </code>
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {/* Recent Ingestion Batches Table Card */}
      <Card className="table-card">
        <CardHeader className="flex flex-row items-center justify-between pb-3">
          <div>
            <CardTitle>Recent Ingestion Batches</CardTitle>
            <p className="text-xs text-slate-500">Historical audit trail of uploaded datasets and reconciliation status.</p>
          </div>
          <Button
            variant="outline"
            size="sm"
            onClick={() => void loadData()}
            disabled={batchesLoading}
            leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
          >
            {batchesLoading ? "Refreshing..." : "Refresh"}
          </Button>
        </CardHeader>
        <CardContent className="p-0">
          <Table aria-label="Ingestion batches audit log" containerClassName="border-0 shadow-none rounded-none">
            <TableHeader>
              <TableRow>
                <TableHead>Batch ID</TableHead>
                <TableHead>File Name</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Total</TableHead>
                <TableHead className="text-right">Ingested</TableHead>
                <TableHead className="text-right">Duplicates</TableHead>
                <TableHead className="text-right">Rejected</TableHead>
                <TableHead>Created At</TableHead>
                <TableHead>Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {batchesLoading ? (
                <SkeletonTableRows rows={4} cols={9} />
              ) : batches.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={9} className="p-0">
                    <EmptyState
                      title="No Ingestion Batches Found"
                      description="No billing files have been imported yet. Upload your first CSV above."
                    />
                  </TableCell>
                </TableRow>
              ) : (
                batches.map((b) => (
                  <TableRow key={b.id}>
                    <TableCell>
                      <code className="text-xs font-mono bg-slate-100 text-slate-700 px-1.5 py-0.5 rounded border border-slate-200">
                        {b.id.slice(0, 8)}...
                      </code>
                    </TableCell>
                    <TableCell className="font-medium text-xs text-slate-800">
                      {b.file_name || "synthetic_batch"}
                    </TableCell>
                    <TableCell>
                      <Badge
                        variant={
                          b.status === "COMPLETED"
                            ? "success"
                            : b.status === "FAILED"
                            ? "destructive"
                            : "default"
                        }
                        size="sm"
                      >
                        {b.status}
                      </Badge>
                    </TableCell>
                    <TableCell className="text-right font-mono text-xs">{b.total_rows}</TableCell>
                    <TableCell className="text-right font-mono text-xs font-bold text-emerald-600">
                      {b.ingested_rows}
                    </TableCell>
                    <TableCell className="text-right font-mono text-xs text-amber-600">
                      {b.duplicate_rows}
                    </TableCell>
                    <TableCell className="text-right font-mono text-xs text-rose-600">
                      {Math.max(
                        0,
                        b.total_rows -
                          b.ingested_rows -
                          (b.revised_rows ?? 0) -
                          b.duplicate_rows -
                          (b.conflict_skipped_rows ?? 0)
                      )}
                    </TableCell>
                    <TableCell className="text-xs text-slate-500">
                      {new Date(b.created_at).toLocaleString()}
                    </TableCell>
                    <TableCell>
                      <div className="flex items-center gap-1">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => void handleInspectErrors(b.id)}
                          className="text-xs text-blue-600 hover:text-blue-700 h-7 px-2"
                        >
                          Inspect Errors
                        </Button>
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => {
                            setDeleteBatchError(null);
                            setBatchToDelete(b);
                          }}
                          leftIcon={<Trash2 className="w-3.5 h-3.5" />}
                          className="text-xs text-rose-600 hover:text-rose-700 hover:bg-rose-50 h-7 px-2"
                          aria-label={`Remove batch ${b.file_name || b.id}`}
                        >
                          Remove
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Batch Row Errors Dialog Modal */}
      {/* Add Cloud Account Modal */}
      <Dialog
        isOpen={isAddAccountOpen}
        onClose={() => setIsAddAccountOpen(false)}
        title="Add Cloud Account"
        description={`Register a CSV-only or synthetic cloud account in ${organization?.name ?? "your workspace"}. No real cloud credentials are stored.`}
        maxWidth="sm"
      >
        <form onSubmit={handleCreateAccount} className="space-y-4">
          {accountFormError && (
            <Alert variant="error" title="Registration Error">
              {accountFormError}
            </Alert>
          )}
          <Select
            label="Cloud Provider"
            value={newProvider}
            onChange={(e) => setNewProvider(e.target.value as "AWS" | "AZURE")}
            disabled={isCreatingAccount}
            options={[
              { value: "AZURE", label: "Azure (AZURE)" },
              { value: "AWS", label: "Amazon Web Services (AWS)" },
            ]}
          />
          <Select
            label="Connection Mode"
            value={newConnectionMode}
            onChange={(e) => setNewConnectionMode(e.target.value as "CSV_ONLY" | "SYNTHETIC")}
            disabled={isCreatingAccount}
            options={[
              { value: "SYNTHETIC", label: "SYNTHETIC (Test / Demo Data)" },
              { value: "CSV_ONLY", label: "CSV_ONLY (Manual Billing Exports)" },
            ]}
          />
          <Input
            label="Account Name"
            value={newAccountName}
            onChange={(e) => setNewAccountName(e.target.value)}
            placeholder="Azure Demo Subscription"
            disabled={isCreatingAccount}
            required
          />
          <Input
            label="Account Identifier / Subscription ID"
            value={newAccountIdentifier}
            onChange={(e) => setNewAccountIdentifier(e.target.value)}
            placeholder="sub-demo-001"
            disabled={isCreatingAccount}
            required
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setIsAddAccountOpen(false)}
              disabled={isCreatingAccount}
            >
              Cancel
            </Button>
            <Button type="submit" variant="primary" size="sm" disabled={isCreatingAccount}>
              {isCreatingAccount ? "Registering..." : "Register Account"}
            </Button>
          </div>
        </form>
      </Dialog>

      <Dialog
        isOpen={Boolean(batchToDelete)}
        onClose={() => {
          if (!isDeletingBatch) {
            setBatchToDelete(null);
            setDeleteBatchError(null);
          }
        }}
        title="Remove Uploaded CSV Batch"
        description={
          batchToDelete
            ? `Permanently delete ${batchToDelete.file_name || "synthetic_batch"} (${batchToDelete.id.slice(0, 8)}...) and all ${batchToDelete.ingested_rows} ingested cost record(s) from this upload.`
            : undefined
        }
        maxWidth="sm"
      >
        <div className="space-y-4">
          {deleteBatchError && (
            <Alert variant="error" title="Removal Error">
              {deleteBatchError}
            </Alert>
          )}
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-900">
            Removing this batch also removes its associated cost allocations and row errors. You can re-upload the CSV file cleanly afterwards if needed.
          </div>
          <div className="flex justify-end gap-2 pt-1">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setBatchToDelete(null);
                setDeleteBatchError(null);
              }}
              disabled={isDeletingBatch}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="danger"
              size="sm"
              onClick={() => void handleConfirmDeleteBatch()}
              disabled={isDeletingBatch}
              isLoading={isDeletingBatch}
              leftIcon={<Trash2 className="w-3.5 h-3.5" />}
            >
              {isDeletingBatch ? "Removing..." : "Remove CSV Batch"}
            </Button>
          </div>
        </div>
      </Dialog>

      <Dialog
        isOpen={Boolean(inspectedBatchId)}
        onClose={() => setInspectedBatchId(null)}
        title={`Errors for Batch ${inspectedBatchId ? inspectedBatchId.slice(0, 8) : ""}...`}
        description="Detailed list of failed line items and schema validation rejections."
        maxWidth="lg"
      >
        {errorsLoading ? (
          <div className="p-6 text-center text-xs text-slate-500">Loading row-level error details...</div>
        ) : batchErrors.length === 0 ? (
          <div className="p-6 text-center space-y-2">
            <CheckCircle2 className="w-8 h-8 text-emerald-600 mx-auto" />
            <h4 className="text-sm font-semibold text-slate-800">Zero Errors Captured</h4>
            <p className="text-xs text-slate-500">All rows parsed and validated cleanly according to schema requirements.</p>
          </div>
        ) : (
          <Table className="min-w-[540px]">
            <TableHeader>
              <TableRow>
                <TableHead className="whitespace-nowrap">Row #</TableHead>
                <TableHead>Error Message</TableHead>
                <TableHead>Snippet</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {batchErrors.map((err) => (
                <TableRow key={err.id}>
                  <TableCell className="font-semibold text-xs text-slate-900 whitespace-nowrap">
                    Row {err.row_number}
                  </TableCell>
                  <TableCell className="text-xs text-rose-600">{err.error_message}</TableCell>
                  <TableCell>
                    <code className="text-xs bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded break-all">
                      {err.raw_snippet || "—"}
                    </code>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Dialog>
    </div>
  );
};
