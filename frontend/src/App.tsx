/**
 * Main application router and view hierarchy.
 * Authoritative specification: docs/system-design.md v2.0.0.
 */

import { Navigate, Route, Routes } from "react-router-dom";
import { AnonymousRoute } from "./components/AnonymousRoute";
import { Layout } from "./components/Layout";
import { ProtectedRoute } from "./components/ProtectedRoute";
import { ToastProvider } from "./design-system";
import { AllocationsPage } from "./pages/AllocationsPage";
import { BudgetsPage } from "./pages/BudgetsPage";
import { CostRecordsPage } from "./pages/CostRecordsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DesignSystemPreviewPage } from "./pages/DesignSystemPreviewPage";
import { ImportPage } from "./pages/ImportPage";
import { IntelligencePage } from "./pages/IntelligencePage";
import { LoginPage } from "./pages/LoginPage";
import { NotFoundPage } from "./pages/NotFoundPage";
import { OAuthCallbackPage } from "./pages/OAuthCallbackPage";
import { OnboardingPage } from "./pages/OnboardingPage";
import { ProfilePage } from "./pages/ProfilePage";
import { WorkspaceSettingsPage } from "./pages/WorkspaceSettingsPage";

export default function App() {
  return (
    <ToastProvider>
      <Routes>
        {/* Public / Anonymous Only Routes */}
        <Route
          path="/login"
          element={
            <AnonymousRoute>
              <LoginPage />
            </AnonymousRoute>
          }
        />

        {/* OAuth Callback Route (public — tokens arrive via URL params) */}
        <Route path="/auth/callback" element={<OAuthCallbackPage />} />

        {/* Authenticated Onboarding Route (for first-time or multi-workspace creation) */}
        <Route
          path="/onboarding"
          element={
            <ProtectedRoute>
              <OnboardingPage />
            </ProtectedRoute>
          }
        />

        {/* Standalone Design System Preview Route */}
        <Route path="/design-system" element={<DesignSystemPreviewPage />} />

        {/* Authenticated & Protected Application Shell */}
        <Route
          element={
            <ProtectedRoute>
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route path="/" element={<Navigate to="/dashboard" replace />} />
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/costs" element={<CostRecordsPage />} />
          <Route path="/allocations" element={<AllocationsPage />} />
          <Route path="/budgets" element={<BudgetsPage />} />
          <Route path="/intelligence" element={<IntelligencePage />} />
          <Route
            path="/import"
            element={
              <ProtectedRoute allowedRoles={["OWNER", "ADMIN", "SYSTEM_ADMIN", "FINOPS_MANAGER"]}>
                <ImportPage />
              </ProtectedRoute>
            }
          />
          <Route path="/workspace" element={<WorkspaceSettingsPage />} />
          <Route path="/profile" element={<ProfilePage />} />
        </Route>

        {/* Fallback Not Found Route */}
        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </ToastProvider>
  );
}
