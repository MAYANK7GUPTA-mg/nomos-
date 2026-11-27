/**
 * Centralized typed HTTP API client with single-flight token refresh coordination.
 * Authoritative specification: docs/system-design.md v2.0.0 (§16, §17.2).
 */

import { ApiError, ApiErrorEnvelope, TokenRefreshResponse } from "../types/auth";

function getEffectiveApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.replace(/\/+$/, "");
  if (configured) {
    // If client connects via 127.0.0.1 and configured URL uses localhost, harmonize to 127.0.0.1
    if (
      typeof window !== "undefined" &&
      window.location?.hostname === "127.0.0.1" &&
      configured.includes("//localhost:")
    ) {
      return configured.replace("//localhost:", "//127.0.0.1:");
    }
    return configured;
  }
  return import.meta.env.DEV ? "/api/v1" : "";
}

export const API_BASE_URL = getEffectiveApiBaseUrl();

// In-memory token storage (tokens are never persisted to localStorage or sessionStorage)
let inMemoryAccessToken: string | null = null;
let inMemoryRefreshToken: string | null = null;

// Auth failure callback listener (e.g. redirect to login)
let onAuthFailureCallback: (() => void) | null = null;

// Single-flight refresh coordination promise to eliminate parallel refresh races
let activeRefreshPromise: Promise<string> | null = null;

export function setAuthTokens(accessToken: string | null, refreshToken: string | null = null): void {
  inMemoryAccessToken = accessToken;
  if (refreshToken !== null) {
    inMemoryRefreshToken = refreshToken;
  }
}

export function clearAuthTokens(): void {
  inMemoryAccessToken = null;
  inMemoryRefreshToken = null;
}

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function getRefreshToken(): string | null {
  return inMemoryRefreshToken;
}

export function setOnAuthFailure(callback: (() => void) | null): void {
  onAuthFailureCallback = callback;
}

/**
 * Executes a single-flight token rotation against POST /api/v1/auth/refresh.
 * Concurrent callers coalesce into the single active promise to prevent family reuse revocation.
 */
export async function refreshAccessToken(): Promise<string> {
  if (activeRefreshPromise) {
    return activeRefreshPromise;
  }

  const currentRefreshToken = inMemoryRefreshToken;
  if (!currentRefreshToken) {
    clearAuthTokens();
    if (onAuthFailureCallback) onAuthFailureCallback();
    throw new ApiError(401, "UNAUTHORIZED", "No active refresh session found.");
  }

  activeRefreshPromise = (async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/auth/refresh`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ refresh_token: currentRefreshToken }),
      });

      if (!response.ok) {
        let errorData: ApiErrorEnvelope | null = null;
        try {
          errorData = (await response.json()) as ApiErrorEnvelope;
        } catch {
          // ignore parsing error
        }
        const message = errorData?.error?.message || "Session refresh failed.";
        const code = errorData?.error?.code || "UNAUTHORIZED";
        throw new ApiError(response.status, code, message);
      }

      const data = (await response.json()) as TokenRefreshResponse;
      setAuthTokens(data.access_token, data.refresh_token);
      return data.access_token;
    } catch (error) {
      clearAuthTokens();
      if (onAuthFailureCallback) {
        onAuthFailureCallback();
      }
      throw error;
    } finally {
      activeRefreshPromise = null;
    }
  })();

  return activeRefreshPromise;
}

/**
 * Standard typed HTTP fetch wrapper with authorization injection and automatic 401 retry.
 */
export async function request<T>(
  endpoint: string,
  options: RequestInit = {},
  isRetry = false
): Promise<T> {
  if (!API_BASE_URL) {
    throw new ApiError(
      0,
      "API_CONFIGURATION_ERROR",
      "The API server address is not configured. Set VITE_API_BASE_URL for this deployment."
    );
  }
  const url = `${API_BASE_URL}${endpoint.startsWith("/") ? endpoint : `/${endpoint}`}`;
  const headers = new Headers(options.headers || {});

  if (!headers.has("Content-Type") && options.body && typeof options.body === "string") {
    headers.set("Content-Type", "application/json");
  }

  if (inMemoryAccessToken && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${inMemoryAccessToken}`);
  }

  let response: Response;
  try {
    response = await fetch(url, { ...options, headers });
  } catch {
    throw new ApiError(
      0,
      "NETWORK_ERROR",
      "Unable to reach the API server. Check that the backend is running and the API address is correct."
    );
  }

  // Handle 401 Unauthorized for authenticated endpoints with single-flight refresh
  const isAuthEndpoint =
    endpoint.includes("/auth/login") ||
    endpoint.includes("/auth/refresh");

  if (response.status === 401 && !isRetry && !isAuthEndpoint && inMemoryRefreshToken) {
    try {
      const newAccessToken = await refreshAccessToken();
      const retryHeaders = new Headers(options.headers || {});
      retryHeaders.set("Authorization", `Bearer ${newAccessToken}`);
      if (!retryHeaders.has("Content-Type") && options.body && typeof options.body === "string") {
        retryHeaders.set("Content-Type", "application/json");
      }
      return await request<T>(endpoint, { ...options, headers: retryHeaders }, true);
    } catch (refreshErr) {
      throw refreshErr;
    }
  }

  if (!response.ok) {
    let errorEnvelope: ApiErrorEnvelope | null = null;
    try {
      errorEnvelope = (await response.json()) as ApiErrorEnvelope;
    } catch {
      // response might not be JSON
    }

    const status = response.status;
    const code = errorEnvelope?.error?.code || (status === 403 ? "FORBIDDEN" : status === 401 ? "UNAUTHORIZED" : "HTTP_ERROR");
    const serverMessage = errorEnvelope?.error?.message;
    const message = serverMessage
      ? errorEnvelope?.error?.code === "DATABASE_ERROR"
        ? `${serverMessage} Check PostgreSQL connectivity and backend logs.`
        : serverMessage
      : status === 500
        ? "The API request failed. Check that FastAPI is running and connected to PostgreSQL."
        : `Request failed with HTTP status ${status}.`;
    const details = errorEnvelope?.error?.details || [];
    const requestId = errorEnvelope?.error?.request_id || response.headers.get("x-request-id") || undefined;

    throw new ApiError(status, code, message, details, requestId);
  }

  if (response.status === 204) {
    return null as T;
  }

  return (await response.json()) as T;
}

export const api = {
  async get<T>(endpoint: string, options?: RequestInit): Promise<{ data: T }> {
    const data = await request<T>(endpoint, { ...options, method: "GET" });
    return { data };
  },
  async post<T>(endpoint: string, body?: unknown, options?: RequestInit): Promise<{ data: T }> {
    const data = await request<T>(endpoint, {
      ...options,
      method: "POST",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    return { data };
  },
  async patch<T>(endpoint: string, body?: unknown, options?: RequestInit): Promise<{ data: T }> {
    const data = await request<T>(endpoint, {
      ...options,
      method: "PATCH",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    return { data };
  },
  async put<T>(endpoint: string, body?: unknown, options?: RequestInit): Promise<{ data: T }> {
    const data = await request<T>(endpoint, {
      ...options,
      method: "PUT",
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
    return { data };
  },
  async delete<T = void>(endpoint: string, options?: RequestInit): Promise<{ data: T }> {
    const data = await request<T>(endpoint, { ...options, method: "DELETE" });
    return { data };
  },
};

