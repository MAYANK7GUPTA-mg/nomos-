# Cloudflare deployment plan

This repository does not currently contain a Cloudflare account binding, zone, domain, deployment workflow, or API origin. This document prepares the deployment without claiming that any Cloudflare resource is configured.

## Recommended layout

- **Frontend:** Cloudflare Pages builds the existing Vite app from `frontend/` (`npm ci`, `npm run build`, output `dist`). Set `VITE_API_BASE_URL` to the real HTTPS API origin plus `/api/v1` in the Pages production environment. Never use the local `/api/v1` value in production unless the API is reverse-proxied on the same origin.
- **Backend:** Keep FastAPI on its separately hosted runtime as described in the system design. Publish only its HTTPS API hostname. Cloudflare Pages does not host this FastAPI application as-is.
- **Database:** Keep PostgreSQL private to the backend network. Do not create a public DNS record or inbound firewall rule for port 5432.

## Cloudflare dashboard actions

1. Create/select the Cloudflare account and zone, then create a Pages project connected to this repository. Set the frontend root directory to `frontend`, build command to `npm ci && npm run build`, and build output directory to `dist`.
2. Add the chosen frontend hostname through the Pages **Custom domains** flow and wait for its certificate to become active. Configure the corresponding backend DNS hostname to the existing backend origin, proxied only if the origin supports Cloudflare proxying, or use Cloudflare Tunnel for a private origin.
3. Configure TLS in Full (strict) mode when the backend origin has a valid certificate. Force HTTPS and use HSTS only after all relevant hostnames are HTTPS-ready.
4. Set Pages `VITE_API_BASE_URL` to the real HTTPS API URL. Set backend `CORS_ORIGINS` to the exact production frontend origin, with no wildcard and no path. Restart/redeploy both services after environment changes.
5. Add a Cache Rule that bypasses cache for `/api/*`. Keep authenticated API responses private and non-cacheable at the origin as well. Cache versioned static assets normally.
6. Add a WAF/rate-limit rule for `POST /api/v1/auth/login` and monitor it to avoid locking out legitimate users. Keep the backend login limiter enabled; its current in-memory state is per process, so production multi-instance deployments should use a shared limiter store.
7. Verify frontend and API TLS, CORS preflight, API health, login, refresh, logout, cache behavior, and login rate limiting against the deployed hostnames.

For a private backend origin, Cloudflare Tunnel is the preferred option when direct inbound access is unavailable. Install `cloudflared` beside the existing FastAPI runtime, create an outbound tunnel, route only the API hostname to the local FastAPI listener, and keep PostgreSQL unreachable from the public network. Do not place account IDs, tunnel tokens, API tokens, or domain guesses in this repository.

## Headers and application responses

Configure Cloudflare response headers or the origin to send `X-Content-Type-Options: nosniff`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Frame-Options: DENY`, and a restrictive `Permissions-Policy`. Build and test a Content Security Policy against the app before enforcing it; do not deploy a guessed policy that could break the existing application.

Return `Cache-Control: no-store` for authentication responses and user-specific API responses. The API already uses bearer tokens in the `Authorization` header; Cloudflare cache behavior still needs explicit verification for the account's rules and plan.

## Turnstile

Turnstile is not implemented. Add it only after creating separate development and production widgets and storing the secret in the backend secret manager. The FastAPI login handler must call Siteverify and reject missing, invalid, expired, or reused tokens; a client-side widget alone does not protect the endpoint.

## Local development

The frontend uses Vite's `/api` proxy to `http://127.0.0.1:8000`, so local browser traffic is same-origin. Production Pages builds must override `VITE_API_BASE_URL` with the deployed HTTPS API base URL.

## References

- [Cloudflare Pages custom domains](https://developers.cloudflare.com/pages/configuration/custom-domains/)
- [Cloudflare Cache Rules](https://developers.cloudflare.com/cache/how-to/cache-rules/settings/)
- [Cloudflare Tunnel](https://developers.cloudflare.com/tunnel/)
- [Turnstile server-side validation](https://developers.cloudflare.com/turnstile/get-started/server-side-validation/)
