/**
 * Frontend integration and component tests covering:
 * - Application rendering & routing
 * - Form validation & login flows
 * - Role-aware navigation & layout
 * - Logout & session termination
 */

import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";
import { AuthProvider } from "../context/AuthContext";
import { clearAuthTokens } from "../services/api";

const mockAdminUser = {
  id: "aaaaaaaa-1111-0000-0000-000000000001",
  email: "admin@primary.org",
  full_name: "FinOps Platform Admin",
  is_active: true,
};

const mockFinOpsUser = {
  id: "aaaaaaaa-1111-0000-0000-000000000002",
  email: "manager@primary.org",
  full_name: "FinOps Cost Manager",
  is_active: true,
};

const mockViewerUser = {
  id: "aaaaaaaa-1111-0000-0000-000000000003",
  email: "viewer@primary.org",
  full_name: "FinOps Readonly Viewer",
  is_active: true,
};

const mockOrg = {
  id: "11111111-1111-1111-1111-111111111111",
  name: "Primary Demo Org",
  slug: "primary-org",
  default_currency: "USD",
};

function renderApp(initialEntries: string[] = ["/"]) {
  return render(
    <MemoryRouter initialEntries={initialEntries}>
      <AuthProvider>
        <App />
      </AuthProvider>
    </MemoryRouter>
  );
}

function enterCredentials(email: string, password = "test-password") {
  fireEvent.change(screen.getByLabelText(/E-mail/i), { target: { value: email } });
  fireEvent.change(screen.getByPlaceholderText("••••••••••••"), { target: { value: password } });
}

describe("Frontend Foundation Authentication & Navigation", () => {
  beforeEach(() => {
    clearAuthTokens();
    vi.restoreAllMocks();
  });

  afterEach(() => {
    clearAuthTokens();
    vi.restoreAllMocks();
  });

  it("redirects unauthenticated users to /login when requesting protected routes", async () => {
    renderApp(["/dashboard"]);

    expect(await screen.findByRole("heading", { name: /^Sign in$/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/E-mail/i)).toBeInTheDocument();
    expect(screen.getByPlaceholderText("••••••••••••")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^Sign in$/i })).toBeInTheDocument();
  });

  it("validates empty email or invalid email format on client side", async () => {
    renderApp(["/login"]);

    const submitBtn = screen.getByRole("button", { name: /^Sign in$/i });

    // Submit empty form
    fireEvent.click(submitBtn);
    expect(await screen.findByText(/Email address is required/i)).toBeInTheDocument();

    // Fill invalid email
    const emailInput = screen.getByLabelText(/E-mail/i);
    fireEvent.change(emailInput, { target: { value: "invalid-email" } });
    fireEvent.click(submitBtn);
    expect(await screen.findByText(/Please enter a valid email address/i)).toBeInTheDocument();
  });

  it("allows the password to be shown and hidden accessibly", () => {
    renderApp(["/login"]);
    const password = screen.getByPlaceholderText("••••••••••••");
    expect(password).toHaveAttribute("type", "password");
    fireEvent.click(screen.getByRole("button", { name: "Show password" }));
    expect(password).toHaveAttribute("type", "text");
    fireEvent.click(screen.getByRole("button", { name: "Hide password" }));
    expect(password).toHaveAttribute("type", "password");
  });

  it("disables the submit button and shows progress while login is pending", async () => {
    type PendingResponse = {
      ok: boolean;
      status: number;
      json: () => Promise<{ error: { code: string; message: string } }>;
      headers: Headers;
    };
    let resolveLogin: (response: PendingResponse) => void = () => undefined;
    const pendingLogin = new Promise<PendingResponse>((resolve) => { resolveLogin = resolve; });
    vi.stubGlobal("fetch", vi.fn((url: string) => {
      if (url.includes("/health")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", database: "connected" }),
          headers: new Headers(),
        });
      }
      return pendingLogin;
    }));

    renderApp(["/login"]);
    enterCredentials("user@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    const submittingButton = await screen.findByRole("button", { name: /Signing in/i });
    expect(submittingButton).toBeDisabled();
    expect(submittingButton).toHaveAttribute("aria-busy", "true");

    resolveLogin({
      ok: false,
      status: 401,
      json: async () => ({ error: { code: "UNAUTHORIZED", message: "Invalid email or password." } }),
      headers: new Headers(),
    });
    expect(await screen.findByText(/Invalid email or password/i)).toBeInTheDocument();
  });

  it("displays server error banner when authentication fails with 401", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 401,
      json: async () => ({
        error: { code: "UNAUTHORIZED", message: "Invalid email or password." },
      }),
      headers: new Headers(),
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);

    fireEvent.change(screen.getByLabelText(/E-mail/i), {
      target: { value: "wrong@primary.org" },
    });
    fireEvent.change(screen.getByPlaceholderText("••••••••••••"), {
      target: { value: "WrongPass123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Invalid email or password/i)).toBeInTheDocument();
  });

  it("successfully authenticates as SYSTEM_ADMIN and displays full admin navigation", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/login")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "jwt-admin-token",
            refresh_token: "refresh-admin-token",
            token_type: "bearer",
            expires_in: 1800,
            user: mockAdminUser,
            organization: mockOrg,
            role: "SYSTEM_ADMIN",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/health")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", database: "connected" }),
          headers: new Headers(),
        });
      }
      return Promise.reject(new Error(`Unhandled URL: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);

    enterCredentials("admin@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    // Verify redirected to dashboard and header widgets display correctly
    expect(await screen.findByText(/Executive Spend Dashboard/i)).toBeInTheDocument();
    expect(screen.getAllByText("FinOps Platform Admin")[0]).toBeInTheDocument();
    expect(screen.getAllByText("Primary Demo Org")[0]).toBeInTheDocument();
    expect(screen.getAllByText("SYSTEM_ADMIN")[0]).toBeInTheDocument();

    // Verify the requested navigation groups and role-aware routes.
    const sidebar = screen.getByRole("navigation", { name: /Main Navigation/i });
    expect(within(sidebar).getByRole("link", { name: "Dashboard" })).toHaveAttribute("aria-current", "page");
    expect(within(sidebar).getByText("Overview")).toBeInTheDocument();
    expect(within(sidebar).getByText("Cost Management")).toBeInTheDocument();
    expect(within(sidebar).getByText("Intelligence", { selector: ".ds-nav-group-title" })).toBeInTheDocument();
    expect(within(sidebar).getByText("Account")).toBeInTheDocument();
    expect(within(sidebar).getByRole("link", { name: "Import" })).toBeInTheDocument();
    expect(within(sidebar).getByRole("link", { name: "Allocations" })).toBeInTheDocument();
    expect(within(sidebar).queryByText(/User Management/i)).not.toBeInTheDocument();
  });

  it("authenticates as FINOPS_MANAGER and hides admin-only navigation sections", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/login")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "jwt-finops-token",
            refresh_token: "refresh-finops-token",
            token_type: "bearer",
            expires_in: 1800,
            user: mockFinOpsUser,
            organization: mockOrg,
            role: "FINOPS_MANAGER",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/health")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", database: "connected" }),
          headers: new Headers(),
        });
      }
      return Promise.reject(new Error(`Unhandled: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);

    enterCredentials("manager@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Executive Spend Dashboard/i)).toBeInTheDocument();
    expect(screen.getAllByText("FinOps Cost Manager")[0]).toBeInTheDocument();
    expect(screen.getAllByText("FINOPS_MANAGER")[0]).toBeInTheDocument();

    // FinOps Manager sees manager routes, without system-administration placeholders.
    const sidebar = screen.getByRole("navigation", { name: /Main Navigation/i });
    expect(within(sidebar).getByRole("link", { name: "Import" })).toBeInTheDocument();
    expect(within(sidebar).getByRole("link", { name: "Allocations" })).toBeInTheDocument();
    expect(within(sidebar).queryByText(/User Management/i)).not.toBeInTheDocument();
    expect(within(sidebar).queryByText(/Immutable Audit Logs/i)).not.toBeInTheDocument();
  });

  it("authenticates as VIEWER and hides financial modification modules", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/login")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "jwt-viewer-token",
            refresh_token: "refresh-viewer-token",
            token_type: "bearer",
            expires_in: 1800,
            user: mockViewerUser,
            organization: mockOrg,
            role: "VIEWER",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/health")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", database: "connected" }),
          headers: new Headers(),
        });
      }
      return Promise.reject(new Error(`Unhandled: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);

    enterCredentials("viewer@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Executive Spend Dashboard/i)).toBeInTheDocument();
    expect(screen.getAllByText("FinOps Readonly Viewer")[0]).toBeInTheDocument();
    expect(screen.getAllByText("VIEWER")[0]).toBeInTheDocument();

    // Viewer cannot see manager-only routes.
    const sidebar = screen.getByRole("navigation", { name: /Main Navigation/i });
    expect(within(sidebar).queryByRole("link", { name: "Import" })).not.toBeInTheDocument();
    expect(within(sidebar).queryByRole("link", { name: "Allocations" })).not.toBeInTheDocument();
    expect(within(sidebar).queryByText(/User Management/i)).not.toBeInTheDocument();
    expect(within(sidebar).queryByText(/Immutable Audit Logs/i)).not.toBeInTheDocument();
  });

  it("executes logout, revokes session, and redirects to /login", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/login")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "jwt-token",
            refresh_token: "refresh-token",
            token_type: "bearer",
            expires_in: 1800,
            user: mockAdminUser,
            organization: mockOrg,
            role: "SYSTEM_ADMIN",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/auth/logout")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ message: "Logged out successfully." }),
          headers: new Headers(),
        });
      }
      if (url.includes("/health")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", database: "connected" }),
          headers: new Headers(),
        });
      }
      return Promise.reject(new Error(`Unhandled: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);

    enterCredentials("admin@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Executive Spend Dashboard/i)).toBeInTheDocument();

    // Click logout -> verify warning confirmation modal appears and confirm sign out
    const logoutBtn = screen.getByRole("button", { name: /Sign Out/i });
    fireEvent.click(logoutBtn);

    expect(await screen.findByText(/Sign out of Nomos\?/i)).toBeInTheDocument();
    const confirmLogoutBtn = screen.getByRole("button", { name: /Yes, Sign out/i });
    fireEvent.click(confirmLogoutBtn);

    // Verify redirected back to login
    await waitFor(() => {
      expect(screen.getByRole("button", { name: /^Sign in$/i })).toBeInTheDocument();
    });
  });

  it("loads and displays user profile details when visiting /profile", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/login")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "jwt-token",
            refresh_token: "refresh-token",
            token_type: "bearer",
            expires_in: 1800,
            user: mockAdminUser,
            organization: mockOrg,
            role: "SYSTEM_ADMIN",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/auth/me")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            user: mockAdminUser,
            organization: mockOrg,
            role: "SYSTEM_ADMIN",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/health")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ status: "ok", database: "connected" }),
          headers: new Headers(),
        });
      }
      return Promise.reject(new Error(`Unhandled: ${url}`));
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);

    enterCredentials("admin@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Executive Spend Dashboard/i)).toBeInTheDocument();

    // Click profile link in sidebar
    const profileLink = screen.getByRole("link", { name: "Profile" });
    fireEvent.click(profileLink);

    expect(await screen.findByRole("heading", { name: /User & Tenant Profile/i })).toBeInTheDocument();
    expect(screen.getByText("admin@primary.org")).toBeInTheDocument();
    expect(screen.getByText("primary-org")).toBeInTheDocument();
    expect(screen.getByText(/Verified Role & Permission Grants/i)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Profile" })).toHaveAttribute("aria-current", "page");
  });

  it("opens inline notifications popover from header bell without redirecting and acknowledges alert", async () => {
    let unread = 1;
    let acked = false;
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      if (url.includes("/auth/login")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "access-token",
            refresh_token: "refresh-token",
            user: mockAdminUser,
            organization: mockOrg,
            role: "SYSTEM_ADMIN",
          }),
          headers: new Headers(),
        });
      }
      if (url.includes("/auth/me")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ user: mockAdminUser, organization: mockOrg, role: "SYSTEM_ADMIN" }),
          headers: new Headers(),
        });
      }
      if (url.includes("/alerts/unread-count")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ unread_count: unread }),
          headers: new Headers(),
        });
      }
      if (url.includes("/alerts/alert-1/acknowledge") && init?.method === "PATCH") {
        unread = 0;
        acked = true;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({ id: "alert-1", is_acknowledged: true }),
          headers: new Headers(),
        });
      }
      if (url.includes("/alerts")) {
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            items: [
              {
                id: "alert-1",
                organization_id: mockOrg.id,
                scope: "ORGANIZATION",
                period_start_date: "2026-11-01",
                severity: "CRITICAL",
                alert_type: "BUDGET_THRESHOLD",
                title: "Monthly Cap Exceeded",
                message: "Organization spend reached 105% of monthly budget.",
                is_acknowledged: acked,
                created_at: "2026-11-27T12:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 12,
          }),
          headers: new Headers(),
        });
      }
      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({}),
        headers: new Headers(),
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    renderApp(["/login"]);
    enterCredentials("admin@primary.org");
    fireEvent.click(screen.getByRole("button", { name: /^Sign in$/i }));

    expect(await screen.findByText(/Executive Spend Dashboard/i)).toBeInTheDocument();

    const miniBar = await screen.findByRole("status", { name: "New alert notification" });
    expect(within(miniBar).getByText("Monthly Cap Exceeded")).toBeInTheDocument();
    fireEvent.click(within(miniBar).getByRole("button", { name: "Dismiss notification bar" }));
    expect(screen.queryByRole("status", { name: "New alert notification" })).not.toBeInTheDocument();

    const bellBtn = await screen.findByRole("button", { name: /Notifications \(1 unread\)/i });
    fireEvent.click(bellBtn);

    const dialog = await screen.findByRole("dialog", { name: "Notifications" });
    expect(within(dialog).getByText("Monthly Cap Exceeded")).toBeInTheDocument();
    expect(within(dialog).getByText(/Organization spend reached 105%/i)).toBeInTheDocument();
    // Remained on dashboard instead of redirecting to budgets
    expect(screen.getByRole("link", { name: "Dashboard" })).toHaveAttribute("aria-current", "page");

    fireEvent.click(within(dialog).getByRole("button", { name: /^Acknowledge$/i }));

    await waitFor(() => {
      expect(within(dialog).getByText("Acknowledged")).toBeInTheDocument();
    });
  });
});

