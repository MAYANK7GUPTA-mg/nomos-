/**
 * Workspace Settings, Member Management, and Organization Invitations page.
 */

import { FormEvent, useCallback, useEffect, useState } from "react";
import {
  Building2,
  Copy,
  MailPlus,
  Settings,
  Shield,
  Trash2,
  User,
  Users,
} from "lucide-react";
import { useAuth } from "../context/AuthContext";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  Input,
  PageHeader,
  Select,
  useToast,
} from "../design-system";
import * as workspaceService from "../services/workspaces";
import { WorkspaceInvitation, WorkspaceMember } from "../types/auth";

export const WorkspaceSettingsPage = () => {
  const { organization, role, user, refreshProfile } = useAuth();
  const { toast } = useToast();

  const isOrgAdmin = role === "OWNER" || role === "ADMIN" || role === "SYSTEM_ADMIN";
  const isOrganizationWorkspace = organization?.workspace_type !== "INDIVIDUAL";

  const [wsName, setWsName] = useState(organization?.name ?? "");
  const [wsDescription, setWsDescription] = useState(organization?.description ?? "");
  const [wsCurrency, setWsCurrency] = useState(organization?.default_currency ?? "USD");
  const [savingSettings, setSavingSettings] = useState(false);

  const [members, setMembers] = useState<WorkspaceMember[]>([]);
  const [invitations, setInvitations] = useState<WorkspaceInvitation[]>([]);
  const [loadingData, setLoadingData] = useState(true);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteRole, setInviteRole] = useState("VIEWER");
  const [sendingInvite, setSendingInvite] = useState(false);
  const [latestToken, setLatestToken] = useState<string | null>(null);

  useEffect(() => {
    setWsName(organization?.name ?? "");
    setWsDescription(organization?.description ?? "");
    setWsCurrency(organization?.default_currency ?? "USD");
  }, [organization]);

  const loadWorkspaceData = useCallback(async () => {
    setLoadingData(true);
    try {
      const memberList = await workspaceService.listMembers();
      setMembers(memberList);
      if (isOrgAdmin && isOrganizationWorkspace) {
        const inviteList = await workspaceService.listInvitations();
        setInvitations(inviteList);
      } else {
        setInvitations([]);
      }
    } catch (err) {
      toast({
        title: "Failed to Load Workspace Data",
        message: err instanceof Error ? err.message : "Could not load members.",
        variant: "error",
      });
    } finally {
      setLoadingData(false);
    }
  }, [isOrgAdmin, isOrganizationWorkspace, toast]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData, organization?.id]);

  const handleSaveSettings = async (e: FormEvent) => {
    e.preventDefault();
    setSavingSettings(true);
    try {
      await workspaceService.updateWorkspace({
        name: wsName.trim(),
        description: wsDescription.trim(),
        default_currency: wsCurrency,
      });
      await refreshProfile();
      toast({
        title: "Workspace Updated",
        message: "Workspace settings have been saved.",
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Update Failed",
        message: err instanceof Error ? err.message : "Unable to update workspace settings.",
        variant: "error",
      });
    } finally {
      setSavingSettings(false);
    }
  };

  const handleRoleChange = async (memberId: string, newRole: string) => {
    try {
      await workspaceService.updateMemberRole(memberId, newRole);
      await loadWorkspaceData();
      toast({
        title: "Role Updated",
        message: `Member role updated to ${newRole}.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Role Update Failed",
        message: err instanceof Error ? err.message : "Could not update member role.",
        variant: "error",
      });
    }
  };

  const handleRemoveMember = async (memberId: string, email: string) => {
    try {
      await workspaceService.removeMember(memberId);
      await loadWorkspaceData();
      toast({
        title: "Member Removed",
        message: `${email} has been removed from this workspace.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Remove Failed",
        message: err instanceof Error ? err.message : "Could not remove member.",
        variant: "error",
      });
    }
  };

  const handleSendInvite = async (e: FormEvent) => {
    e.preventDefault();
    setSendingInvite(true);
    setLatestToken(null);
    try {
      const created = await workspaceService.createInvitation({
        email: inviteEmail.trim().toLowerCase(),
        role: inviteRole,
      });
      setInviteEmail("");
      setLatestToken(created.invite_token ?? null);
      await loadWorkspaceData();
      toast({
        title: "Invitation Created",
        message: `Invitation issued for ${created.email}. Share the single-use token securely.`,
        variant: "success",
      });
    } catch (err) {
      toast({
        title: "Invitation Failed",
        message: err instanceof Error ? err.message : "Could not create invitation.",
        variant: "error",
      });
    } finally {
      setSendingInvite(false);
    }
  };

  const handleRevokeInvite = async (invitationId: string) => {
    try {
      await workspaceService.revokeInvitation(invitationId);
      await loadWorkspaceData();
      toast({
        title: "Invitation Revoked",
        message: "The pending invitation has been revoked.",
        variant: "info",
      });
    } catch (err) {
      toast({
        title: "Revoke Failed",
        message: err instanceof Error ? err.message : "Could not revoke invitation.",
        variant: "error",
      });
    }
  };

  return (
    <div className="ds-page max-w-6xl mx-auto space-y-6">
      <PageHeader
        title="Workspace Settings & Access"
        subtitle="Manage workspace configuration, member roles, and organization invitations."
      />

      {/* General Settings */}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div className="flex items-center gap-2">
              {isOrganizationWorkspace ? (
                <Building2 className="w-5 h-5 text-blue-600" />
              ) : (
                <User className="w-5 h-5 text-emerald-700" />
              )}
              <CardTitle>General Workspace Settings</CardTitle>
            </div>
            <div className="flex items-center gap-2">
              <Badge variant={isOrganizationWorkspace ? "info" : "success"}>
                {isOrganizationWorkspace ? "ORGANIZATION" : "INDIVIDUAL"}
              </Badge>
              <Badge variant="neutral">Role: {role}</Badge>
            </div>
          </div>
          <CardDescription>
            {isOrgAdmin
              ? "Configure workspace name, description, and reporting currency."
              : "View workspace settings (editing requires OWNER or ADMIN role)."}
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSaveSettings} className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <Input
              label="Workspace Name"
              value={wsName}
              onChange={(e) => setWsName(e.target.value)}
              disabled={!isOrgAdmin || savingSettings}
              required
            />
            <Input
              label="Description"
              value={wsDescription}
              onChange={(e) => setWsDescription(e.target.value)}
              placeholder="Optional workspace summary"
              disabled={!isOrgAdmin || savingSettings}
            />
            <Select
              label="Reporting Currency"
              value={wsCurrency}
              onChange={(e) => setWsCurrency(e.target.value)}
              disabled={!isOrgAdmin || savingSettings}
              options={[
                { value: "USD", label: "USD ($)" },
                { value: "INR", label: "INR (₹)" },
                { value: "EUR", label: "EUR (€)" },
                { value: "GBP", label: "GBP (£)" },
              ]}
            />
            {isOrgAdmin && (
              <div className="md:col-span-3 flex justify-end">
                <Button type="submit" variant="primary" size="sm" disabled={savingSettings}>
                  <Settings className="w-4 h-4 mr-1.5" />
                  {savingSettings ? "Saving..." : "Save Settings"}
                </Button>
              </div>
            )}
          </form>
        </CardContent>
      </Card>

      {/* Members Table */}
      <Card>
        <CardHeader>
          <div className="flex items-center gap-2">
            <Users className="w-5 h-5 text-blue-600" />
            <CardTitle>Workspace Members</CardTitle>
          </div>
          <CardDescription>
            Active members and RBAC permissions scoped to {organization?.name}.
          </CardDescription>
        </CardHeader>
        <CardContent style={{ padding: 0 }}>
          {loadingData ? (
            <div className="p-6 text-sm text-slate-500">Loading workspace members...</div>
          ) : (
            <div className="overflow-x-auto">
              <table className="ds-table min-w-[600px] w-full text-left text-sm border-collapse">
                <thead>
                  <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                    <th className="py-3 px-5">Member</th>
                    <th className="py-3 px-5">Email</th>
                    <th className="py-3 px-5">Role</th>
                    {isOrgAdmin && isOrganizationWorkspace && (
                      <th className="py-3 px-5 text-right">Actions</th>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {members.map((m) => {
                    const isSelf = m.user_id === user?.id;
                    return (
                      <tr key={m.id} className="border-b border-slate-100">
                        <td className="py-3 px-5 font-semibold text-slate-900">
                          {m.full_name} {isSelf && <span className="text-xs text-slate-400">(You)</span>}
                        </td>
                        <td className="py-3 px-5 text-slate-600">{m.email}</td>
                        <td className="py-3 px-5">
                          {isOrgAdmin && isOrganizationWorkspace && !isSelf ? (
                            <select
                              aria-label={`Role for ${m.email}`}
                              value={m.role}
                              onChange={(e) => handleRoleChange(m.id, e.target.value)}
                              className="border border-slate-200 rounded-md px-2.5 py-1 text-xs font-medium bg-white"
                            >
                              <option value="OWNER">OWNER</option>
                              <option value="ADMIN">ADMIN</option>
                              <option value="FINOPS_MANAGER">FINOPS_MANAGER</option>
                              <option value="VIEWER">VIEWER</option>
                            </select>
                          ) : (
                            <Badge variant="info">{m.role}</Badge>
                          )}
                        </td>
                        {isOrgAdmin && isOrganizationWorkspace && (
                          <td className="py-3 px-5 text-right">
                            {!isSelf && (
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => handleRemoveMember(m.id, m.email)}
                              >
                                <Trash2 className="w-3.5 h-3.5 mr-1" />
                                Remove
                              </Button>
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Invitations (Organization Workspaces + OWNER/ADMIN only) */}
      {isOrganizationWorkspace && isOrgAdmin && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <MailPlus className="w-5 h-5 text-blue-600" />
              <CardTitle>Invite Members</CardTitle>
            </div>
            <CardDescription>
              Issue single-use, 7-day expiring invitations matched by email address.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-5">
            <form onSubmit={handleSendInvite} className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
              <Input
                label="Invitee E-mail"
                type="email"
                value={inviteEmail}
                onChange={(e) => setInviteEmail(e.target.value)}
                placeholder="colleague@company.com"
                disabled={sendingInvite}
                required
              />
              <Select
                label="Assigned Role"
                value={inviteRole}
                onChange={(e) => setInviteRole(e.target.value)}
                disabled={sendingInvite}
                options={[
                  { value: "ADMIN", label: "ADMIN" },
                  { value: "FINOPS_MANAGER", label: "FINOPS_MANAGER" },
                  { value: "VIEWER", label: "VIEWER" },
                ]}
              />
              <Button type="submit" variant="primary" disabled={sendingInvite}>
                <Shield className="w-4 h-4 mr-1.5" />
                {sendingInvite ? "Sending..." : "Create Invitation"}
              </Button>
            </form>

            {latestToken && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-bold text-emerald-900">
                    Single-Use Invitation Token (copy now — shown once)
                  </p>
                  <code className="block mt-1 text-xs text-emerald-800 break-all">{latestToken}</code>
                </div>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => {
                    void navigator.clipboard?.writeText(latestToken);
                    toast({ title: "Copied", message: "Invitation token copied.", variant: "success" });
                  }}
                >
                  <Copy className="w-3.5 h-3.5 mr-1" />
                  Copy
                </Button>
              </div>
            )}

            {invitations.length > 0 && (
              <div className="overflow-x-auto border border-slate-200 rounded-lg">
                <table className="ds-table min-w-[540px] w-full text-left text-xs border-collapse">
                  <thead>
                    <tr className="bg-slate-50 border-b border-slate-200 text-slate-600">
                      <th className="py-2.5 px-4">Email</th>
                      <th className="py-2.5 px-4">Role</th>
                      <th className="py-2.5 px-4">Status</th>
                      <th className="py-2.5 px-4">Expires</th>
                      <th className="py-2.5 px-4 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invitations.map((inv) => (
                      <tr key={inv.id} className="border-b border-slate-100">
                        <td className="py-2.5 px-4 font-medium text-slate-800">{inv.email}</td>
                        <td className="py-2.5 px-4">{inv.role}</td>
                        <td className="py-2.5 px-4">
                          <Badge
                            variant={
                              inv.status === "ACCEPTED"
                                ? "success"
                                : inv.status === "PENDING"
                                  ? "info"
                                  : "neutral"
                            }
                          >
                            {inv.status}
                          </Badge>
                        </td>
                        <td className="py-2.5 px-4 text-slate-500">
                          {new Date(inv.expires_at).toLocaleDateString()}
                        </td>
                        <td className="py-2.5 px-4 text-right">
                          {inv.status === "PENDING" && (
                            <Button
                              size="sm"
                              variant="outline"
                              onClick={() => handleRevokeInvite(inv.id)}
                            >
                              Revoke
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>
      )}
    </div>
  );
};
