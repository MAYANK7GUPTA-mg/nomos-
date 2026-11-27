/**
 * TypeScript domain types for authentication, identity, and organization tenancy.
 * Authoritative specification: docs/system-design.md v2.0.0 (§4.1, §16, §17.2).
 */

export type UserRole =
  | "OWNER"
  | "ADMIN"
  | "SYSTEM_ADMIN"
  | "FINOPS_MANAGER"
  | "VIEWER"
  | "ONBOARDING";

export type WorkspaceType = "INDIVIDUAL" | "ORGANIZATION";

export const USER_ROLES: { [K in UserRole]: K } = {
  OWNER: "OWNER",
  ADMIN: "ADMIN",
  SYSTEM_ADMIN: "SYSTEM_ADMIN",
  FINOPS_MANAGER: "FINOPS_MANAGER",
  VIEWER: "VIEWER",
  ONBOARDING: "ONBOARDING",
};

export interface User {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  has_password?: boolean;
  oauth_provider?: string | null;
}

export interface SetPasswordResponse {
  message: string;
  has_password: boolean;
}

export interface Organization {
  id: string;
  name: string;
  slug: string;
  default_currency: string;
  workspace_type?: WorkspaceType;
  description?: string | null;
}

export interface WorkspaceSummary {
  organization: Organization;
  role: UserRole;
  is_active: boolean;
}

export interface WorkspaceMember {
  id: string;
  user_id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  created_at: string;
}

export interface WorkspaceInvitation {
  id: string;
  organization_id: string;
  email: string;
  role: UserRole;
  status: string;
  expires_at: string;
  created_at: string;
  invite_token?: string | null;
}

export interface PendingInvitation {
  id: string;
  organization_id: string;
  organization_name: string;
  organization_slug: string;
  email: string;
  role: UserRole;
  expires_at: string;
  created_at: string;
}

export interface LoginResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
  organization: Organization | null;
  role: UserRole;
  needs_onboarding?: boolean;
  workspaces?: WorkspaceSummary[];
}

export interface TokenRefreshResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface LogoutResponse {
  message: string;
}

export interface CurrentUserResponse {
  user: User;
  organization: Organization | null;
  role: UserRole;
  needs_onboarding?: boolean;
  workspaces?: WorkspaceSummary[];
}

export interface HealthResponse {
  status: string;
  database: string;
}

export interface ApiErrorDetail {
  field?: string | null;
  issue: string;
}

export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    request_id?: string;
    timestamp?: string;
  };
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ApiErrorDetail[];
  readonly requestId?: string;

  constructor(status: number, code: string, message: string, details: ApiErrorDetail[] = [], requestId?: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
    this.requestId = requestId;
  }
}
