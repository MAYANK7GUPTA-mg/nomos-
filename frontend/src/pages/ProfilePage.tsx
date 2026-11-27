/**
 * Account Settings & Security Page (Aurora two-column Account Settings aesthetic).
 * Displays user account identity, multi-tenant workspace metadata, interactive
 * Password & Security configuration, and RBAC Role & Permission matrix.
 */

import { FormEvent, useMemo, useState } from "react";
import {
  Building2,
  Check,
  KeyRound,
  Lock,
  Search,
  Settings,
  ShieldCheck,
  User,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Alert,
  Badge,
  Button,
  Input,
} from "../design-system";
import * as authService from "../services/auth";

type SettingSectionId = "personal" | "workspace" | "security" | "permissions";

export const ProfilePage = () => {
  const { user, organization, role, refreshProfile } = useAuth();
  const [settingFilter, setSettingFilter] = useState("");
  const [activeNav, setActiveNav] = useState<SettingSectionId>("personal");

  // Local password configuration state
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [passwordStatus, setPasswordStatus] = useState<{
    type: "success" | "error";
    message: string;
  } | null>(null);
  const [isSavingPassword, setIsSavingPassword] = useState(false);

  const hasPassword = Boolean(user?.has_password);

  const handlePasswordSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setPasswordStatus(null);

    if (newPassword.length < 12) {
      setPasswordStatus({
        type: "error",
        message: "Password must be at least 12 characters with upper, lower, digit, and special character.",
      });
      return;
    }

    if (newPassword !== confirmPassword) {
      setPasswordStatus({
        type: "error",
        message: "New password and confirmation do not match.",
      });
      return;
    }

    setIsSavingPassword(true);
    try {
      const response = await authService.setPassword({
        current_password: hasPassword ? currentPassword : undefined,
        new_password: newPassword,
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      await refreshProfile();
      setPasswordStatus({
        type: "success",
        message: response.message || "Password updated successfully.",
      });
    } catch (err) {
      setPasswordStatus({
        type: "error",
        message: err instanceof Error ? err.message : "Failed to update password.",
      });
    } finally {
      setIsSavingPassword(false);
    }
  };

  const renderPermission = (allowed: boolean, text?: string) => {
    if (allowed) {
      return (
        <Badge variant="success" size="sm">
          <Check size={12} style={{ marginRight: "4px" }} />
          {text || "Granted"}
        </Badge>
      );
    }
    return (
      <Badge variant="secondary" size="sm">
        <Lock size={12} style={{ marginRight: "4px" }} />
        Denied
      </Badge>
    );
  };

  const navItems: Array<{ id: SettingSectionId; label: string; keywords: string; icon: JSX.Element }> = [
    {
      id: "personal",
      label: "Personal Information",
      keywords: "personal name email id status account",
      icon: <User className="w-4 h-4 shrink-0" />,
    },
    {
      id: "workspace",
      label: "Organization Tenant",
      keywords: "organization tenant workspace currency slug role",
      icon: <Building2 className="w-4 h-4 shrink-0" />,
    },
    {
      id: "security",
      label: "Password & Security",
      keywords: "password security login local oauth credential",
      icon: <KeyRound className="w-4 h-4 shrink-0" />,
    },
    {
      id: "permissions",
      label: "Role & Permissions",
      keywords: "role rbac permission grants access policy matrix",
      icon: <ShieldCheck className="w-4 h-4 shrink-0" />,
    },
  ];

  const query = settingFilter.trim().toLowerCase();
  const matchesSection = useMemo(
    () => (id: SettingSectionId) => {
      if (!query) return true;
      const item = navItems.find((n) => n.id === id);
      return Boolean(
        item && (item.label.toLowerCase().includes(query) || item.keywords.includes(query))
      );
    },
    [query]
  );

  const handleNavClick = (id: SettingSectionId) => {
    setActiveNav(id);
    const el = document.getElementById(`account-section-${id}`);
    if (el && typeof el.scrollIntoView === "function") {
      el.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  };

  const roleBadgeVariant =
    role === "SYSTEM_ADMIN" || role === "OWNER" || role === "ADMIN"
      ? "admin"
      : role === "FINOPS_MANAGER"
        ? "finops"
        : "viewer";

  return (
    <div className="aurora-flush-page bg-white min-h-full flex flex-col lg:flex-row">
      {/* Left Account Settings Sub-Navigation Rail (Aurora Image 3 Left Panel) */}
      <aside
        className="w-full lg:w-[224px] shrink-0 bg-[#FAFBFD] border-b lg:border-b-0 lg:border-r border-[#EAEEF4] p-4 sm:p-5 space-y-5"
        aria-label="Account Settings Categories"
      >
        <div className="flex items-center gap-2.5 text-slate-900">
          <Settings className="w-5 h-5 text-slate-700" aria-hidden="true" />
          <h1 className="text-lg sm:text-xl font-bold tracking-tight m-0">Account Settings</h1>
        </div>

        <div className="relative">
          <Search
            className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
            aria-hidden="true"
          />
          <input
            type="search"
            value={settingFilter}
            onChange={(e) => setSettingFilter(e.target.value)}
            placeholder="Find a setting"
            aria-label="Find an account setting"
            className="w-full h-9 pl-9 pr-3 rounded-lg bg-[#EFF3F8] border border-transparent focus:border-blue-500 focus:bg-white text-xs text-slate-800 outline-none transition-colors"
          />
        </div>

        <nav className="grid grid-cols-2 lg:grid-cols-1 gap-1.5" aria-label="Account sections">
          {navItems.map((item) => {
            const isActive = activeNav === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNavClick(item.id)}
                className={`flex items-center gap-2.5 w-full text-left px-3.5 py-2.5 rounded-lg text-xs sm:text-[13px] font-medium border-0 cursor-pointer transition-colors ${
                  isActive
                    ? "bg-[#E9EFF6] text-slate-900 font-semibold"
                    : "bg-transparent text-slate-600 hover:bg-slate-100/80 hover:text-slate-900"
                }`}
              >
                <span className={isActive ? "text-slate-900" : "text-slate-500"}>{item.icon}</span>
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </nav>
      </aside>

      {/* Right Scrollable Settings Content Pane */}
      <div className="flex-1 min-w-0 px-4 sm:px-8 lg:px-12 py-6 sm:py-8">
        <div className="max-w-3xl mx-auto space-y-8">
          <div className="pb-4 border-b border-[#EAEEF4]">
            <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 m-0">
              User &amp; Tenant Profile
            </h2>
            <p className="text-xs sm:text-sm text-slate-500 mt-1 mb-0">
              Manage your identity details, workspace boundary, local password, and RBAC permission grants.
            </p>
          </div>

          {/* Section 1: Personal Information */}
          {matchesSection("personal") && (
            <section
              id="account-section-personal"
              aria-label="Personal Information"
              className="space-y-5 pb-8 border-b border-[#EAEEF4]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <User className="w-5 h-5 text-slate-700" aria-hidden="true" />
                  <h2 className="text-lg font-bold text-slate-900 m-0">Personal Info</h2>
                </div>
                <Badge variant={roleBadgeVariant} size="sm">
                  {role}
                </Badge>
              </div>

              <p className="text-xs sm:text-sm text-slate-500 m-0">
                Authenticated operator identity managed within NOMOS multi-tenant governance.
              </p>

              {/* Soft #F8FAFC Key-Value Block (Aurora Image 3 Card Box Style) */}
              <div className="rounded-xl bg-[#F6F8FB] border border-[#EDF1F7] p-4 sm:p-5 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Full Name</span>
                  <span className="sm:col-span-2 text-slate-900 font-medium">{user?.full_name}</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Primary Email</span>
                  <span className="sm:col-span-2 text-slate-900 break-all">{user?.email}</span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">User ID</span>
                  <span className="sm:col-span-2">
                    <code className="text-xs font-mono bg-white border border-slate-200 px-2 py-0.5 rounded text-slate-600 break-all">
                      {user?.id}
                    </code>
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Account Status</span>
                  <span className="sm:col-span-2">
                    {user?.is_active ? (
                      <Badge variant="success" size="sm">
                        Active &amp; Verified
                      </Badge>
                    ) : (
                      <Badge variant="destructive" size="sm">
                        Disabled
                      </Badge>
                    )}
                  </span>
                </div>
              </div>
            </section>
          )}

          {/* Section 2: Organization Tenant */}
          {matchesSection("workspace") && (
            <section
              id="account-section-workspace"
              aria-label="Organization Tenant"
              className="space-y-5 pb-8 border-b border-[#EAEEF4]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Building2 className="w-5 h-5 text-slate-700" aria-hidden="true" />
                  <h2 className="text-lg font-bold text-slate-900 m-0">Organization Tenant</h2>
                </div>
                <Badge variant="info" size="sm">
                  {organization?.default_currency ?? "USD"}
                </Badge>
              </div>

              <p className="text-xs sm:text-sm text-slate-500 m-0">
                Active workspace boundary, currency normalization base, and assigned access tier.
              </p>

              <div className="rounded-xl bg-[#F6F8FB] border border-[#EDF1F7] p-4 sm:p-5 space-y-3">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Organization Name</span>
                  <span className="sm:col-span-2 text-slate-900 font-medium">
                    {organization?.name || "—"}
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Tenant Slug</span>
                  <span className="sm:col-span-2">
                    <code className="text-xs font-mono bg-white border border-slate-200 px-2 py-0.5 rounded text-slate-600">
                      {organization?.slug || "—"}
                    </code>
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Organization ID</span>
                  <span className="sm:col-span-2">
                    <code className="text-xs font-mono bg-white border border-slate-200 px-2 py-0.5 rounded text-slate-600 break-all">
                      {organization?.id || "—"}
                    </code>
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Default Currency</span>
                  <span className="sm:col-span-2 text-slate-900 font-semibold font-mono">
                    {organization?.default_currency || "USD"}
                  </span>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-1 sm:gap-4 items-center text-sm">
                  <span className="font-semibold text-slate-700">Assigned Role</span>
                  <span className="sm:col-span-2">
                    <Badge variant={roleBadgeVariant} size="sm">
                      {role}
                    </Badge>
                  </span>
                </div>
              </div>
            </section>
          )}

          {/* Section 3: Password & Security */}
          {matchesSection("security") && (
            <section
              id="account-section-security"
              aria-label="Password & Security"
              className="space-y-5 pb-8 border-b border-[#EAEEF4]"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <KeyRound className="w-5 h-5 text-slate-700" aria-hidden="true" />
                  <h2 className="text-lg font-bold text-slate-900 m-0">Password &amp; Security</h2>
                </div>
                <Badge variant={hasPassword ? "success" : "secondary"} size="sm">
                  {hasPassword ? "Local Password Enabled" : "SSO Only"}
                </Badge>
              </div>

              <p className="text-xs sm:text-sm text-slate-500 m-0">
                {hasPassword
                  ? "Update your local credential used with email and password sign-in."
                  : "Signed in via SSO? Set a local password so you can also sign in with your email."}
              </p>

              {passwordStatus && (
                <Alert variant={passwordStatus.type === "success" ? "success" : "error"}>
                  {passwordStatus.message}
                </Alert>
              )}

              <form
                onSubmit={handlePasswordSubmit}
                className="rounded-xl bg-[#F6F8FB] border border-[#EDF1F7] p-4 sm:p-5 space-y-4"
              >
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                  {hasPassword && (
                    <Input
                      label="Current Password"
                      type="password"
                      autoComplete="current-password"
                      value={currentPassword}
                      onChange={(e) => setCurrentPassword(e.target.value)}
                      disabled={isSavingPassword}
                      required
                    />
                  )}
                  <Input
                    label="New Password"
                    type="password"
                    autoComplete="new-password"
                    placeholder="Min 12 chars (Aa1!)"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                    disabled={isSavingPassword}
                    required
                  />
                  <Input
                    label="Confirm New Password"
                    type="password"
                    autoComplete="new-password"
                    placeholder="Re-enter new password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    disabled={isSavingPassword}
                    required
                  />
                </div>
                <div className="flex justify-end">
                  <Button type="submit" variant="primary" size="sm" disabled={isSavingPassword}>
                    {isSavingPassword
                      ? "Saving..."
                      : hasPassword
                        ? "Update Password"
                        : "Set Password"}
                  </Button>
                </div>
              </form>
            </section>
          )}

          {/* Section 4: Verified Role & Permission Matrix */}
          {matchesSection("permissions") && (
            <section
              id="account-section-permissions"
              aria-label="Role Permission Matrix"
              className="space-y-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <ShieldCheck className="w-5 h-5 text-blue-600" aria-hidden="true" />
                  <h2 className="text-lg font-bold text-slate-900 m-0">
                    Verified Role &amp; Permission Grants (§4.2)
                  </h2>
                </div>
                <Badge variant="info" size="sm">
                  Assigned: {role}
                </Badge>
              </div>

              <p className="text-xs sm:text-sm text-slate-500 m-0">
                Role-Based Access Control matrix governing multi-tenant boundaries and financial action policies.
              </p>

              <div className="rounded-xl border border-[#EAEEF4] bg-white overflow-hidden">
                <div className="overflow-x-auto">
                  <table className="w-full border-collapse text-left text-sm min-w-[540px]">
                    <thead>
                      <tr className="bg-[#FAFBFD] border-b border-[#EAEEF4] text-xs font-semibold text-slate-500">
                        <th scope="col" className="py-3 px-4">
                          Capability / Resource
                        </th>
                        <th scope="col" className="py-3 px-4">
                          Current Role ({role})
                        </th>
                        <th scope="col" className="py-3 px-4">
                          System Design Policy
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F1F5F9]">
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          Manage Organization Profile &amp; Currency
                        </td>
                        <td className="py-3.5 px-4">
                          {renderPermission(
                            role === "SYSTEM_ADMIN" || role === "OWNER" || role === "ADMIN"
                          )}
                        </td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">
                          Restricted to OWNER / ADMIN / SYSTEM_ADMIN
                        </td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          Manage Users &amp; Role Assignment
                        </td>
                        <td className="py-3.5 px-4">
                          {renderPermission(
                            role === "SYSTEM_ADMIN" || role === "OWNER" || role === "ADMIN"
                          )}
                        </td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">
                          Restricted to OWNER / ADMIN / SYSTEM_ADMIN
                        </td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          Inspect Security Audit Logs (<code>audit_logs</code>)
                        </td>
                        <td className="py-3.5 px-4">
                          {renderPermission(
                            role === "SYSTEM_ADMIN" || role === "OWNER" || role === "ADMIN"
                          )}
                        </td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">
                          Restricted to OWNER / ADMIN / SYSTEM_ADMIN
                        </td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          Upload Billing CSVs &amp; Ingestion Batches
                        </td>
                        <td className="py-3.5 px-4">{renderPermission(role !== "VIEWER")}</td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">
                          SYSTEM_ADMIN &amp; FINOPS_MANAGER
                        </td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          Configure Allocation Rules &amp; Split Targets
                        </td>
                        <td className="py-3.5 px-4">{renderPermission(role !== "VIEWER")}</td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">
                          SYSTEM_ADMIN &amp; FINOPS_MANAGER
                        </td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          Create, Update &amp; Evaluate Monthly Budgets
                        </td>
                        <td className="py-3.5 px-4">{renderPermission(role !== "VIEWER")}</td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">
                          SYSTEM_ADMIN &amp; FINOPS_MANAGER
                        </td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          View Cost Records &amp; High-Level Spend Trends
                        </td>
                        <td className="py-3.5 px-4">{renderPermission(true, "Read-only")}</td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">All Roles</td>
                      </tr>
                      <tr>
                        <td className="py-3.5 px-4 font-medium text-slate-800">
                          View Active Budget Alerts &amp; Insights
                        </td>
                        <td className="py-3.5 px-4">{renderPermission(true, "Read-only")}</td>
                        <td className="py-3.5 px-4 text-slate-500 text-xs">All Roles</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
};
