/**
 * WCAG 2.1 AA Accessibility Automated Verification Suite.
 * Uses axe-core to scan design system components and key views for accessibility violations.
 */

import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import axe from "axe-core";
import { MemoryRouter } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext";
import {
  Button,
  Input,
  Select,
  Textarea,
  Badge,
  Alert,
  Card,
  CardHeader,
  CardTitle,
  CardDescription,
  CardContent,
  Dialog,
  EmptyState,
  ErrorState,
  PageHeader,
} from "../design-system";
import { NotFoundPage } from "../pages/NotFoundPage";

// Helper to run axe-core with WCAG 2.1 AA rules
async function checkA11y(container: HTMLElement) {
  const results = await axe.run(container, {
    runOnly: {
      type: "tag",
      values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
    },
    rules: {
      // jsdom does not support canvas getContext which axe uses for color-contrast calculation
      "color-contrast": { enabled: false },
    },
  });
  return results.violations;
}

describe("WCAG 2.1 AA Accessibility Audit (axe-core)", () => {
  it("Button component passes accessibility rules", async () => {
    const { container } = render(
      <div>
        <Button variant="primary">Primary Action</Button>
        <Button variant="secondary">Secondary Action</Button>
        <Button variant="ghost">Ghost Action</Button>
        <Button variant="danger">Danger Action</Button>
      </div>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });

  it("Form controls (Input, Select, Textarea) pass accessibility with labels", async () => {
    const { container } = render(
      <div>
        <Input label="Email Address" id="test-email" type="email" placeholder="user@example.com" />
        <Select
          label="Reporting Currency"
          id="test-currency"
          options={[
            { value: "USD", label: "US Dollar ($)" },
            { value: "EUR", label: "Euro (€)" },
          ]}
        />
        <Textarea label="Dismissal Reason" id="test-reason" placeholder="Provide reason..." />
      </div>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });

  it("Feedback and status components (Alert, Badge) pass accessibility", async () => {
    const { container } = render(
      <div>
        <Alert variant="info" title="Informational Notice">
          System telemetry is synced with cloud billing accounts.
        </Alert>
        <Alert variant="warning" title="Warning Notice">
          Review advisory heuristics before implementing schedules.
        </Alert>
        <Alert variant="success" title="Success Notice">
          Allocation rules evaluated successfully.
        </Alert>
        <div style={{ display: "flex", gap: "0.5rem" }}>
          <Badge variant="success">Active</Badge>
          <Badge variant="warning">Pending</Badge>
          <Badge variant="error">Critical</Badge>
          <Badge variant="info">Advisory</Badge>
          <Badge variant="neutral">Default</Badge>
        </div>
      </div>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });

  it("Card and PageHeader pass accessibility", async () => {
    const { container } = render(
      <div>
        <PageHeader
          title="Cloud Cost Allocation"
          subtitle="Audit-grade multi-tenant FinOps management"
          actions={<Button variant="primary">New Action</Button>}
        />
        <Card>
          <CardHeader>
            <CardTitle>Resource Summary</CardTitle>
            <CardDescription>Overview of unallocated spend lines</CardDescription>
          </CardHeader>
          <CardContent>
            <p>Spend details content rendered here.</p>
          </CardContent>
        </Card>
      </div>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });

  it("EmptyState and ErrorState pass accessibility", async () => {
    const { container } = render(
      <div>
        <EmptyState
          title="No Billing Records Found"
          description="Upload a CSV file to begin ingesting cloud cost line items."
          action={<Button variant="primary">Upload CSV</Button>}
        />
        <ErrorState
          title="Failed to Load Telemetry"
          message="The API endpoint responded with a temporary 503 error."
          onRetry={() => {}}
        />
      </div>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });

  it("Dialog modal passes accessibility rules when rendered", async () => {
    const { container } = render(
      <Dialog
        isOpen={true}
        onClose={() => {}}
        title="Confirm Operational Action"
        description="This action will recalculate proportional cost distributions."
        footer={
          <div>
            <Button variant="secondary" onClick={() => {}}>
              Cancel
            </Button>
            <Button variant="primary" onClick={() => {}}>
              Confirm
            </Button>
          </div>
        }
      >
        <p>Are you sure you want to proceed with executing the allocation engine?</p>
      </Dialog>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });

  it("NotFoundPage passes accessibility rules", async () => {
    const { container } = render(
      <MemoryRouter>
        <AuthProvider>
          <NotFoundPage />
        </AuthProvider>
      </MemoryRouter>
    );
    const violations = await checkA11y(container);
    expect(violations).toEqual([]);
  });
});
