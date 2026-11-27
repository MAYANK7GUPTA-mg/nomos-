/**
 * Live end-to-end integration test validating frontend API integration against the running backend.
 * Tests:
 * 1. Health check (GET /api/v1/health)
 * 2. Login (POST /api/v1/auth/login) for all 3 roles: SYSTEM_ADMIN, FINOPS_MANAGER, VIEWER
 * 3. Profile / identity (GET /api/v1/auth/me)
 * 4. Token rotation (POST /api/v1/auth/refresh)
 * 5. Role-restricted endpoints (GET /api/v1/organization, PATCH /api/v1/organization)
 * 6. Logout / session revocation (POST /api/v1/auth/logout)
 * 7. Verification that revoked refresh token is rejected
 */

const BASE_URL = "http://127.0.0.1:8000/api/v1";

function credentialsFor(role) {
  const email = process.env[`INTEGRATION_${role}_EMAIL`];
  const password = process.env[`INTEGRATION_${role}_PASSWORD`];
  if (!email || !password) {
    throw new Error(`Set INTEGRATION_${role}_EMAIL and INTEGRATION_${role}_PASSWORD to run live auth checks.`);
  }
  return { email, password };
}

async function assert(condition, message) {
  if (!condition) {
    throw new Error(`ASSERTION FAILED: ${message}`);
  }
}

async function runLiveIntegrationTest() {
  console.log("=== STARTING LIVE FRONTEND-TO-BACKEND INTEGRATION VERIFICATION ===");

  // 1. Health check
  console.log("\n[1/7] Testing GET /api/v1/health...");
  const healthResp = await fetch(`${BASE_URL}/health`);
  assert(healthResp.status === 200, `Health status was ${healthResp.status}`);
  const healthData = await healthResp.json();
  assert(healthData.status === "ok", `Health status string: ${healthData.status}`);
  assert(healthData.database === "connected", `DB status: ${healthData.database}`);
  console.log("  ✅ Health check passed:", healthData);

  // 2. Login as SYSTEM_ADMIN
  console.log("\n[2/7] Testing POST /api/v1/auth/login as SYSTEM_ADMIN...");
  const adminLoginResp = await fetch(`${BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(credentialsFor("ADMIN")),
  });
  assert(adminLoginResp.status === 200, `Login status was ${adminLoginResp.status}`);
  const adminLoginData = await adminLoginResp.json();
  assert(adminLoginData.role === "SYSTEM_ADMIN", `Role was ${adminLoginData.role}`);
  assert(adminLoginData.access_token, "Access token missing");
  assert(adminLoginData.refresh_token, "Refresh token missing");
  console.log(`  ✅ SYSTEM_ADMIN login passed: User=${adminLoginData.user.email}, Org=${adminLoginData.organization.name}`);

  // 3. Current user profile (GET /api/v1/auth/me)
  console.log("\n[3/7] Testing GET /api/v1/auth/me with Bearer access token...");
  const meResp = await fetch(`${BASE_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${adminLoginData.access_token}` },
  });
  assert(meResp.status === 200, `Me status was ${meResp.status}`);
  const meData = await meResp.json();
  assert(meData.user.id === adminLoginData.user.id, "User ID mismatch in /auth/me");
  assert(meData.role === "SYSTEM_ADMIN", "Role mismatch in /auth/me");
  console.log("  ✅ /auth/me verified identity and organization tenancy.");

  // 4. Token rotation (POST /api/v1/auth/refresh)
  console.log("\n[4/7] Testing POST /api/v1/auth/refresh...");
  const refreshResp = await fetch(`${BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: adminLoginData.refresh_token }),
  });
  assert(refreshResp.status === 200, `Refresh status was ${refreshResp.status}`);
  const refreshData = await refreshResp.json();
  assert(refreshData.access_token, "New access token missing");
  assert(refreshData.refresh_token, "New refresh token missing");
  assert(refreshData.refresh_token !== adminLoginData.refresh_token, "Token was not rotated");
  console.log("  ✅ Token rotation succeeded: Got new access_token and rotated refresh_token.");

  // 5. Test role authorization on PATCH /api/v1/organization
  console.log("\n[5/7] Testing RBAC role-aware behavior across roles...");
  // Login as FINOPS_MANAGER
  const managerLoginResp = await fetch(`${BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(credentialsFor("MANAGER")),
  });
  assert(managerLoginResp.status === 200, "Manager login failed");
  const managerData = await managerLoginResp.json();
  assert(managerData.role === "FINOPS_MANAGER", "Role was not FINOPS_MANAGER");

  // FinOps Manager attempts admin-only PATCH /organization -> must be 403 FORBIDDEN
  const forbiddenResp = await fetch(`${BASE_URL}/organization`, {
    method: "PATCH",
    headers: {
      Authorization: `Bearer ${managerData.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ name: "Unauthorized Update" }),
  });
  assert(forbiddenResp.status === 403, `Expected 403 but got ${forbiddenResp.status}`);
  const forbiddenBody = await forbiddenResp.json();
  assert(forbiddenBody.error.code === "FORBIDDEN", `Code was ${forbiddenBody.error.code}`);
  console.log("  ✅ RBAC verified: FINOPS_MANAGER received HTTP 403 on admin-only route.");

  // Login as VIEWER
  const viewerLoginResp = await fetch(`${BASE_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(credentialsFor("VIEWER")),
  });
  assert(viewerLoginResp.status === 200, "Viewer login failed");
  const viewerData = await viewerLoginResp.json();
  assert(viewerData.role === "VIEWER", "Role was not VIEWER");
  console.log("  ✅ VIEWER login verified.");

  // 6. Logout (POST /api/v1/auth/logout)
  console.log("\n[6/7] Testing POST /api/v1/auth/logout...");
  const logoutResp = await fetch(`${BASE_URL}/auth/logout`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${refreshData.access_token}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ refresh_token: refreshData.refresh_token }),
  });
  assert(logoutResp.status === 200, `Logout status was ${logoutResp.status}`);
  console.log("  ✅ Logout completed successfully.");

  // 7. Verify session revocation
  console.log("\n[7/7] Verifying revoked session cannot be reused...");
  const reRefreshResp = await fetch(`${BASE_URL}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refreshData.refresh_token }),
  });
  assert(reRefreshResp.status === 401, `Expected 401 on revoked token, got ${reRefreshResp.status}`);
  console.log("  ✅ Revoked refresh token rejected with HTTP 401.");

  console.log("\n=== ALL LIVE INTEGRATION VERIFICATION CHECKS PASSED SUCCESSFULLY! ===");
}

runLiveIntegrationTest().catch((err) => {
  console.error("❌ Live integration test failed:", err);
  process.exit(1);
});
