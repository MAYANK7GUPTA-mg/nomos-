import React, { useState } from "react";
import {
  Alert,
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
  Dialog,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  Select,
  Skeleton,
  SkeletonCard,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
  colors,
  typography,
  spacing,
  radii,
  shadows,
  breakpoints,
  useToast,
} from "../design-system";
import {
  Download,
  Filter,
  Plus,
  RefreshCw,
  Search,
  Sparkles,
  TrendingUp,
} from "lucide-react";

export const DesignSystemPreviewPage: React.FC = () => {
  const { toast } = useToast();
  const [isDialogOpen, setIsDialogOpen] = useState(false);
  const [inputValue, setInputValue] = useState("");
  const [inputError, setInputError] = useState<string | null>(null);
  const [isBtnLoading, setIsBtnLoading] = useState(false);
  const [showWarningAlert, setShowWarningAlert] = useState(true);
  const [showErrorAlert, setShowErrorAlert] = useState(true);

  const handleExportTokens = () => {
    const payload = JSON.stringify(
      { colors, typography, spacing, radii, shadows, breakpoints },
      null,
      2
    );
    const blob = new Blob([payload], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "finops-design-tokens.json";
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
    toast({
      title: "Tokens Exported",
      message: "Downloaded finops-design-tokens.json with all Enterprise FinOps design tokens.",
      variant: "success",
    });
  };

  const handleTestToast = (variant: "info" | "success" | "warning" | "error") => {
    toast({
      title: `${variant.toUpperCase()} Notification`,
      message: `This is a sample ${variant} enterprise toast notification triggered at ${new Date().toLocaleTimeString()}.`,
      variant,
    });
  };

  const handleToggleLoading = () => {
    setIsBtnLoading(true);
    setTimeout(() => setIsBtnLoading(false), 2000);
  };

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8 pb-16">
      <PageHeader
        tag="Design System"
        title="Enterprise FinOps Component Library"
        subtitle="Live catalog of foundational UI tokens and components designed for multi-cloud financial operations and governance."
        actions={
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              size="sm"
              leftIcon={<Download className="w-4 h-4" />}
              onClick={handleExportTokens}
            >
              Export Tokens
            </Button>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<Sparkles className="w-4 h-4" />}
              onClick={() => setIsDialogOpen(true)}
            >
              Launch Modal
            </Button>
          </div>
        }
      />

      {/* 1. BUTTONS */}
      <Card>
        <CardHeader>
          <CardTitle>1. Buttons & Actions</CardTitle>
          <CardDescription>
            Variants, sizes, loading states, and icon slots adhering to WCAG focus rings.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-6">
          <div className="flex flex-wrap gap-3 items-center">
            <Button variant="primary">Primary Action</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="outline">Outline</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="destructive">Destructive</Button>
            <Button variant="link">Inline Link</Button>
            <Button variant="primary" disabled>
              Disabled
            </Button>
          </div>

          <div className="flex flex-wrap gap-3 items-center">
            <Button size="sm" variant="primary">
              Small (sm)
            </Button>
            <Button size="md" variant="primary">
              Medium (md)
            </Button>
            <Button size="lg" variant="primary">
              Large (lg)
            </Button>
            <Button
              variant="primary"
              isLoading={isBtnLoading}
              onClick={handleToggleLoading}
              leftIcon={<RefreshCw className="w-4 h-4" />}
            >
              {isBtnLoading ? "Saving..." : "Click to Test Loading"}
            </Button>
            <Button variant="secondary" leftIcon={<Filter className="w-4 h-4" />}>
              With Left Icon
            </Button>
            <Button variant="outline" rightIcon={<TrendingUp className="w-4 h-4" />}>
              With Right Icon
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* 2. FORM CONTROLS */}
      <Card>
        <CardHeader>
          <CardTitle>2. Form Controls (Input, Select, Textarea)</CardTitle>
          <CardDescription>
            Explicit label association, inline field errors, hints, and icon slots.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
            <Input
              label="Standard Text Input"
              placeholder="e.g. Production Cluster"
              hint="Descriptive name for the resource"
              leftIcon={<Search className="w-4 h-4" />}
            />
            <Input
              label="Validated Input (with error)"
              value={inputValue}
              onChange={(e) => {
                setInputValue(e.target.value);
                if (e.target.value.length < 3) {
                  setInputError("Value must be at least 3 characters.");
                } else {
                  setInputError(null);
                }
              }}
              error={inputError || "Required field cannot be empty."}
              placeholder="Type to validate..."
              required
            />
            <Input
              label="Disabled Field"
              value="Immutable Cost Center 4020"
              disabled
              hint="Managed by parent organization"
            />

            <Select
              label="Cloud Service Provider"
              options={[
                { value: "ALL", label: "All Cloud Providers" },
                { value: "AWS", label: "Amazon Web Services (AWS)" },
                { value: "AZURE", label: "Microsoft Azure" },
                { value: "GCP", label: "Google Cloud Platform" },
              ]}
              hint="Filter line items by provider"
            />
            <Select
              label="Select with Validation Error"
              options={[{ value: "", label: "Select project target..." }]}
              error="You must select a valid project target."
              required
            />
            <Select
              label="Disabled Select"
              options={[{ value: "INR", label: "Indian Rupee (INR)" }]}
              disabled
            />

            <div className="md:col-span-3">
              <Textarea
                label="FinOps Policy Justification"
                placeholder="Explain the allocation split rationale..."
                hint="Minimum 20 characters required for audit compliance."
                rows={3}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* 3. BADGES & PILLS */}
      <Card>
        <CardHeader>
          <CardTitle>3. Badges & Role Pills</CardTitle>
          <CardDescription>
            Semantic status indicators and authoritative RBAC permission pills.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap gap-2 items-center">
            <Badge variant="default">Default Blue</Badge>
            <Badge variant="secondary">Secondary Slate</Badge>
            <Badge variant="outline">Outline</Badge>
            <Badge variant="success">● Allocated / Healthy</Badge>
            <Badge variant="warning">▲ Approaching Threshold</Badge>
            <Badge variant="destructive">✕ Budget Breached</Badge>
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <Badge variant="admin">SYSTEM_ADMIN</Badge>
            <Badge variant="finops">FINOPS_MANAGER</Badge>
            <Badge variant="viewer">VIEWER</Badge>
            <Badge variant="success" size="sm">
              sm success
            </Badge>
            <Badge variant="destructive" size="sm">
              sm alert
            </Badge>
          </div>
        </CardContent>
      </Card>

      {/* 4. ALERTS & NOTIFICATIONS */}
      <Card>
        <CardHeader>
          <CardTitle>4. Alerts & Live Banners</CardTitle>
          <CardDescription>
            Accessible assertive/polite status banners with icons and optional dismiss action.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <Alert variant="info" title="Scheduled Ingestion Notice">
            Automated billing sync is scheduled for midnight UTC across 3 linked cloud accounts.
          </Alert>
          <Alert variant="success" title="Reconciliation Completed">
            Allocation engine successfully reconciled ₹2,450,000.00 to 14 active projects.
          </Alert>
          {showWarningAlert && (
            <Alert
              variant="warning"
              title="Budget Variance Warning"
              onDismiss={() => setShowWarningAlert(false)}
            >
              Core Infrastructure team spend is at 88.5% of the ₹500,000 monthly threshold.
            </Alert>
          )}
          {showErrorAlert && (
            <Alert
              variant="destructive"
              title="Anomaly Detected (INTEL-01)"
              onDismiss={() => setShowErrorAlert(false)}
            >
              Compute spend on 2024-03-15 (₹145,200) exceeded trailing 14-day mean by 2.8 standard deviations.
            </Alert>
          )}
        </CardContent>
      </Card>

      {/* 5. DATA TABLES */}
      <Card>
        <CardHeader>
          <CardTitle>5. Data Table</CardTitle>
          <CardDescription>
            Responsive tabular layout with headers, formatted cells, and alignment controls.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Service / Resource</TableHead>
                <TableHead>Cloud Provider</TableHead>
                <TableHead>Department</TableHead>
                <TableHead className="text-right">Usage Quantity</TableHead>
                <TableHead className="text-right">Converted Spend</TableHead>
                <TableHead>Status</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              <TableRow>
                <TableCell className="font-semibold">AmazonEC2 / i-0abcd1234ef</TableCell>
                <TableCell>
                  <Badge variant="secondary">AWS</Badge>
                </TableCell>
                <TableCell>Platform Engineering</TableCell>
                <TableCell className="text-right font-mono">720.0 Hrs</TableCell>
                <TableCell className="text-right font-bold text-slate-900">
                  ₹28,450.00
                </TableCell>
                <TableCell>
                  <Badge variant="success">Allocated</Badge>
                </TableCell>
              </TableRow>
              <TableRow>
                <TableCell className="font-semibold">Microsoft.Compute / vm-prod-db</TableCell>
                <TableCell>
                  <Badge variant="secondary">Azure</Badge>
                </TableCell>
                <TableCell>Data Operations</TableCell>
                <TableCell className="text-right font-mono">680.0 Hrs</TableCell>
                <TableCell className="text-right font-bold text-slate-900">
                  ₹42,120.00
                </TableCell>
                <TableCell>
                  <Badge variant="success">Allocated</Badge>
                </TableCell>
              </TableRow>
              <TableRow>
                <TableCell className="font-semibold">Compute Engine / k8s-worker-pool</TableCell>
                <TableCell>
                  <Badge variant="secondary">GCP</Badge>
                </TableCell>
                <TableCell>Unallocated Residual</TableCell>
                <TableCell className="text-right font-mono">240.0 Hrs</TableCell>
                <TableCell className="text-right font-bold text-slate-900">
                  ₹15,300.00
                </TableCell>
                <TableCell>
                  <Badge variant="warning">Pending Split</Badge>
                </TableCell>
              </TableRow>
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* 6. FOUR STATES (LOADING, EMPTY, ERROR, SUCCESS) */}
      <Card>
        <CardHeader>
          <CardTitle>6. Mandatory Four-State Architecture</CardTitle>
          <CardDescription>
            Skeletons, empty states, error states, and populated success cards.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <div>
              <h4 className="text-sm font-semibold text-slate-700 mb-3">State 1: Loading Skeleton</h4>
              <SkeletonCard rows={2} />
              <div className="mt-3 flex items-center gap-2">
                <Skeleton variant="circular" width="2rem" height="2rem" />
                <div className="space-y-1 flex-1">
                  <Skeleton variant="text" width="60%" />
                  <Skeleton variant="text" width="40%" />
                </div>
              </div>
            </div>

            <div>
              <h4 className="text-sm font-semibold text-slate-700 mb-3">State 2: Empty State</h4>
              <EmptyState
                title="No Cost Allocations Found"
                description="No active allocation rules match the selected period. Ingest a billing CSV or create a direct tag rule."
                action={
                  <Button variant="primary" size="sm" leftIcon={<Plus className="w-4 h-4" />}>
                    Create Rule
                  </Button>
                }
              />
            </div>

            <div>
              <h4 className="text-sm font-semibold text-slate-700 mb-3">State 3: Error State</h4>
              <ErrorState
                title="Network Disconnected"
                message="Unable to reach PostgreSQL backend at /api/v1/costs/summary. Check database connection."
                onRetry={() => handleTestToast("info")}
              />
            </div>

            <div>
              <h4 className="text-sm font-semibold text-slate-700 mb-3">State 4: Success State (KPI Card)</h4>
              <Card>
                <CardHeader className="!flex-row items-center justify-between pb-2">
                  <span className="text-xs font-bold uppercase tracking-wider text-slate-500">
                    Allocated Spend
                  </span>
                  <Badge variant="success">99.2% Allocated</Badge>
                </CardHeader>
                <CardContent>
                  <div className="text-3xl font-bold tracking-tight text-slate-900">₹3,442,100.00</div>
                  <p className="text-xs text-slate-500 mt-1">
                    ↑ 12.4% allocated compared to preceding billing cycle
                  </p>
                </CardContent>
                <CardFooter className="text-xs text-slate-400">
                  Last reconciled: Just now
                </CardFooter>
              </Card>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* 7. TOAST TRIGGERS */}
      <Card>
        <CardHeader>
          <CardTitle>7. Toast Notifications</CardTitle>
          <CardDescription>
            Auto-dismissing accessible notifications for background tasks and feedback.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex flex-wrap gap-3">
            <Button variant="outline" onClick={() => handleTestToast("info")}>
              Trigger Info Toast
            </Button>
            <Button variant="secondary" onClick={() => handleTestToast("success")}>
              Trigger Success Toast
            </Button>
            <Button variant="outline" onClick={() => handleTestToast("warning")}>
              Trigger Warning Toast
            </Button>
            <Button variant="destructive" onClick={() => handleTestToast("error")}>
              Trigger Error Toast
            </Button>
          </div>
        </CardContent>
      </Card>

      {/* 8. MODAL DIALOG */}
      <Dialog
        isOpen={isDialogOpen}
        onClose={() => setIsDialogOpen(false)}
        title="Create Cost Allocation Rule"
        description="Define rule conditions and proportional target splits across organizational projects."
        footer={
          <>
            <Button variant="outline" onClick={() => setIsDialogOpen(false)}>
              Cancel
            </Button>
            <Button
              variant="primary"
              onClick={() => {
                setIsDialogOpen(false);
                handleTestToast("success");
              }}
            >
              Save Rule
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <Input label="Rule Name" placeholder="e.g. Shared DB Tag Allocation" required />
          <Select
            label="Match Strategy"
            options={[
              { value: "DIRECT", label: "Direct Tag Matching" },
              { value: "PROPORTIONAL", label: "Even Split Across Targets" },
            ]}
          />
          <Textarea label="Notes & Justification" placeholder="Audit trail note..." />
        </div>
      </Dialog>
    </div>
  );
};
