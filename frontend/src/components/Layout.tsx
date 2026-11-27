/**
 * Primary Enterprise FinOps Application Shell Layout (Aurora-inspired light architecture).
 * Provides crisp sidebar navigation, global search bar, workspace switcher,
 * role/tenant badges, and responsive 375px-safe mobile drawer.
 */

import React, { Component, ErrorInfo, FormEvent, ReactNode, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Bell,
  Building2,
  Check,
  GitBranch,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Search,
  ShieldAlert,
  UploadCloud,
  UserCog,
  X,
} from "lucide-react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { Button, Dialog } from "../design-system";
import { budgetService } from "../services/budget";
import type { Alert as FinOpsAlert } from "../types/budget";
import { NomosLogo, NomosLogoMark } from "./NomosLogo";
import { RoleGuard } from "./RoleGuard";

interface BoundaryProps {
  children: ReactNode;
}

interface BoundaryState {
  hasError: boolean;
  message: string;
}

class PageErrorBoundary extends Component<BoundaryProps, BoundaryState> {
  state: BoundaryState = { hasError: false, message: "" };

  static getDerivedStateFromError(error: Error): BoundaryState {
    return { hasError: true, message: error.message || "Unexpected rendering failure." };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("PageErrorBoundary caught rendering error:", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="p-6 sm:p-10 max-w-xl mx-auto">
          <div className="rounded-xl border border-rose-200 bg-rose-50 p-6 text-rose-900 space-y-3">
            <div className="flex items-center gap-2 font-semibold text-base">
              <AlertTriangle className="w-5 h-5 text-rose-600 shrink-0" />
              <span>Section Failed to Render</span>
            </div>
            <p className="text-sm text-rose-700">{this.state.message}</p>
            <button
              type="button"
              onClick={() => this.setState({ hasError: false, message: "" })}
              className="px-4 py-2 text-xs font-semibold rounded-lg bg-rose-600 text-white hover:bg-rose-700 cursor-pointer border-0"
            >
              Retry Section
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}

const ROUTE_TITLES: Record<string, string> = {
  "/dashboard": "Executive Spend Dashboard",
  "/costs": "Cost Records Explorer",
  "/allocations": "Cost Allocations & Rules",
  "/budgets": "Budgets & Alerts",
  "/intelligence": "Cost Intelligence",
  "/import": "Billing CSV Ingestion",
  "/workspace": "Workspace Settings",
  "/profile": "Account Settings",
};

function getInitials(name?: string | null): string {
  if (!name) return "U";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "U";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function playAlertFeedback(): void {
  try {
    if (typeof navigator !== "undefined" && typeof navigator.vibrate === "function") {
      navigator.vibrate([120, 60, 120]);
    }
  } catch {
    // ignore unsupported vibration API
  }

  try {
    if (typeof window === "undefined") return;
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;

    const ctx = new AudioCtx();
    const now = ctx.currentTime;
    const notes = [587.33, 880]; // D5 -> A5 crisp notification chime
    notes.forEach((freq, idx) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(freq, now + idx * 0.11);
      gain.gain.setValueAtTime(0.0001, now + idx * 0.11);
      gain.gain.exponentialRampToValueAtTime(0.08, now + idx * 0.11 + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + idx * 0.11 + 0.18);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + idx * 0.11);
      osc.stop(now + idx * 0.11 + 0.2);
    });
    window.setTimeout(() => {
      void ctx.close().catch(() => undefined);
    }, 600);
  } catch {
    // ignore audio playback blocked or unavailable in test environments
  }
}

export const Layout: React.FC = () => {
  const { user, organization, role, workspaces, switchWorkspace, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
  const [quickSearch, setQuickSearch] = useState("");
  const [isSwitchingWorkspace, setIsSwitchingWorkspace] = useState(false);
  const [isLogoutDialogOpen, setIsLogoutDialogOpen] = useState(false);
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  const [isNotificationsOpen, setIsNotificationsOpen] = useState(false);
  const [alerts, setAlerts] = useState<FinOpsAlert[]>([]);
  const [unreadCount, setUnreadCount] = useState<number>(0);
  const [alertsLoading, setAlertsLoading] = useState<boolean>(false);
  const [alertsError, setAlertsError] = useState<string | null>(null);
  const [acknowledgingId, setAcknowledgingId] = useState<string | null>(null);
  const [bannerAlert, setBannerAlert] = useState<FinOpsAlert | null>(null);
  const prevUnreadCountRef = useRef<number | null>(null);
  const notificationsRef = useRef<HTMLDivElement | null>(null);
  const csvFileInputRef = useRef<HTMLInputElement | null>(null);

  const handleQuickCsvSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    closeMobileMenu();
    navigate("/import", { state: { preselectedFile: file } });
  };
  const [isSidebarCollapsed, setIsSidebarCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem("nomos_sidebar_collapsed") === "true";
    } catch {
      return false;
    }
  });
  const [sidebarWidth, setSidebarWidth] = useState<number>(() => {
    try {
      const saved = Number(window.localStorage.getItem("nomos_sidebar_width"));
      return saved >= 180 && saved <= 280 ? saved : 218;
    } catch {
      return 218;
    }
  });

  const toggleSidebarCollapse = () => {
    setIsSidebarCollapsed((prev) => {
      const next = !prev;
      try {
        window.localStorage.setItem("nomos_sidebar_collapsed", String(next));
      } catch {
        // ignore storage errors
      }
      return next;
    });
  };

  const handleSidebarResizeStart = (e: React.MouseEvent<HTMLDivElement>) => {
    e.preventDefault();
    const startX = e.clientX;
    const initialWidth = isSidebarCollapsed ? 68 : sidebarWidth;

    const onMouseMove = (moveEvent: MouseEvent) => {
      const delta = moveEvent.clientX - startX;
      const nextWidth = Math.min(280, Math.max(180, initialWidth + delta));
      if (isSidebarCollapsed && nextWidth >= 140) {
        setIsSidebarCollapsed(false);
      }
      setSidebarWidth(nextWidth);
    };

    const onMouseUp = (upEvent: MouseEvent) => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
      const finalWidth = Math.min(280, Math.max(180, initialWidth + (upEvent.clientX - startX)));
      try {
        window.localStorage.setItem("nomos_sidebar_width", String(finalWidth));
      } catch {
        // ignore storage errors
      }
    };

    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
  };

  const pageTitle = ROUTE_TITLES[location.pathname] ?? "Nomos Governance";

  useEffect(() => {
    setIsMobileMenuOpen(false);
    setIsNotificationsOpen(false);
    document.title = `${pageTitle} — Nomos`;
    if (
      typeof window.scrollTo === "function" &&
      !navigator.userAgent?.toLowerCase().includes("jsdom")
    ) {
      window.scrollTo({ top: 0 });
    }
  }, [location.pathname, pageTitle]);

  const getDismissedBannerIds = (): Set<string> => {
    try {
      const raw = window.localStorage.getItem("nomos_dismissed_banner_alerts");
      const parsed = raw ? (JSON.parse(raw) as unknown) : [];
      return Array.isArray(parsed) ? new Set(parsed.map(String)) : new Set();
    } catch {
      return new Set();
    }
  };

  const dismissBannerAlert = (alertId: string) => {
    setBannerAlert(null);
    try {
      const ids = getDismissedBannerIds();
      ids.add(alertId);
      const bounded = Array.from(ids).slice(-50);
      window.localStorage.setItem("nomos_dismissed_banner_alerts", JSON.stringify(bounded));
    } catch {
      // ignore storage errors
    }
  };

  const syncTopbarAlerts = async (forceBannerOnNew = false) => {
    try {
      const countRes = await budgetService.getUnreadCount();
      if (typeof countRes?.unread_count !== "number") return;
      const nextCount = countRes.unread_count;
      const prevCount = prevUnreadCountRef.current;
      const countIncreased = prevCount !== null && nextCount > prevCount;
      prevUnreadCountRef.current = nextCount;
      setUnreadCount(nextCount);

      if (nextCount === 0) {
        setBannerAlert(null);
        return;
      }

      if (forceBannerOnNew || countIncreased || prevCount === null) {
        const listRes = await budgetService.listAlerts({ is_acknowledged: false, page: 1, page_size: 5 });
        const latestUnread = Array.isArray(listRes?.items) ? listRes.items[0] : undefined;
        if (latestUnread) {
          const dismissedIds = getDismissedBannerIds();
          if (forceBannerOnNew || countIncreased || !dismissedIds.has(latestUnread.id)) {
            setBannerAlert(latestUnread);
          }
        }
      }

      if (forceBannerOnNew || countIncreased) {
        playAlertFeedback();
      }
    } catch {
      // Ignore background notification polling failures
    }
  };

  const fetchRecentAlerts = async () => {
    setAlertsLoading(true);
    setAlertsError(null);
    try {
      const [listRes, countRes] = await Promise.all([
        budgetService.listAlerts({ page: 1, page_size: 12 }),
        budgetService.getUnreadCount(),
      ]);
      const items = Array.isArray(listRes?.items) ? listRes.items : [];
      setAlerts(items);
      if (typeof countRes?.unread_count === "number") {
        prevUnreadCountRef.current = countRes.unread_count;
        setUnreadCount(countRes.unread_count);
      }
    } catch (err) {
      setAlertsError(err instanceof Error ? err.message : "Failed to load notifications.");
    } finally {
      setAlertsLoading(false);
    }
  };

  useEffect(() => {
    if (!organization?.id) return;
    prevUnreadCountRef.current = null;
    void syncTopbarAlerts(false);
  }, [organization?.id]);

  useEffect(() => {
    if (!organization?.id) return;
    void syncTopbarAlerts(false);
  }, [location.pathname]);

  useEffect(() => {
    const onAlertsUpdated = (event: Event) => {
      const detail = (event as CustomEvent<{ releasedCount?: number }>).detail;
      const released = Boolean(detail?.releasedCount && detail.releasedCount > 0);
      void syncTopbarAlerts(released);
      if (isNotificationsOpen) {
        void fetchRecentAlerts();
      }
    };
    window.addEventListener("nomos:alerts-updated", onAlertsUpdated);
    return () => window.removeEventListener("nomos:alerts-updated", onAlertsUpdated);
  }, [isNotificationsOpen]);

  useEffect(() => {
    if (!isNotificationsOpen) return;
    const handleOutsideClick = (event: MouseEvent) => {
      if (
        notificationsRef.current &&
        !notificationsRef.current.contains(event.target as Node)
      ) {
        setIsNotificationsOpen(false);
      }
    };
    const handleEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setIsNotificationsOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutsideClick);
    document.addEventListener("keydown", handleEscape);
    return () => {
      document.removeEventListener("mousedown", handleOutsideClick);
      document.removeEventListener("keydown", handleEscape);
    };
  }, [isNotificationsOpen]);

  const handleToggleNotifications = () => {
    const next = !isNotificationsOpen;
    setIsNotificationsOpen(next);
    if (next) {
      if (bannerAlert) {
        dismissBannerAlert(bannerAlert.id);
      }
      void fetchRecentAlerts();
    }
  };

  const handleAcknowledgeNotification = async (alertId: string) => {
    setAcknowledgingId(alertId);
    try {
      await budgetService.acknowledgeAlert(alertId);
      setAlerts((prev) =>
        prev.map((item) =>
          item.id === alertId ? { ...item, is_acknowledged: true } : item
        )
      );
      if (bannerAlert?.id === alertId) {
        dismissBannerAlert(alertId);
      }
      setUnreadCount((prev) => {
        const next = Math.max(0, prev - 1);
        prevUnreadCountRef.current = next;
        return next;
      });
      window.dispatchEvent(new Event("nomos:alerts-updated"));
    } catch (err) {
      setAlertsError(err instanceof Error ? err.message : "Failed to acknowledge alert.");
    } finally {
      setAcknowledgingId(null);
    }
  };

  const closeMobileMenu = () => setIsMobileMenuOpen(false);

  const handleConfirmLogout = async () => {
    setIsLoggingOut(true);
    try {
      await logout();
      setIsLogoutDialogOpen(false);
      navigate("/login", { replace: true });
    } finally {
      setIsLoggingOut(false);
    }
  };

  const handleSearchSubmit = (e: FormEvent) => {
    e.preventDefault();
    const term = quickSearch.trim().toLowerCase();
    if (!term) {
      navigate("/costs");
      return;
    }

    if (term.includes("dash") || term.includes("home")) {
      navigate("/dashboard");
    } else if (term.includes("alloc") || term.includes("rule") || term.includes("residual")) {
      navigate("/allocations");
    } else if (term.includes("budget") || term.includes("alert")) {
      navigate("/budgets");
    } else if (term.includes("intel") || term.includes("anomal") || term.includes("saving")) {
      navigate("/intelligence");
    } else if (term.includes("import") || term.includes("csv") || term.includes("upload")) {
      navigate("/import");
    } else if (term.includes("work") || term.includes("member") || term.includes("invite")) {
      navigate("/workspace");
    } else if (term.includes("prof") || term.includes("account") || term.includes("pass")) {
      navigate("/profile");
    } else {
      navigate(`/costs?search=${encodeURIComponent(quickSearch.trim())}`);
    }
  };

  const handleWorkspaceChange = async (nextOrgId: string) => {
    if (!nextOrgId || nextOrgId === organization?.id || isSwitchingWorkspace) return;
    setIsSwitchingWorkspace(true);
    try {
      await switchWorkspace(nextOrgId);
    } finally {
      setIsSwitchingWorkspace(false);
    }
  };

  const roleBadgeVariantClass =
    role === "SYSTEM_ADMIN" || role === "OWNER" || role === "ADMIN"
      ? "system-admin"
      : role === "FINOPS_MANAGER"
        ? "finops-manager"
        : "";

  const canIngest =
    role === "OWNER" || role === "ADMIN" || role === "SYSTEM_ADMIN" || role === "FINOPS_MANAGER";

  return (
    <div
      className="ds-app-shell"
      style={
        {
          "--ds-sidebar-width": isSidebarCollapsed ? "68px" : `${sidebarWidth}px`,
        } as React.CSSProperties
      }
    >
      <a href="#main-content" className="ds-skip-link">
        Skip to main content
      </a>

      {isMobileMenuOpen && (
        <button
          type="button"
          className="ds-sidebar-backdrop"
          onClick={closeMobileMenu}
          aria-label="Close navigation menu"
        />
      )}

      {/* Left Sidebar Navigation */}
      <nav
        id="app-sidebar"
        className={`ds-sidebar${isMobileMenuOpen ? " open" : ""}${isSidebarCollapsed ? " collapsed" : ""}`}
        aria-label="Main navigation"
      >
        <div
          className="hidden md:block ds-sidebar-resizer"
          role="separator"
          aria-orientation="vertical"
          aria-label="Drag to resize sidebar width"
          title="Drag to resize sidebar (double-click to toggle)"
          onMouseDown={handleSidebarResizeStart}
          onDoubleClick={toggleSidebarCollapse}
        />

        <div className="relative flex items-center justify-center px-3 pt-2.5 pb-2 border-b border-[#F1F5F9]">
          <Link
            to="/dashboard"
            className="ds-sidebar-brand w-full !justify-center !px-0 !min-h-0 py-1"
            onClick={closeMobileMenu}
            aria-label="Nomos, go to dashboard"
          >
            {isSidebarCollapsed ? (
              <NomosLogoMark variant="green" className="w-8 h-7" />
            ) : (
              <NomosLogo showSubtitle className="w-[118px]" />
            )}
          </Link>

          <button
            type="button"
            onClick={closeMobileMenu}
            className="md:hidden absolute right-3 top-3 p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 border-0 bg-transparent cursor-pointer"
            aria-label="Close sidebar"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="ds-sidebar-nav">
          {/* Overview Group */}
          <div className="ds-nav-group">
            <div className="ds-nav-group-title">Overview</div>
            <NavLink
              to="/dashboard"
              className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
              onClick={closeMobileMenu}
            >
              <LayoutDashboard className="ds-nav-item-icon" aria-hidden="true" />
              <span>Dashboard</span>
            </NavLink>
          </div>

          {/* Cost Management Group */}
          <div className="ds-nav-group">
            <div className="ds-nav-group-title">Cost Management</div>
            <NavLink
              to="/costs"
              className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
              onClick={closeMobileMenu}
            >
              <BarChart3 className="ds-nav-item-icon" aria-hidden="true" />
              <span>Cost Records</span>
            </NavLink>

            <RoleGuard allowedRoles={["OWNER", "ADMIN", "SYSTEM_ADMIN", "FINOPS_MANAGER"]}>
              <NavLink
                to="/import"
                className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
                onClick={closeMobileMenu}
              >
                <UploadCloud className="ds-nav-item-icon" aria-hidden="true" />
                <span>Import</span>
              </NavLink>

              <NavLink
                to="/allocations"
                className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
                onClick={closeMobileMenu}
              >
                <GitBranch className="ds-nav-item-icon" aria-hidden="true" />
                <span>Allocations</span>
              </NavLink>
            </RoleGuard>

            <NavLink
              to="/budgets"
              className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
              onClick={closeMobileMenu}
            >
              <ShieldAlert className="ds-nav-item-icon" aria-hidden="true" />
              <span>Budgets</span>
            </NavLink>
          </div>

          {/* Intelligence Group */}
          <div className="ds-nav-group">
            <div className="ds-nav-group-title">Intelligence</div>
            <NavLink
              to="/intelligence"
              className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
              onClick={closeMobileMenu}
            >
              <Lightbulb className="ds-nav-item-icon" aria-hidden="true" />
              <span>Cost Insights</span>
            </NavLink>
          </div>

          {/* Account Group */}
          <div className="ds-nav-group">
            <div className="ds-nav-group-title">Account</div>
            <NavLink
              to="/workspace"
              className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
              onClick={closeMobileMenu}
            >
              <Building2 className="ds-nav-item-icon" aria-hidden="true" />
              <span>Workspace</span>
            </NavLink>

            <NavLink
              to="/profile"
              className={({ isActive }) => `ds-nav-item${isActive ? " active" : ""}`}
              onClick={closeMobileMenu}
            >
              <UserCog className="ds-nav-item-icon" aria-hidden="true" />
              <span>Profile</span>
            </NavLink>
          </div>
        </div>

        {/* Meaningful Workspace Summary Card (Aurora-inspired light card) */}
        <div className="ds-sidebar-footer">
          <div className="ds-sidebar-promo-card">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <p className="text-[11px] font-semibold uppercase tracking-wider text-[#1B4332] m-0">
                  {organization?.workspace_type === "INDIVIDUAL" ? "Personal Ledger" : "Active Workspace"}
                </p>
                <p
                  className="text-sm font-bold text-slate-900 truncate mt-0.5 mb-0"
                  title={organization?.name ?? "Nomos Workspace"}
                >
                  {organization?.name ?? "Nomos Workspace"}
                </p>
              </div>
              <span className="shrink-0 rounded-md bg-white border border-[#EAEEF4] px-1.5 py-0.5 text-[10px] font-bold text-[#1B4332] font-mono">
                {organization?.default_currency ?? "USD"}
              </span>
            </div>

            <ul className="space-y-1 text-[11.5px] text-slate-600 m-0 p-0 list-none">
              <li className="flex items-center gap-1.5">
                <Check className="w-3.5 h-3.5 text-[#1B4332] shrink-0" />
                <span>Deterministic FinOps Ledger</span>
              </li>
              <li className="flex items-center gap-1.5">
                <Check className="w-3.5 h-3.5 text-[#1B4332] shrink-0" />
                <span>Role: {(role ?? "VIEWER").replace(/_/g, " ")}</span>
              </li>
              <li className="flex items-center gap-1.5">
                <Check className="w-3.5 h-3.5 text-[#1B4332] shrink-0" />
                <span>{workspaces.length || 1} connected workspace{workspaces.length === 1 ? "" : "s"}</span>
              </li>
            </ul>

            <div className="flex items-center gap-2 pt-0.5">
              {canIngest ? (
                <>
                  <input
                    ref={csvFileInputRef}
                    type="file"
                    accept=".csv,.txt,text/csv"
                    className="hidden"
                    onChange={handleQuickCsvSelect}
                    aria-hidden="true"
                  />
                  <button
                    type="button"
                    onClick={() => csvFileInputRef.current?.click()}
                    className="flex-1 text-center rounded-lg bg-[#1B4332] hover:bg-[#143326] text-white text-xs font-semibold py-2 px-3 border-0 cursor-pointer transition-colors"
                  >
                    Upload CSV
                  </button>
                </>
              ) : (
                <Link
                  to="/costs"
                  onClick={closeMobileMenu}
                  className="flex-1 text-center rounded-lg bg-[#1B4332] hover:bg-[#143326] text-white text-xs font-semibold py-2 px-3 no-underline transition-colors"
                >
                  Explore Costs
                </Link>
              )}
              <Link
                to="/onboarding"
                onClick={closeMobileMenu}
                title="Create new workspace"
                aria-label="Create new workspace"
                className="inline-flex items-center justify-center rounded-lg bg-white hover:bg-slate-50 border border-slate-200 text-slate-700 p-2 no-underline transition-colors"
              >
                <Plus className="w-3.5 h-3.5" />
              </Link>
            </div>
          </div>
        </div>
      </nav>

      {/* Main Content Area */}
      <div className="ds-workspace relative">
        {/* Centered Sidebar Boundary Collapse Toggle */}
        <button
          type="button"
          onClick={toggleSidebarCollapse}
          className="hidden md:inline-flex items-center justify-center w-7 h-7 rounded-full border border-[#E2E8F0] bg-white hover:bg-[#FAFBFD] text-slate-600 hover:text-[#1B4332] shadow-xs cursor-pointer transition-all fixed top-[20px] -translate-x-1/2 z-50"
          style={{ left: isSidebarCollapsed ? "68px" : `${sidebarWidth}px` }}
          aria-label={isSidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
          title={isSidebarCollapsed ? "Expand sidebar" : "Collapse sidebar to expand dashboard"}
        >
          {isSidebarCollapsed ? (
            <PanelLeftOpen className="w-3.5 h-3.5" aria-hidden="true" />
          ) : (
            <PanelLeftClose className="w-3.5 h-3.5" aria-hidden="true" />
          )}
        </button>

        {/* Top Navigation Bar */}
        <header className="ds-topbar">
          <div className="ds-topbar-left">
            <button
              type="button"
              className="ds-mobile-toggle"
              onClick={() => setIsMobileMenuOpen((prev) => !prev)}
              aria-label={isMobileMenuOpen ? "Close navigation menu" : "Open navigation menu"}
              aria-expanded={isMobileMenuOpen}
              aria-controls="app-sidebar"
            >
              <Menu className="w-5 h-5" />
            </button>

            <form
              onSubmit={handleSearchSubmit}
              className="ds-topbar-search-form"
              role="search"
              aria-label="Global workspace search"
            >
              <Search
                className="w-4 h-4 text-slate-400 absolute left-3.5 pointer-events-none"
                aria-hidden="true"
              />
              <input
                type="search"
                value={quickSearch}
                onChange={(e) => setQuickSearch(e.target.value)}
                placeholder="Search costs or pages..."
                aria-label="Search cloud costs or pages"
                className="ds-topbar-search-input"
              />
            </form>
          </div>

          <div className="ds-topbar-right">
            {organization && workspaces.length > 1 ? (
              <div className="ds-tenant-badge hover:bg-slate-50 transition-colors">
                <span className="w-1.5 h-1.5 rounded-full bg-[#1B4332] shrink-0" aria-hidden="true" />
                <select
                  aria-label="Switch active workspace"
                  value={organization.id}
                  disabled={isSwitchingWorkspace}
                  onChange={(e) => handleWorkspaceChange(e.target.value)}
                  className="bg-transparent border-0 text-slate-800 font-semibold text-xs outline-none cursor-pointer max-w-[165px] truncate"
                >
                  {workspaces.map((ws) => (
                    <option key={ws.organization.id} value={ws.organization.id}>
                      {ws.organization.name} ({ws.role})
                    </option>
                  ))}
                </select>
                <span className="text-[11px] font-medium text-slate-400">
                  ({organization.default_currency})
                </span>
              </div>
            ) : organization ? (
              <Link
                to="/workspace"
                className="ds-tenant-badge no-underline hover:bg-slate-50 transition-colors"
                title={`Active workspace: ${organization.name}`}
              >
                <span className="w-1.5 h-1.5 rounded-full bg-[#1B4332] shrink-0" aria-hidden="true" />
                <span className="ds-tenant-name truncate">{organization.name}</span>
                <span className="text-[11px] font-medium text-slate-400">
                  ({organization.default_currency})
                </span>
              </Link>
            ) : null}

            <span className="hidden md:block h-4 w-px bg-[#EAEEF4]" aria-hidden="true" />

            <div className="relative" ref={notificationsRef}>
              <button
                type="button"
                onClick={handleToggleNotifications}
                className={`ds-topbar-icon-btn relative cursor-pointer ${
                  isNotificationsOpen ? "!bg-slate-100 !text-[#1B4332]" : ""
                }`}
                aria-label={`Notifications${unreadCount > 0 ? ` (${unreadCount} unread)` : ""}`}
                aria-expanded={isNotificationsOpen}
                aria-haspopup="dialog"
                title="View Notifications"
              >
                <Bell className="w-4 h-4" aria-hidden="true" />
                {unreadCount > 0 && (
                  <span
                    className="absolute -top-1 -right-1 min-w-[16px] h-4 px-1 rounded-full bg-rose-600 text-white text-[10px] font-bold leading-none flex items-center justify-center shadow-xs"
                    aria-hidden="true"
                  >
                    {unreadCount > 99 ? "99+" : unreadCount}
                  </span>
                )}
              </button>

              {!isNotificationsOpen && bannerAlert && (
                <div
                  role="status"
                  aria-label="New alert notification"
                  className="absolute right-0 mt-2 w-[min(calc(100vw-2rem),340px)] rounded-xl border border-[#EAEEF4] bg-white shadow-lg z-40 px-3.5 py-2.5 flex items-start gap-2.5"
                >
                  <span
                    className={`mt-1 w-2 h-2 rounded-full shrink-0 ${
                      bannerAlert.severity === "CRITICAL"
                        ? "bg-rose-500 animate-pulse"
                        : "bg-amber-500 animate-pulse"
                    }`}
                    aria-hidden="true"
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5">
                      <span
                        className={`inline-flex items-center rounded px-1.5 py-0.5 text-[9.5px] font-bold uppercase ${
                          bannerAlert.severity === "CRITICAL"
                            ? "bg-rose-100 text-rose-700"
                            : "bg-amber-100 text-amber-800"
                        }`}
                      >
                        {bannerAlert.severity}
                      </span>
                      <p className="text-xs font-semibold text-slate-900 truncate m-0">
                        {bannerAlert.title}
                      </p>
                    </div>
                    <p className="text-[11px] text-slate-600 truncate mt-0.5 mb-0">
                      {bannerAlert.message}
                    </p>
                  </div>
                  <div className="flex items-center gap-1 shrink-0">
                    <button
                      type="button"
                      onClick={() => {
                        dismissBannerAlert(bannerAlert.id);
                        setIsNotificationsOpen(true);
                        void fetchRecentAlerts();
                      }}
                      className="text-[11px] font-semibold text-[#1B4332] hover:underline bg-transparent border-0 px-1.5 py-0.5 cursor-pointer"
                    >
                      View
                    </button>
                    <button
                      type="button"
                      onClick={() => dismissBannerAlert(bannerAlert.id)}
                      aria-label="Dismiss notification bar"
                      title="Close notification"
                      className="p-1 rounded-md text-slate-400 hover:text-slate-700 hover:bg-slate-100 bg-transparent border-0 cursor-pointer"
                    >
                      <X className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>
                </div>
              )}

              {isNotificationsOpen && (
                <div
                  role="dialog"
                  aria-label="Notifications"
                  className="absolute right-0 mt-2 w-[min(calc(100vw-2rem),380px)] rounded-xl border border-[#EAEEF4] bg-white shadow-xl z-50 overflow-hidden"
                >
                  <div className="flex items-center justify-between px-4 py-3 border-b border-[#EAEEF4] bg-[#FAFBFD]">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-semibold text-slate-900">Notifications</span>
                      {unreadCount > 0 && (
                        <span className="inline-flex items-center rounded-full bg-rose-50 text-rose-700 border border-rose-200 px-2 py-0.5 text-[11px] font-semibold">
                          {unreadCount} unread
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => setIsNotificationsOpen(false)}
                      className="p-1 rounded-md text-slate-400 hover:text-slate-600 hover:bg-slate-100 border-0 bg-transparent cursor-pointer"
                      aria-label="Close notifications"
                    >
                      <X className="w-3.5 h-3.5" aria-hidden="true" />
                    </button>
                  </div>

                  <div className="max-h-[360px] overflow-y-auto divide-y divide-[#F1F5F9]">
                    {alertsLoading ? (
                      <div className="px-4 py-6 text-center text-xs text-slate-500">
                        Loading alerts...
                      </div>
                    ) : alertsError ? (
                      <div className="px-4 py-5 text-center text-xs text-rose-600">
                        {alertsError}
                      </div>
                    ) : alerts.length === 0 ? (
                      <div className="px-4 py-7 text-center space-y-1">
                        <Bell className="w-6 h-6 text-slate-300 mx-auto" aria-hidden="true" />
                        <p className="text-xs font-medium text-slate-700 m-0">
                          All caught up
                        </p>
                        <p className="text-[11px] text-slate-500 m-0">
                          No budget threshold or anomaly alerts right now.
                        </p>
                      </div>
                    ) : (
                      alerts.map((alert) => {
                        const isCritical = alert.severity === "CRITICAL";
                        const isWarning = alert.severity === "WARNING";
                        const targetRoute =
                          alert.alert_type === "ANOMALY_SPIKE"
                            ? "/intelligence"
                            : "/budgets?tab=alerts";
                        return (
                          <div
                            key={alert.id}
                            className={`px-4 py-3 text-left transition-colors ${
                              alert.is_acknowledged ? "bg-white" : "bg-[#1B4332]/[0.025]"
                            }`}
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div className="flex items-center gap-1.5 flex-wrap">
                                {!alert.is_acknowledged && (
                                  <span
                                    className="w-2 h-2 rounded-full bg-rose-500 shrink-0"
                                    title="Unread alert"
                                  />
                                )}
                                <span
                                  className={`inline-flex items-center rounded px-1.5 py-0.5 text-[10px] font-bold uppercase ${
                                    isCritical
                                      ? "bg-rose-100 text-rose-700"
                                      : isWarning
                                        ? "bg-amber-100 text-amber-800"
                                        : "bg-slate-100 text-slate-700"
                                  }`}
                                >
                                  {alert.severity}
                                </span>
                                <span className="text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                  {alert.alert_type === "ANOMALY_SPIKE"
                                    ? "Anomaly"
                                    : alert.alert_type === "BUDGET_THRESHOLD"
                                      ? "Budget"
                                      : alert.scope}
                                </span>
                              </div>
                              <span className="text-[11px] text-slate-400 whitespace-nowrap">
                                {new Date(alert.created_at).toLocaleDateString()}
                              </span>
                            </div>

                            <p className="text-xs font-semibold text-slate-900 mt-1.5 mb-0.5">
                              {alert.title}
                            </p>
                            <p className="text-[11.5px] text-slate-600 leading-snug m-0 line-clamp-2">
                              {alert.message}
                            </p>

                            <div className="flex items-center justify-between gap-2 mt-2">
                              <Link
                                to={targetRoute}
                                onClick={() => setIsNotificationsOpen(false)}
                                className="text-[11px] font-semibold text-[#1B4332] hover:underline no-underline"
                              >
                                View details
                              </Link>
                              {!alert.is_acknowledged && canIngest ? (
                                <button
                                  type="button"
                                  disabled={acknowledgingId === alert.id}
                                  onClick={() => void handleAcknowledgeNotification(alert.id)}
                                  className="inline-flex items-center gap-1 rounded-md border border-[#E2E8F0] bg-white hover:bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700 cursor-pointer disabled:opacity-50"
                                >
                                  <Check className="w-3 h-3 text-[#1B4332]" aria-hidden="true" />
                                  {acknowledgingId === alert.id ? "Saving..." : "Acknowledge"}
                                </button>
                              ) : (
                                <span className="text-[10.5px] text-slate-400">
                                  {alert.is_acknowledged ? "Acknowledged" : ""}
                                </span>
                              )}
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>

                  <div className="px-4 py-2.5 border-t border-[#EAEEF4] bg-[#FAFBFD] flex items-center justify-between">
                    <Link
                      to="/budgets?tab=alerts"
                      onClick={() => setIsNotificationsOpen(false)}
                      className="text-xs font-semibold text-[#1B4332] hover:underline no-underline"
                    >
                      Open Alert Center
                    </Link>
                    <Link
                      to="/intelligence"
                      onClick={() => setIsNotificationsOpen(false)}
                      className="text-xs font-medium text-slate-600 hover:text-slate-900 no-underline"
                    >
                      Cost Insights
                    </Link>
                  </div>
                </div>
              )}
            </div>

            <div className="ds-user-badge">
              <Link
                to="/profile"
                className="flex items-center gap-2.5 no-underline group"
                aria-label="Open Account Settings"
              >
                <span className="ds-user-avatar" aria-hidden="true">
                  {getInitials(user?.full_name)}
                </span>
                <div className="hidden md:flex flex-col text-left leading-none">
                  <span className="ds-user-name group-hover:text-[#1B4332] transition-colors">
                    {user?.full_name}
                  </span>
                  {role && (
                    <span className={`ds-role-badge ${roleBadgeVariantClass} mt-0.5`}>
                      {role}
                    </span>
                  )}
                </div>
              </Link>
            </div>

            <button
              type="button"
              className="ds-logout-button"
              onClick={() => setIsLogoutDialogOpen(true)}
              aria-label="Sign out"
            >
              <LogOut className="w-3.5 h-3.5" aria-hidden="true" />
              <span className="ds-logout-label">Sign out</span>
            </button>
          </div>
        </header>

        {/* Page Main Content */}
        <main id="main-content" className="ds-content-area">
          <PageErrorBoundary>
            <Outlet />
          </PageErrorBoundary>
        </main>
      </div>

      {/* Sign Out Confirmation Modal */}
      <Dialog
        isOpen={isLogoutDialogOpen}
        onClose={() => !isLoggingOut && setIsLogoutDialogOpen(false)}
        title="Sign out of Nomos?"
        description="You will need to sign in again to access your cloud governance workspace."
        maxWidth="sm"
        footer={
          <div className="flex items-center justify-end gap-2.5 w-full">
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={isLoggingOut}
              onClick={() => setIsLogoutDialogOpen(false)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              isLoading={isLoggingOut}
              disabled={isLoggingOut}
              onClick={handleConfirmLogout}
              leftIcon={<LogOut className="w-3.5 h-3.5" />}
            >
              {isLoggingOut ? "Signing out..." : "Yes, Sign out"}
            </Button>
          </div>
        }
      >
        <div className="rounded-xl border border-[#EAEEF4] bg-[#FAFBFD] p-3.5 flex items-center gap-3">
          <span
            className="w-9 h-9 rounded-full bg-[#1B4332]/[0.08] text-[#1B4332] border border-[#1B4332]/15 flex items-center justify-center text-xs font-bold shrink-0"
            aria-hidden="true"
          >
            {getInitials(user?.full_name)}
          </span>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-slate-900 truncate m-0">
              {user?.email ?? user?.full_name}
            </p>
            <p className="text-[11px] text-slate-500 truncate mt-0.5 mb-0">
              {organization ? `${organization.name} · ${(role ?? "VIEWER").replace(/_/g, " ")}` : "Active Session"}
            </p>
          </div>
        </div>
      </Dialog>
    </div>
  );
};
