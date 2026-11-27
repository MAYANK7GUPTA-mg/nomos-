/**
 * Workspace, membership, and invitation API service functions.
 */

import {
  LoginResponse,
  Organization,
  PendingInvitation,
  WorkspaceInvitation,
  WorkspaceMember,
  WorkspaceSummary,
} from "../types/auth";
import { request, setAuthTokens } from "./api";

export async function listWorkspaces(): Promise<WorkspaceSummary[]> {
  return await request<WorkspaceSummary[]>("/workspaces", { method: "GET" });
}

export async function createPersonalWorkspace(payload?: {
  name?: string;
  default_currency?: string;
}): Promise<LoginResponse> {
  const data = await request<LoginResponse>("/workspaces/personal", {
    method: "POST",
    body: JSON.stringify(payload ?? {}),
  });
  setAuthTokens(data.access_token, data.refresh_token);
  return data;
}

export async function createOrganizationWorkspace(payload: {
  name: string;
  description?: string;
  default_currency?: string;
}): Promise<LoginResponse> {
  const data = await request<LoginResponse>("/workspaces/organization", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setAuthTokens(data.access_token, data.refresh_token);
  return data;
}

export async function switchWorkspace(organizationId: string): Promise<LoginResponse> {
  const data = await request<LoginResponse>("/workspaces/switch", {
    method: "POST",
    body: JSON.stringify({ organization_id: organizationId }),
  });
  setAuthTokens(data.access_token, data.refresh_token);
  return data;
}

export async function updateWorkspace(payload: {
  name?: string;
  description?: string;
  default_currency?: string;
}): Promise<Organization> {
  return await request<Organization>("/organization", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });
}

export async function listMembers(): Promise<WorkspaceMember[]> {
  return await request<WorkspaceMember[]>("/workspaces/members", { method: "GET" });
}

export async function updateMemberRole(memberId: string, role: string): Promise<WorkspaceMember> {
  return await request<WorkspaceMember>(`/workspaces/members/${memberId}/role`, {
    method: "PATCH",
    body: JSON.stringify({ role }),
  });
}

export async function removeMember(memberId: string): Promise<void> {
  await request<void>(`/workspaces/members/${memberId}`, { method: "DELETE" });
}

export async function listInvitations(): Promise<WorkspaceInvitation[]> {
  return await request<WorkspaceInvitation[]>("/workspaces/invitations", { method: "GET" });
}

export async function createInvitation(payload: {
  email: string;
  role: string;
  expires_in_days?: number;
}): Promise<WorkspaceInvitation> {
  return await request<WorkspaceInvitation>("/workspaces/invitations", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export async function revokeInvitation(invitationId: string): Promise<void> {
  await request<void>(`/workspaces/invitations/${invitationId}`, { method: "DELETE" });
}

export async function listPendingInvitations(): Promise<PendingInvitation[]> {
  return await request<PendingInvitation[]>("/workspaces/invitations/pending", {
    method: "GET",
  });
}

export async function acceptInvitation(payload: {
  token?: string;
  invitation_id?: string;
}): Promise<LoginResponse> {
  const data = await request<LoginResponse>("/workspaces/invitations/accept", {
    method: "POST",
    body: JSON.stringify(payload),
  });
  setAuthTokens(data.access_token, data.refresh_token);
  return data;
}
