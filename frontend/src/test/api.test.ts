/**
 * Unit tests for API client and single-flight token refresh coordination.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  clearAuthTokens,
  getAccessToken,
  getRefreshToken,
  request,
  setAuthTokens,
  setOnAuthFailure,
} from "../services/api";
import { ApiError } from "../types/auth";

describe("API Client & Single-Flight Refresh", () => {
  beforeEach(() => {
    clearAuthTokens();
    setOnAuthFailure(null);
    vi.restoreAllMocks();
  });

  afterEach(() => {
    clearAuthTokens();
    vi.restoreAllMocks();
  });

  it("attaches Authorization header when in-memory access token is present", async () => {
    setAuthTokens("test-access-token", "test-refresh-token");

    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ status: "ok" }),
      headers: new Headers(),
    });
    vi.stubGlobal("fetch", fetchMock);

    const result = await request<{ status: string }>("/test-endpoint");
    expect(result).toEqual({ status: "ok" });
    expect(fetchMock).toHaveBeenCalledTimes(1);

    const calledHeaders = fetchMock.mock.calls[0][1].headers as Headers;
    expect(calledHeaders.get("Authorization")).toBe("Bearer test-access-token");
  });

  it("throws typed ApiError when server returns error envelope", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 403,
      json: async () => ({
        error: {
          code: "FORBIDDEN",
          message: "Insufficient permissions for this resource.",
          details: [],
          request_id: "req-123",
        },
      }),
      headers: new Headers({ "x-request-id": "req-123" }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await expect(request("/admin-endpoint")).rejects.toThrowError(ApiError);
    try {
      await request("/admin-endpoint");
    } catch (err) {
      const apiErr = err as ApiError;
      expect(apiErr.status).toBe(403);
      expect(apiErr.code).toBe("FORBIDDEN");
      expect(apiErr.message).toBe("Insufficient permissions for this resource.");
      expect(apiErr.requestId).toBe("req-123");
    }
  });

  it("handles network failures and wraps in ApiError with code NETWORK_ERROR", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("Failed to fetch")));

    await expect(request("/any-endpoint")).rejects.toThrowError(ApiError);
    try {
      await request("/any-endpoint");
    } catch (err) {
      const apiErr = err as ApiError;
      expect(apiErr.status).toBe(0);
      expect(apiErr.code).toBe("NETWORK_ERROR");
      expect(apiErr.message).toMatch(/Unable to reach the API server/i);
    }
  });

  it("shows an actionable message for an unstructured API 500 response", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({
      ok: false,
      status: 500,
      json: async () => { throw new Error("not json"); },
      headers: new Headers(),
    }));

    await expect(request("/auth/login")).rejects.toMatchObject({
      status: 500,
      message: "The API request failed. Check that FastAPI is running and connected to PostgreSQL.",
    });
  });

  it("coordinates simultaneous 401s into a single-flight refresh call", async () => {
    setAuthTokens("stale-access-token", "valid-refresh-token");

    let refreshCallCount = 0;

    const fetchMock = vi.fn().mockImplementation((url: string, init?: RequestInit) => {
      if (url.includes("/auth/refresh")) {
        refreshCallCount++;
        return Promise.resolve({
          ok: true,
          status: 200,
          json: async () => ({
            access_token: "rotated-access-token",
            refresh_token: "rotated-refresh-token",
            token_type: "bearer",
            expires_in: 1800,
          }),
          headers: new Headers(),
        });
      }

      // Initial request with stale token fails with 401; retry with rotated token succeeds
      const headers = new Headers(init?.headers);
      const authHeader = headers.get("Authorization");
      if (authHeader === "Bearer stale-access-token") {
        return Promise.resolve({
          ok: false,
          status: 401,
          json: async () => ({
            error: { code: "UNAUTHORIZED", message: "Access token has expired." },
          }),
          headers: new Headers(),
        });
      }

      return Promise.resolve({
        ok: true,
        status: 200,
        json: async () => ({ data: "success" }),
        headers: new Headers(),
      });
    });

    vi.stubGlobal("fetch", fetchMock);

    // Launch two simultaneous API requests with stale token
    const [res1, res2] = await Promise.all([
      request<{ data: string }>("/data-a"),
      request<{ data: string }>("/data-b"),
    ]);

    expect(res1).toEqual({ data: "success" });
    expect(res2).toEqual({ data: "success" });

    // CRITICAL: Must execute /auth/refresh EXACTLY ONCE to avoid reuse detection race!
    expect(refreshCallCount).toBe(1);
    expect(getAccessToken()).toBe("rotated-access-token");
    expect(getRefreshToken()).toBe("rotated-refresh-token");
  });

  it("clears tokens and notifies auth failure callback when refresh fails", async () => {
    setAuthTokens("stale-access-token", "expired-refresh-token");

    const failureSpy = vi.fn();
    setOnAuthFailure(failureSpy);

    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/auth/refresh")) {
        return Promise.resolve({
          ok: false,
          status: 401,
          json: async () => ({
            error: { code: "UNAUTHORIZED", message: "Invalid or expired refresh token." },
          }),
          headers: new Headers(),
        });
      }
      return Promise.resolve({
        ok: false,
        status: 401,
        json: async () => ({
          error: { code: "UNAUTHORIZED", message: "Token expired." },
        }),
        headers: new Headers(),
      });
    });

    vi.stubGlobal("fetch", fetchMock);

    await expect(request("/protected")).rejects.toThrow();
    expect(getAccessToken()).toBeNull();
    expect(getRefreshToken()).toBeNull();
    expect(failureSpy).toHaveBeenCalledTimes(1);
  });
});
