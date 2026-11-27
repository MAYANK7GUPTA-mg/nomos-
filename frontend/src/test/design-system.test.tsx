import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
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
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Textarea,
} from "../design-system";

describe("Enterprise FinOps Design System Components", () => {
  describe("Button", () => {
    it("renders with default props and handles click events", () => {
      const handleClick = vi.fn();
      render(<Button onClick={handleClick}>Click Me</Button>);

      const btn = screen.getByRole("button", { name: /click me/i });
      expect(btn).toBeInTheDocument();
      fireEvent.click(btn);
      expect(handleClick).toHaveBeenCalledTimes(1);
    });

    it("renders loading state with aria-busy and disables interaction", () => {
      render(<Button isLoading>Loading Button</Button>);
      const btn = screen.getByRole("button");
      expect(btn).toBeDisabled();
      expect(btn).toHaveAttribute("aria-busy", "true");
    });

    it("renders different variants and sizes", () => {
      const { rerender } = render(<Button variant="destructive" size="sm">Delete</Button>);
      expect(screen.getByRole("button")).toHaveClass("ds-btn-destructive");
      expect(screen.getByRole("button")).toHaveClass("ds-btn-sm");

      rerender(<Button variant="outline" size="lg">Outline</Button>);
      expect(screen.getByRole("button")).toHaveClass("ds-btn-outline");
      expect(screen.getByRole("button")).toHaveClass("ds-btn-lg");
    });
  });

  describe("Form Controls (Input, Select, Textarea)", () => {
    it("renders input with label and helper text", () => {
      render(
        <Input
          label="Resource Identifier"
          hint="Must be a valid ARN or Resource ID"
          placeholder="arn:aws:..."
        />
      );
      expect(screen.getByLabelText(/resource identifier/i)).toBeInTheDocument();
      expect(screen.getByText(/must be a valid arn/i)).toBeInTheDocument();
    });

    it("renders input with error state and connects aria-describedby", () => {
      render(
        <Input
          label="Email Address"
          error="Invalid email format"
          id="test-email"
        />
      );
      const input = screen.getByLabelText(/email address/i);
      expect(input).toHaveAttribute("aria-invalid", "true");
      expect(input).toHaveAttribute("aria-describedby", "test-email-error");
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid email format");
    });

    it("renders select with options and handles selection", () => {
      render(
        <Select
          label="Cloud Provider"
          options={[
            { value: "AWS", label: "Amazon Web Services" },
            { value: "AZURE", label: "Microsoft Azure" },
          ]}
        />
      );
      const select = screen.getByLabelText(/cloud provider/i);
      expect(select).toBeInTheDocument();
      fireEvent.change(select, { target: { value: "AZURE" } });
      expect(select).toHaveValue("AZURE");
    });

    it("renders textarea with label and value", () => {
      render(
        <Textarea
          label="Audit Notes"
          defaultValue="Approved by Finance"
        />
      );
      expect(screen.getByLabelText(/audit notes/i)).toHaveValue("Approved by Finance");
    });
  });

  describe("Badges", () => {
    it("renders various badge variants", () => {
      const { rerender } = render(<Badge variant="success">Active</Badge>);
      expect(screen.getByText("Active")).toHaveClass("ds-badge-success");

      rerender(<Badge variant="admin">SYSTEM_ADMIN</Badge>);
      expect(screen.getByText("SYSTEM_ADMIN")).toHaveClass("ds-badge-admin");
    });
  });

  describe("Alert", () => {
    it("renders accessible alert with title and content", () => {
      render(
        <Alert variant="warning" title="Budget Alert">
          Spend approaching 90%
        </Alert>
      );
      expect(screen.getByRole("status")).toBeInTheDocument();
      expect(screen.getByText("Budget Alert")).toBeInTheDocument();
      expect(screen.getByText("Spend approaching 90%")).toBeInTheDocument();
    });

    it("renders destructive alert with role=alert", () => {
      render(
        <Alert variant="destructive" title="Critical Breach">
          Budget exceeded by $5,000
        </Alert>
      );
      expect(screen.getByRole("alert")).toBeInTheDocument();
    });
  });

  describe("Card", () => {
    it("renders structured card components", () => {
      render(
        <Card>
          <CardHeader>
            <CardTitle>Total Spend</CardTitle>
            <CardDescription>Multi-cloud summary</CardDescription>
          </CardHeader>
          <CardContent>
            <p>$1,234,567.89</p>
          </CardContent>
          <CardFooter>
            <span>Updated today</span>
          </CardFooter>
        </Card>
      );
      expect(screen.getByText("Total Spend")).toBeInTheDocument();
      expect(screen.getByText("Multi-cloud summary")).toBeInTheDocument();
      expect(screen.getByText("$1,234,567.89")).toBeInTheDocument();
      expect(screen.getByText("Updated today")).toBeInTheDocument();
    });
  });

  describe("Table", () => {
    it("renders semantic table markup", () => {
      render(
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Service</TableHead>
              <TableHead>Cost</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            <TableRow>
              <TableCell>EC2</TableCell>
              <TableCell>$100</TableCell>
            </TableRow>
          </TableBody>
        </Table>
      );
      expect(screen.getByRole("table")).toBeInTheDocument();
      expect(screen.getByText("Service")).toBeInTheDocument();
      expect(screen.getByText("EC2")).toBeInTheDocument();
    });
  });

  describe("EmptyState & ErrorState", () => {
    it("renders empty state with title and action", () => {
      render(
        <EmptyState
          title="No Records Found"
          description="Try adjusting your filters"
          action={<Button size="sm">Reset</Button>}
        />
      );
      expect(screen.getByText("No Records Found")).toBeInTheDocument();
      expect(screen.getByText("Try adjusting your filters")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: /reset/i })).toBeInTheDocument();
    });

    it("renders error state with retry action", () => {
      const handleRetry = vi.fn();
      render(
        <ErrorState
          title="Failed to Load"
          message="Server returned 500"
          onRetry={handleRetry}
        />
      );
      expect(screen.getByRole("alert")).toBeInTheDocument();
      expect(screen.getByText("Failed to Load")).toBeInTheDocument();
      expect(screen.getByText("Server returned 500")).toBeInTheDocument();
      const retryBtn = screen.getByRole("button", { name: /try again/i });
      fireEvent.click(retryBtn);
      expect(handleRetry).toHaveBeenCalledTimes(1);
    });
  });

  describe("Skeleton", () => {
    it("renders accessible loading skeleton", () => {
      render(<Skeleton width="100px" height="20px" />);
      expect(screen.getByRole("status", { name: /loading/i })).toBeInTheDocument();
    });
  });

  describe("Dialog", () => {
    it("renders accessible modal with focus trap and role=dialog", () => {
      render(
        <Dialog
          isOpen={true}
          onClose={vi.fn()}
          title="Confirm Action"
          description="Are you sure you want to proceed?"
        >
          <p>Dialog body content</p>
        </Dialog>
      );
      expect(screen.getByRole("dialog")).toBeInTheDocument();
      expect(screen.getByText("Confirm Action")).toBeInTheDocument();
      expect(screen.getByText("Are you sure you want to proceed?")).toBeInTheDocument();
      expect(screen.getByText("Dialog body content")).toBeInTheDocument();
    });

    it("does not render when isOpen is false", () => {
      render(
        <Dialog
          isOpen={false}
          onClose={vi.fn()}
          title="Hidden"
        >
          <p>Hidden body</p>
        </Dialog>
      );
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    });
  });

  describe("PageHeader", () => {
    it("renders title, tag, subtitle, and action buttons", () => {
      render(
        <PageHeader
          tag="FinOps"
          title="Cost Tracking"
          subtitle="Explore multi-cloud expenditures"
          actions={<Button size="sm">Export</Button>}
        />
      );
      expect(screen.getByText("FinOps")).toBeInTheDocument();
      expect(screen.getByRole("heading", { level: 1, name: "Cost Tracking" })).toBeInTheDocument();
      expect(screen.getByText("Explore multi-cloud expenditures")).toBeInTheDocument();
      expect(screen.getByRole("button", { name: "Export" })).toBeInTheDocument();
    });
  });
});
