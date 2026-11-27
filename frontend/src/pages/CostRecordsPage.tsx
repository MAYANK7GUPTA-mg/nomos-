/**
 * Normalized Cost Records Explorer view with server-side pagination and multi-dimensional filters.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16).
 * Enterprise FinOps Redesign.
 */

import { useCallback, useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  RotateCcw,
  Search,
  Server,
  Tag,
  UploadCloud,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Badge,
  Button,
  Card,
  CardContent,
  EmptyState,
  ErrorState,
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
} from "../design-system";
import { getCloudAccounts, getCostRecords } from "../services/cost";
import { CloudAccount, CostRecord } from "../types/cost";

export const CostRecordsPage = () => {
  const { organization, role } = useAuth();
  const [searchParams] = useSearchParams();
  const initialQuerySearch = searchParams.get("search") ?? "";

  // Filter criteria state
  const [search, setSearch] = useState<string>(initialQuerySearch);
  const [cloudAccountId, setCloudAccountId] = useState<string>("");
  const [serviceName, setServiceName] = useState<string>("");
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");

  useEffect(() => {
    const paramSearch = searchParams.get("search") ?? "";
    setSearch(paramSearch);
    setPage(1);
  }, [searchParams]);

  // Pagination state
  const [page, setPage] = useState<number>(1);
  const [pageSize, setPageSize] = useState<number>(25);
  const [totalPages, setTotalPages] = useState<number>(1);
  const [totalCount, setTotalCount] = useState<number>(0);

  // Data state
  const [records, setRecords] = useState<CostRecord[]>([]);
  const [cloudAccounts, setCloudAccounts] = useState<CloudAccount[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Load cloud accounts for filter dropdown
  useEffect(() => {
    async function loadAccounts() {
      try {
        const accs = await getCloudAccounts();
        setCloudAccounts(accs);
      } catch (err) {
        console.error("Failed to load cloud accounts:", err);
      }
    }
    void loadAccounts();
  }, []);

  const fetchRecords = useCallback(async () => {
    setIsLoading(true);
    setErrorMessage(null);
    try {
      const res = await getCostRecords({
        page,
        pageSize,
        search: search.trim() || undefined,
        cloudAccountId: cloudAccountId || undefined,
        serviceName: serviceName.trim() || undefined,
        startDate: startDate || undefined,
        endDate: endDate || undefined,
      });

      setRecords(res.items);
      setTotalCount(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setErrorMessage(
        err instanceof Error ? err.message : "Failed to load cost records."
      );
    } finally {
      setIsLoading(false);
    }
  }, [page, pageSize, search, cloudAccountId, serviceName, startDate, endDate]);

  useEffect(() => {
    void fetchRecords();
  }, [fetchRecords]);

  const handleResetFilters = () => {
    setSearch("");
    setCloudAccountId("");
    setServiceName("");
    setStartDate("");
    setEndDate("");
    setPage(1);
  };

  const currencySymbol = organization?.default_currency === "INR" ? "₹" : "$";

  return (
    <div className="costs-view space-y-6">
      {/* Page Header */}
      <PageHeader
        tag="Line-Item Reconciliation"
        title="Cost Records Explorer"
        subtitle={
          <span>
            Normalized multi-cloud billing line items for <strong>{organization?.name}</strong>.
            All currency values reconciled to <strong>{organization?.default_currency}</strong>.
          </span>
        }
        actions={
          <div className="flex flex-wrap gap-2 header-actions">
            {role !== "VIEWER" && (
              <Link to="/import" className="no-underline" aria-label="Import Billing CSV">
                <Button variant="primary" size="sm" leftIcon={<UploadCloud className="w-4 h-4" />}>
                  Ingest CSV
                </Button>
              </Link>
            )}
            <Link to="/dashboard" className="no-underline" aria-label="Return to Dashboard">
              <Button variant="outline" size="sm" leftIcon={<BarChart3 className="w-4 h-4" />}>
                View Dashboard
              </Button>
            </Link>
          </div>
        }
      />

      {/* Filter Toolbar Card */}
      <Card className="filter-card">
        <CardContent className="p-4 space-y-4">
          <div className="filter-form-grid grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-3">
            {/* Free text search */}
            <div className="filter-field xl:col-span-2">
              <Input
                id="search-input"
                label="Search Resources"
                placeholder="Filter by resource ID, service, region..."
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setPage(1);
                }}
                leftIcon={<Search className="w-4 h-4 text-slate-400" />}
              />
            </div>

            {/* Cloud Account selector */}
            <div className="filter-field">
              <Select
                id="account-filter-select"
                label="Cloud Account"
                value={cloudAccountId}
                onChange={(e) => {
                  setCloudAccountId(e.target.value);
                  setPage(1);
                }}
              >
                <option value="">All Cloud Accounts</option>
                {cloudAccounts.map((acc) => (
                  <option key={acc.id} value={acc.id}>
                    [{acc.provider}] {acc.account_name}
                  </option>
                ))}
              </Select>
            </div>

            {/* Service Name filter */}
            <div className="filter-field">
              <Input
                id="service-filter-input"
                label="Service Name"
                placeholder="e.g. AmazonEC2"
                value={serviceName}
                onChange={(e) => {
                  setServiceName(e.target.value);
                  setPage(1);
                }}
                leftIcon={<Server className="w-4 h-4 text-slate-400" />}
              />
            </div>

            {/* Date range filters */}
            <div className="filter-field">
              <label htmlFor="start-date-input" className="ds-label text-xs font-semibold text-slate-700">
                From Date
              </label>
              <input
                id="start-date-input"
                type="date"
                value={startDate}
                onChange={(e) => {
                  setStartDate(e.target.value);
                  setPage(1);
                }}
                className="ds-input text-xs"
              />
            </div>

            <div className="filter-field">
              <label htmlFor="end-date-input" className="ds-label text-xs font-semibold text-slate-700">
                To Date
              </label>
              <input
                id="end-date-input"
                type="date"
                value={endDate}
                onChange={(e) => {
                  setEndDate(e.target.value);
                  setPage(1);
                }}
                className="ds-input text-xs"
              />
            </div>
          </div>

          <div className="filter-actions-bar flex items-center justify-between pt-2 border-t border-slate-100 flex-wrap gap-2">
            <div className="flex items-center gap-2 text-xs text-slate-500">
              <label htmlFor="page-size-select" className="font-medium">
                Page Size:
              </label>
              <select
                id="page-size-select"
                value={pageSize}
                onChange={(e) => {
                  setPageSize(Number(e.target.value));
                  setPage(1);
                }}
                className="ds-select text-xs py-1 px-2 w-auto select-control"
              >
                <option value="10">10 / page</option>
                <option value="25">25 / page</option>
                <option value="50">50 / page</option>
                <option value="100">100 / page</option>
              </select>
            </div>

            <Button
              variant="outline"
              size="sm"
              onClick={handleResetFilters}
              disabled={!search && !cloudAccountId && !serviceName && !startDate && !endDate}
              leftIcon={<RotateCcw className="w-3.5 h-3.5" />}
              className="btn btn-secondary btn-sm"
            >
              Reset All Filters
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* Error state */}
      {errorMessage && (
        <div className="alert-box alert-error">
          <ErrorState
            title="Failed to Load Cost Records"
            message={errorMessage}
            onRetry={() => void fetchRecords()}
          />
        </div>
      )}

      {/* Cost Records Table Card */}
      <Card className="table-card overflow-hidden">
        <Table aria-label="Cost records data table" containerClassName="border-0 shadow-none rounded-none">
          <TableHeader>
            <TableRow>
              <TableHead>Billing Date</TableHead>
              <TableHead>Cloud Service</TableHead>
              <TableHead>Resource ID / Name</TableHead>
              <TableHead>Region</TableHead>
              <TableHead className="text-right">Usage Qty</TableHead>
              <TableHead className="text-right">Original Cost</TableHead>
              <TableHead className="text-right">Converted Cost</TableHead>
              <TableHead>Tags</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {isLoading ? (
              <SkeletonTableRows rows={6} cols={8} />
            ) : records.length === 0 ? (
              <TableRow>
                <TableCell colSpan={8} className="p-0">
                  <EmptyState
                    title="No Cost Records Found"
                    description="No cost records matched your specified filters. Try adjusting search criteria or date ranges."
                    action={
                      <Button variant="outline" size="sm" onClick={handleResetFilters}>
                        Clear Filters
                      </Button>
                    }
                  />
                </TableCell>
              </TableRow>
            ) : (
              records.map((r) => {
                const origAmt = Number(r.original_cost_amount).toFixed(2);
                const convAmt = Number(r.converted_cost_amount).toLocaleString("en-US", {
                  minimumFractionDigits: 2,
                  maximumFractionDigits: 2,
                });
                return (
                  <TableRow key={r.id}>
                    <TableCell className="font-semibold text-slate-800 font-mono text-xs">
                      <strong>{r.billing_date}</strong>
                    </TableCell>
                    <TableCell>
                      <Badge variant="secondary" size="sm" className="badge-role">
                        {r.service_name}
                      </Badge>
                    </TableCell>
                    <TableCell>
                      <div className="cell-resource flex flex-col">
                        <span className="font-medium text-slate-900 text-xs">
                          {r.resource_name || "—"}
                        </span>
                        <code
                          title={r.resource_id}
                          className="text-[11px] text-slate-500 font-mono"
                        >
                          {r.resource_id.length > 28
                            ? `${r.resource_id.slice(0, 28)}...`
                            : r.resource_id}
                        </code>
                      </div>
                    </TableCell>
                    <TableCell>
                      <span className="region-tag font-mono text-xs bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded border border-slate-200">
                        {r.region}
                      </span>
                    </TableCell>
                    <TableCell className="text-right font-mono text-xs text-slate-600">
                      {Number(r.usage_quantity).toFixed(1)} {r.pricing_unit || ""}
                    </TableCell>
                    <TableCell className="text-right font-mono text-xs text-slate-500">
                      {r.original_currency} {origAmt}
                    </TableCell>
                    <TableCell className="text-right font-mono font-bold text-slate-900">
                      {currencySymbol}
                      {convAmt}
                    </TableCell>
                    <TableCell>
                      {r.tags_json && Object.keys(r.tags_json).length > 0 ? (
                        <div
                          className="tags-preview inline-flex"
                          title={JSON.stringify(r.tags_json, null, 2)}
                        >
                          <Badge variant="default" size="sm" className="badge-accent">
                            <Tag className="w-2.5 h-2.5 mr-1" />
                            {Object.keys(r.tags_json).length} tag(s)
                          </Badge>
                        </div>
                      ) : (
                        <span className="text-muted text-slate-400 text-xs">—</span>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>

        {/* Server-side Pagination Bar */}
        <div className="pagination-bar flex items-center justify-between p-4 bg-slate-50 border-t border-slate-200 flex-wrap gap-3">
          <div className="pagination-info text-xs text-slate-600">
            Showing{" "}
            <strong>
              {totalCount > 0 ? (page - 1) * pageSize + 1 : 0} to{" "}
              {Math.min(page * pageSize, totalCount)}
            </strong>{" "}
            of <strong>{totalCount}</strong> records
          </div>

          <div className="pagination-controls flex items-center gap-2">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1 || isLoading}
              aria-label="Previous page"
              leftIcon={<ChevronLeft className="w-3.5 h-3.5" />}
              className="btn btn-secondary btn-sm"
            >
              Previous
            </Button>
            <span className="pagination-current text-xs text-slate-700 px-2 font-medium">
              Page <strong>{page}</strong> of <strong>{totalPages || 1}</strong>
            </span>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages || isLoading}
              aria-label="Next page"
              rightIcon={<ChevronRight className="w-3.5 h-3.5" />}
              className="btn btn-secondary btn-sm"
            >
              Next
            </Button>
          </div>
        </div>
      </Card>
    </div>
  );
};
