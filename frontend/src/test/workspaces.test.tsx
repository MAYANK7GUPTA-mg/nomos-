/**
 * Frontend tests for OnboardingPage and WorkspaceSettingsPage.
 */

import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ToastProvider } from "../design-system";
import { OnboardingPage } from "../pages/OnboardingPage";
import { WorkspaceSettingsPage } from "../pages/WorkspaceSettingsPage";

const mockApplyAuthSession = vi.fn();
const mockRefreshProfile = vi.fn();
const mockLogout = vi.fn();

const mockAuthState = {
  user: {
    id: "u-1",
    email: "founder@acme.com",
    full_name: "Founder",
    is_active: true,
    has_password: false,
    oauth_provider: "google",
  },
  organization: {
    id: "org-1",
    name: "Acme Corp",
    slug: "acme-corp",
    default_currency: "USD",
    workspace_type: "ORGANIZATION" as const,
    description: "Cloud team",
  },
  role: "OWNER" as const,
  workspaces: [],
  needsOnboarding: true,
  isAuthenticated: true,
  isLoading: false,
  error: null,
  login: vi.fn(),
  logout: mockLogout,
  refreshProfile: mockRefreshProfile,
  applyAuthSession: mockApplyAuthSession,
  switchWorkspace: vi.fn(),
  clearError: vi.fn(),
};

vi.mock("../context/AuthContext", () => ({
  useAuth: () => mockAuthState,
}));

describe("Multi-Tenant Onboarding & Workspace Settings", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    mockApplyAuthSession.mockReset();
    mockRefreshProfile.mockReset();
  });

  it("renders Personal, Organization, and Join options on OnboardingPage", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        json: async () => [],
        headers: new Headers(),
      })
    );

    render(
      <MemoryRouter>
        <ToastProvider>
          <OnboardingPage />
        </ToastProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText(/Choose how you want to use NOMOS/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create Personal Workspace/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Create Organization/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Join with Token/i })).toBeInTheDocument();
  });

  it("renders WorkspaceSettingsPage with members and invitations for OWNER", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn((url: string) => {
        if (url.includes("/workspaces/members")) {
          return Promise.resolve({
            ok: true,
            status: 200,
            json: async () => [
              {
                id: "m-1",
                user_id: "u-1",
                email: "founder@acme.com",
                full_name: "Founder",
                role: "OWNER",
                is_active: true,
                created_at: new Date().toISOString(),
              },
            ],
            headers: new Headers(),
          });
        }
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => [],
          headers: new Headers(),
        });
      })
    );

    render(
      <MemoryRouter>
        <ToastProvider>
          <WorkspaceSettingsPage />
        </ToastProvider>
      </MemoryRouter>
    );

    expect(await screen.findByText("Workspace Settings & Access")).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.getByText("founder@acme.com")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Create Invitation/i })).toBeInTheDocument();

    fireEvent.change(screen.getByPlaceholderText("colleague@company.com"), {
      target: { value: "teammate@acme.com" },
    });
    expect(screen.getByPlaceholderText("colleague@company.com")).toHaveValue("teammate@acme.com");
  });
});
