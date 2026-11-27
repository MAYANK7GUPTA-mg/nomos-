/**
 * Authentication and session service functions interacting with backend endpoints.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16 #1–4, #44).
 */

import {
  CurrentUserResponse,
  HealthResponse,
  LoginResponse,
  LogoutResponse,
  SetPasswordResponse,
} from "../types/auth";
import {
  clearAuthTokens,
  getRefreshToken,
  refreshAccessToken,
  request,
  setAuthTokens,
} from "./api";

export async function login(payload: { email: string; password: string }): Promise<LoginResponse> {
  const data = await request<LoginResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify({
      email: payload.email.trim().toLowerCase(),
      password: payload.password,
    }),
  });

  setAuthTokens(data.access_token, data.refresh_token);
  return data;
}

export async function refresh(): Promise<string> {
  return await refreshAccessToken();
}

export async function logout(): Promise<LogoutResponse> {
  const refreshToken = getRefreshToken();
  let result: LogoutResponse = { message: "Logged out successfully." };

  if (refreshToken) {
    try {
      result = await request<LogoutResponse>("/auth/logout", {
        method: "POST",
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      // Even if network fails or backend rejects, client session must be invalidated
    }
  }

  clearAuthTokens();
  return result;
}

export async function getMe(): Promise<CurrentUserResponse> {
  return await request<CurrentUserResponse>("/auth/me", {
    method: "GET",
  });
}

export async function getHealth(): Promise<HealthResponse> {
  return await request<HealthResponse>("/health", {
    method: "GET",
  });
}

export async function setPassword(payload: {
  current_password?: string;
  new_password: string;
}): Promise<SetPasswordResponse> {
  return await request<SetPasswordResponse>("/auth/password", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}
