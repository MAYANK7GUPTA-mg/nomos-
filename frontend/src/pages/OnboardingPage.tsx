/**
 * First-time & multi-workspace Onboarding page for NOMOS.
 * Supports:
 * - Option A: Create a Personal Workspace (INDIVIDUAL, OWNER)
 * - Option B: Create an Organization Workspace (ORGANIZATION, OWNER)
 * - Option C: Join an Organization via pending or token invitation
 */

import { FormEvent, useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  ArrowLeft,
  Building2,
  CheckCircle2,
  LogOut,
  MailCheck,
  Sparkles,
  User,
} from "lucide-react";
import { NomosLogo } from "../components/NomosLogo";
import { useAuth } from "../context/AuthContext";
import { Badge, Button, Card, CardContent, CardDescription, CardHeader, CardTitle, Input, Select, useToast } from "../design-system";
import * as workspaceService from "../services/workspaces";
import { PendingInvitation } from "../types/auth";

export const OnboardingPage = () => {
  const { user, workspaces, needsOnboarding, applyAuthSession, logout } = useAuth();
  const { toast } = useToast();
  const navigate = useNavigate();

  const [pendingInvites, setPendingInvites] = useState<PendingInvitation[]>([]);
  const [loadingInvites, setLoadingInvites] = useState(true);
  const [isSubmitting, setIsSubmitting] = useState(false);

  // Option A: Personal workspace
  const [personalName, setPersonalName] = useState(
    user?.full_name ? `${user.full_name}'s Workspace` : "Personal Workspace"
  );
  const [personalCurrency, setPersonalCurrency] = useState("USD");

  // Option B: Organization workspace
  const [orgName, setOrgName] = useState("");
  const [orgDescription, setOrgDescription] = useState("");
  const [orgCurrency, setOrgCurrency] = useState("USD");

  // Option C: Manual token
  const [inviteToken, setInviteToken] = useState("");

  useEffect(() => {
    let active = true;
    workspaceService
      .listPendingInvitations()
      .then((items) => {
        if (active) setPendingInvites(items);
      })
      .catch(() => {
        // Ignore non-critical invite fetch errors
      })
      .finally(() => {
        if (active) setLoadingInvites(false);
      });
    return () => {
      active = false;
    };
  }, []);

  const hasPersonalWorkspace = workspaces.some(
    (w) => w.organization.workspace_type === "INDIVIDUAL"
  );

  const handleCreatePersonal = async (e: FormEvent) => {
    e.preventDefault();
    setIsSubmitting(true);
    try {
      const session = await workspaceService.createPersonalWorkspace({
        name: personalName.trim() || undefined,
        default_currency: personalCurrency,
      });
      applyAuthSession(session);
      toast({
        title: "Personal Workspace Ready",
        message: "Your private FinOps workspace has been created.",
        variant: "success",
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      toast({
        title: "Unable to Create Workspace",
        message: err instanceof Error ? err.message : "Failed to create personal workspace.",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleCreateOrganization = async (e: FormEvent) => {
    e.preventDefault();
    if (orgName.trim().length < 2) {
      toast({
        title: "Organization Name Required",
        message: "Please enter an organization name (at least 2 characters).",
        variant: "warning",
      });
      return;
    }
    setIsSubmitting(true);
    try {
      const session = await workspaceService.createOrganizationWorkspace({
        name: orgName.trim(),
        description: orgDescription.trim() || undefined,
        default_currency: orgCurrency,
      });
      applyAuthSession(session);
      toast({
        title: "Organization Created",
        message: `${session.organization?.name} is ready. You are the workspace OWNER.`,
        variant: "success",
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      toast({
        title: "Unable to Create Organization",
        message: err instanceof Error ? err.message : "Failed to create organization.",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleAcceptInvite = async (payload: { token?: string; invitation_id?: string }) => {
    setIsSubmitting(true);
    try {
      const session = await workspaceService.acceptInvitation(payload);
      applyAuthSession(session);
      toast({
        title: "Invitation Accepted",
        message: `Joined ${session.organization?.name} as ${session.role}.`,
        variant: "success",
      });
      navigate("/dashboard", { replace: true });
    } catch (err) {
      toast({
        title: "Invitation Error",
        message: err instanceof Error ? err.message : "Could not accept invitation.",
        variant: "error",
      });
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-[#F7F9F8] px-4 sm:px-8 py-8">
      <div className="max-w-6xl mx-auto space-y-8">
        {/* Top Bar */}
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-5">
          <div className="flex items-center">
            <NomosLogo showSubtitle className="w-[148px]" />
          </div>

          <div className="flex items-center gap-3 flex-wrap">
            {!needsOnboarding && workspaces.length > 0 && (
              <Button
                variant="outline"
                size="sm"
                onClick={() => navigate("/dashboard")}
                disabled={isSubmitting}
              >
                <ArrowLeft className="w-4 h-4 mr-1.5" />
                Back to Workspace
              </Button>
            )}
            <span className="text-xs text-slate-600">
              Signed in as <strong>{user?.email}</strong>
            </span>
            <Button variant="outline" size="sm" onClick={handleLogout} disabled={isSubmitting}>
              <LogOut className="w-4 h-4 mr-1.5" />
              Sign out
            </Button>
          </div>
        </header>

        {/* Hero Heading */}
        <div className="text-center max-w-2xl mx-auto space-y-2">
          <Badge variant="info">Workspace Setup</Badge>
          <h1 className="text-3xl font-bold text-slate-900 tracking-tight">
            Choose how you want to use NOMOS
          </h1>
          <p className="text-sm text-slate-600">
            Start with a private personal workspace, create a shared organization for your team, or
            accept an existing organization invitation.
          </p>
        </div>

        {/* Three Options Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          {/* Option A: Personal Workspace */}
          <Card className="flex flex-col justify-between border-slate-200">
            <CardHeader>
              <div className="w-10 h-10 rounded-xl bg-emerald-50 text-[#1B4332] flex items-center justify-center mb-2">
                <User className="w-5 h-5" />
              </div>
              <CardTitle>Personal Workspace</CardTitle>
              <CardDescription>
                Private cloud cost tracking, budgets, projects, and anomaly intelligence for
                individual use.
              </CardDescription>
            </CardHeader>
            <CardContent>
              {hasPersonalWorkspace ? (
                <div className="rounded-lg bg-slate-50 border border-slate-200 p-4 text-xs text-slate-600 space-y-2">
                  <div className="flex items-center gap-2 font-semibold text-slate-800">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>Personal Workspace Already Active</span>
                  </div>
                  <p>
                    You already own a Personal Workspace. Switch to it anytime from the topbar
                    workspace selector.
                  </p>
                </div>
              ) : (
                <form onSubmit={handleCreatePersonal} className="space-y-4">
                  <Input
                    label="Workspace Name"
                    value={personalName}
                    onChange={(e) => setPersonalName(e.target.value)}
                    placeholder="Personal Workspace"
                    disabled={isSubmitting}
                    required
                  />
                  <Select
                    label="Default Currency"
                    value={personalCurrency}
                    onChange={(e) => setPersonalCurrency(e.target.value)}
                    disabled={isSubmitting}
                    options={[
                      { value: "USD", label: "USD ($)" },
                      { value: "INR", label: "INR (₹)" },
                      { value: "EUR", label: "EUR (€)" },
                      { value: "GBP", label: "GBP (£)" },
                    ]}
                  />
                  <Button
                    type="submit"
                    variant="primary"
                    className="w-full"
                    disabled={isSubmitting}
                  >
                    <Sparkles className="w-4 h-4 mr-1.5" />
                    Create Personal Workspace
                  </Button>
                </form>
              )}
            </CardContent>
          </Card>

          {/* Option B: Create Organization */}
          <Card className="flex flex-col justify-between border-slate-200">
            <CardHeader>
              <div className="w-10 h-10 rounded-xl bg-blue-50 text-blue-700 flex items-center justify-center mb-2">
                <Building2 className="w-5 h-5" />
              </div>
              <CardTitle>Create an Organization</CardTitle>
              <CardDescription>
                Multi-member FinOps governance with role-based access, team cost allocation, and
                invitations.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleCreateOrganization} className="space-y-4">
                <Input
                  label="Organization Name"
                  value={orgName}
                  onChange={(e) => setOrgName(e.target.value)}
                  placeholder="Acme Cloud FinOps"
                  disabled={isSubmitting}
                  required
                />
                <Input
                  label="Description (Optional)"
                  value={orgDescription}
                  onChange={(e) => setOrgDescription(e.target.value)}
                  placeholder="Production AWS & Azure cost governance"
                  disabled={isSubmitting}
                />
                <Select
                  label="Default Currency"
                  value={orgCurrency}
                  onChange={(e) => setOrgCurrency(e.target.value)}
                  disabled={isSubmitting}
                  options={[
                    { value: "USD", label: "USD ($)" },
                    { value: "INR", label: "INR (₹)" },
                    { value: "EUR", label: "EUR (€)" },
                    { value: "GBP", label: "GBP (£)" },
                  ]}
                />
                <Button
                  type="submit"
                  variant="primary"
                  className="w-full"
                  disabled={isSubmitting}
                >
                  Create Organization
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Option C: Join Organization */}
          <Card className="flex flex-col justify-between border-slate-200">
            <CardHeader>
              <div className="w-10 h-10 rounded-xl bg-amber-50 text-amber-700 flex items-center justify-center mb-2">
                <MailCheck className="w-5 h-5" />
              </div>
              <CardTitle>Join an Organization</CardTitle>
              <CardDescription>
                Accept a pending invitation sent to <strong>{user?.email}</strong> or paste an
                invitation token.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              {loadingInvites ? (
                <p className="text-xs text-slate-500">Checking pending invitations...</p>
              ) : pendingInvites.length > 0 ? (
                <div className="space-y-2.5">
                  {pendingInvites.map((inv) => (
                    <div
                      key={inv.id}
                      className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 flex items-center justify-between gap-2"
                    >
                      <div className="min-w-0">
                        <p className="text-xs font-bold text-slate-900 truncate">
                          {inv.organization_name}
                        </p>
                        <p className="text-[11px] text-slate-600">
                          Role: <strong>{inv.role}</strong>
                        </p>
                      </div>
                      <Button
                        size="sm"
                        variant="primary"
                        onClick={() => handleAcceptInvite({ invitation_id: inv.id })}
                        disabled={isSubmitting}
                      >
                        Accept
                      </Button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-xs text-slate-500 rounded-lg bg-slate-50 border border-slate-200 p-3">
                  No pending invitations found for your email yet.
                </p>
              )}

              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  if (inviteToken.trim().length < 16) {
                    toast({
                      title: "Invalid Token",
                      message: "Please paste a valid invitation token.",
                      variant: "warning",
                    });
                    return;
                  }
                  void handleAcceptInvite({ token: inviteToken.trim() });
                }}
                className="space-y-3 pt-2 border-t border-slate-100"
              >
                <Input
                  label="Invitation Token"
                  value={inviteToken}
                  onChange={(e) => setInviteToken(e.target.value)}
                  placeholder="Paste invitation token"
                  disabled={isSubmitting}
                />
                <Button
                  type="submit"
                  variant="outline"
                  className="w-full"
                  disabled={isSubmitting || !inviteToken.trim()}
                >
                  Join with Token
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
};
