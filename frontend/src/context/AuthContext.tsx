/**
 * Centralized React Authentication Context and Session Provider.
 * Authoritative specification: docs/system-design.md v2.0.0 (§4.1, §17.2).
 */

import { ReactNode, createContext, useCallback, useContext, useEffect, useState } from "react";
import { setAuthTokens, setOnAuthFailure } from "../services/api";
import * as authService from "../services/auth";
import * as workspaceService from "../services/workspaces";
import { LoginResponse, Organization, User, UserRole, WorkspaceSummary } from "../types/auth";

export interface AuthContextValue {
  user: User | null;
  organization: Organization | null;
  role: UserRole | null;
  workspaces: WorkspaceSummary[];
  needsOnboarding: boolean;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
  login: (email: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  applyAuthSession: (data: LoginResponse) => void;
  switchWorkspace: (organizationId: string) => Promise<void>;
  clearError: () => void;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<User | null>(null);
  const [organization, setOrganization] = useState<Organization | null>(null);
  const [role, setRole] = useState<UserRole | null>(null);
  const [workspaces, setWorkspaces] = useState<WorkspaceSummary[]>([]);
  const [needsOnboarding, setNeedsOnboarding] = useState<boolean>(false);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  const isAuthenticated = !!user && !!role;

  const handleAuthFailure = useCallback(() => {
    setUser(null);
    setOrganization(null);
    setRole(null);
    setWorkspaces([]);
    setNeedsOnboarding(false);
    setError(null);
  }, []);

  useEffect(() => {
    setOnAuthFailure(handleAuthFailure);
    return () => {
      setOnAuthFailure(null);
    };
  }, [handleAuthFailure]);

  const applyAuthSession = useCallback((data: LoginResponse) => {
    setAuthTokens(data.access_token, data.refresh_token);
    setUser(data.user);
    setOrganization(data.organization);
    setRole(data.role);
    setWorkspaces(data.workspaces ?? []);
    setNeedsOnboarding(Boolean(data.needs_onboarding || !data.organization));
  }, []);

  const login = async (email: string, password: string): Promise<void> => {
    setIsLoading(true);
    setError(null);
    try {
      const data = await authService.login({ email, password });
      applyAuthSession(data);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Authentication failed.";
      setError(message);
      throw err;
    } finally {
      setIsLoading(false);
    }
  };

  const logout = async (): Promise<void> => {
    setIsLoading(true);
    try {
      await authService.logout();
    } finally {
      setUser(null);
      setOrganization(null);
      setRole(null);
      setWorkspaces([]);
      setNeedsOnboarding(false);
      setError(null);
      setIsLoading(false);
    }
  };

  const refreshProfile = async (): Promise<void> => {
    try {
      const profile = await authService.getMe();
      setUser(profile.user);
      setOrganization(profile.organization);
      setRole(profile.role);
      setWorkspaces(profile.workspaces ?? []);
      setNeedsOnboarding(Boolean(profile.needs_onboarding || !profile.organization || profile.role === "ONBOARDING"));
    } catch {
      handleAuthFailure();
    }
  };

  const switchWorkspace = async (organizationId: string): Promise<void> => {
    setIsLoading(true);
    try {
      const data = await workspaceService.switchWorkspace(organizationId);
      applyAuthSession(data);
    } finally {
      setIsLoading(false);
    }
  };

  const clearError = () => {
    setError(null);
  };

  const value: AuthContextValue = {
    user,
    organization,
    role,
    workspaces,
    needsOnboarding,
    isAuthenticated,
    isLoading,
    error,
    login,
    logout,
    refreshProfile,
    applyAuthSession,
    switchWorkspace,
    clearError,
  };

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error("useAuth must be used within an AuthProvider");
  }
  return context;
}
