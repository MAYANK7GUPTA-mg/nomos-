"""OAuth 2.0 integration for Google and Microsoft identity providers.

Provides router endpoints for initiating and handling OAuth authorization code
flows. Uses Authlib for token exchange and OpenID Connect userinfo retrieval.
"""

import hashlib
import hmac
import logging
import secrets
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode
from uuid import UUID, uuid4

import warnings
warnings.filterwarnings("ignore", category=DeprecationWarning, module="authlib")

try:
    from authlib.integrations.httpx2_client import AsyncOAuth2Client
except ImportError:
    from authlib.integrations.httpx_client import AsyncOAuth2Client
from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import create_access_token, generate_refresh_token, hash_token
from app.modules.auth.repository import AuthRepository

logger = logging.getLogger("app.modules.auth.oauth")

router = APIRouter()

OAUTH_STATE_COOKIE = "nomos_oauth_state"
OAUTH_STATE_TTL_SECONDS = 300
# Bounded single-use replay cache mapping state digest -> expiry epoch
_CONSUMED_OAUTH_STATES: dict[str, int] = {}

# Google OAuth endpoints
GOOGLE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v3/userinfo"

# Microsoft OAuth endpoints (tenant placeholder replaced at runtime)
MICROSOFT_AUTHORIZE_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/authorize"
MICROSOFT_TOKEN_URL = "https://login.microsoftonline.com/{tenant}/oauth2/v2.0/token"
MICROSOFT_USERINFO_URL = "https://graph.microsoft.com/v1.0/me"


def _is_secure_cookie(request: Request, settings: Settings) -> bool:
    """Return True when the OAuth state cookie must carry the Secure attribute."""
    is_prod = settings.environment.lower() in ("production", "staging", "prod")
    forwarded_proto = request.headers.get("x-forwarded-proto", "").lower()
    return is_prod or request.url.scheme == "https" or forwarded_proto == "https"


def _sign_oauth_state(provider: str, issued_at: int, state: str, settings: Settings) -> str:
    """Create an HMAC-SHA256 signature binding provider, timestamp, and random state."""
    key = (settings.secret_key or "").encode("utf-8")
    payload = f"{provider}:{issued_at}:{state}".encode("utf-8")
    return hmac.new(key, payload, hashlib.sha256).hexdigest()


def _set_oauth_state_cookie(
    response: RedirectResponse,
    request: Request,
    settings: Settings,
    provider: str,
    state: str,
) -> None:
    """Store short-lived HttpOnly OAuth CSRF state cookie bound to provider and timestamp."""
    issued_at = int(time.time())
    sig = _sign_oauth_state(provider, issued_at, state, settings)
    is_secure = _is_secure_cookie(request, settings)
    cookie_path = f"{settings.api_v1_prefix}/auth"
    response.set_cookie(
        key=OAUTH_STATE_COOKIE,
        value=f"{provider}:{issued_at}:{state}:{sig}",
        max_age=OAUTH_STATE_TTL_SECONDS,
        httponly=True,
        samesite="lax",
        secure=is_secure,
        path=cookie_path,
    )
    logger.info(
        "OAuth authorize issuing state cookie (%s): host=%s scheme=%s path=%s max_age=%s samesite=lax httponly=True secure=%s",
        provider,
        request.headers.get("host", "unknown"),
        request.url.scheme,
        cookie_path,
        OAUTH_STATE_TTL_SECONDS,
        is_secure,
    )


def _clear_oauth_state_cookie(
    response: RedirectResponse,
    request: Request,
    settings: Settings,
) -> None:
    """Delete the single-use OAuth state cookie."""
    response.delete_cookie(
        key=OAUTH_STATE_COOKIE,
        httponly=True,
        samesite="lax",
        secure=_is_secure_cookie(request, settings),
        path=f"{settings.api_v1_prefix}/auth",
    )


def _error_redirect(
    request: Request,
    settings: Settings,
    error_code: str,
    message: str,
) -> RedirectResponse:
    """Build a frontend error redirect and clear any OAuth state cookie."""
    error_params = urlencode({"error": error_code, "message": message})
    resp = RedirectResponse(
        url=f"{settings.oauth_frontend_redirect_url}?{error_params}",
        status_code=302,
    )
    _clear_oauth_state_cookie(resp, request, settings)
    return resp


def _verify_oauth_state(
    request: Request,
    settings: Settings,
    provider: str,
) -> RedirectResponse | None:
    """Validate OAuth state against the signed HttpOnly cookie; return error redirect on failure."""
    provider_error = request.query_params.get("error")
    if provider_error:
        return _error_redirect(
            request,
            settings,
            error_code=provider_error,
            message="Authentication was cancelled or denied by the identity provider.",
        )

    cookie_val = request.cookies.get(OAUTH_STATE_COOKIE, "")
    query_state = request.query_params.get("state", "")
    has_cookie = bool(cookie_val)
    has_query_state = bool(query_state)

    if not has_cookie or not has_query_state:
        reason = "missing_cookie" if not has_cookie else "missing_query_state"
        logger.warning(
            "OAuth callback state check failed (%s): reason=%s host=%s scheme=%s has_cookie=%s has_query_state=%s cookie_keys=%s",
            provider,
            reason,
            request.headers.get("host", "unknown"),
            request.url.scheme,
            has_cookie,
            has_query_state,
            sorted(request.cookies.keys()),
        )
        return _error_redirect(
            request,
            settings,
            error_code="missing_state",
            message="Missing OAuth state. Please try signing in again.",
        )

    parts = cookie_val.split(":", 3)
    if len(parts) != 4:
        logger.warning("OAuth callback rejected due to malformed state cookie (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="invalid_state",
            message="Invalid OAuth state. Please try signing in again.",
        )

    cookie_provider, issued_at_str, expected_state, sig = parts
    if cookie_provider != provider or not expected_state:
        logger.warning("OAuth callback rejected due to provider state mismatch (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="invalid_state",
            message="Invalid OAuth state. Please try signing in again.",
        )

    try:
        issued_at = int(issued_at_str)
    except ValueError:
        logger.warning("OAuth callback rejected due to invalid state timestamp (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="invalid_state",
            message="Invalid OAuth state. Please try signing in again.",
        )

    expected_sig = _sign_oauth_state(cookie_provider, issued_at, expected_state, settings)
    if not secrets.compare_digest(expected_sig, sig):
        logger.warning("OAuth callback rejected due to state signature mismatch (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="invalid_state",
            message="Invalid OAuth state. Please try signing in again.",
        )

    now = int(time.time())
    if now - issued_at > OAUTH_STATE_TTL_SECONDS or issued_at > now + 60:
        logger.warning("OAuth callback rejected due to expired state (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="expired_state",
            message="Your sign-in session expired. Please try signing in again.",
        )

    if not secrets.compare_digest(expected_state, query_state):
        logger.warning("OAuth callback rejected due to state mismatch (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="invalid_state",
            message="Invalid OAuth state. Please try signing in again.",
        )

    # Single-use replay protection
    now_ts = int(time.time())
    expired_keys = [k for k, exp in _CONSUMED_OAUTH_STATES.items() if exp <= now_ts]
    for k in expired_keys:
        _CONSUMED_OAUTH_STATES.pop(k, None)

    state_digest = hashlib.sha256(f"{provider}:{query_state}".encode("utf-8")).hexdigest()
    if state_digest in _CONSUMED_OAUTH_STATES:
        logger.warning("OAuth callback rejected due to replayed state (%s)", provider)
        return _error_redirect(
            request,
            settings,
            error_code="invalid_state",
            message="OAuth state has already been used. Please try signing in again.",
        )
    _CONSUMED_OAUTH_STATES[state_digest] = now_ts + OAUTH_STATE_TTL_SECONDS

    logger.info("OAuth callback state verified (%s): host=%s", provider, request.headers.get("host", "unknown"))
    return None


def _build_google_client(settings: Settings, redirect_uri: str) -> AsyncOAuth2Client:
    """Create an Authlib OAuth2 client configured for Google."""
    return AsyncOAuth2Client(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=redirect_uri,
        scope="openid email profile",
    )


def _build_microsoft_client(settings: Settings, redirect_uri: str) -> AsyncOAuth2Client:
    """Create an Authlib OAuth2 client configured for Microsoft Entra."""
    return AsyncOAuth2Client(
        client_id=settings.microsoft_client_id,
        client_secret=settings.microsoft_client_secret,
        redirect_uri=redirect_uri,
        scope="openid email profile User.Read",
    )


async def _issue_tokens_for_user(
    user_id,
    org_id,
    role: str,
    settings: Settings,
    repository: AuthRepository,
    provider: str,
    email: str,
    client_ip: str | None,
    user_agent: str | None,
) -> tuple[str, str, int]:
    """Issue JWT access + refresh tokens for an authenticated OAuth user.

    Returns (access_token, refresh_token, expires_in_seconds).
    """
    secret = settings.secret_key
    if not secret:
        raise RuntimeError("Cryptographic SECRET_KEY is not configured on server.")

    expires_minutes = settings.access_token_expire_minutes
    access_token = create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=secret,
        expires_delta=timedelta(minutes=expires_minutes),
    )

    raw_refresh = generate_refresh_token()
    refresh_hash = hash_token(raw_refresh)
    token_family = uuid4()
    now_utc = datetime.now(timezone.utc)
    refresh_days = getattr(settings, "refresh_token_expire_days", 7)
    if not isinstance(refresh_days, (int, float)):
        refresh_days = 7
    refresh_expires = now_utc + timedelta(days=refresh_days)
    await repository.create_refresh_token(
        user_id=user_id,
        token_hash=refresh_hash,
        token_family=token_family,
        expires_at=refresh_expires,
    )

    audit_org_id: UUID | None = None
    if isinstance(org_id, UUID):
        audit_org_id = org_id
    elif isinstance(org_id, str):
        try:
            audit_org_id = UUID(org_id)
        except ValueError:
            audit_org_id = None

    await repository.record_audit_log(
        action="USER_LOGIN_SUCCESS",
        resource_type="AUTHENTICATION",
        user_id=user_id,
        organization_id=audit_org_id,
        ip_address=client_ip,
        user_agent=user_agent,
        details={"email": email, "role": role, "provider": provider},
    )

    return access_token, raw_refresh, expires_minutes * 60


async def _handle_oauth_callback(
    provider: str,
    email: str,
    full_name: str,
    settings: Settings,
    db: AsyncSession,
    client_ip: str | None,
    user_agent: str | None,
) -> RedirectResponse:
    """Find or atomically register OAuth user, resolve workspace, issue JWT tokens, and redirect."""
    from sqlalchemy.exc import IntegrityError
    from app.core.dependencies import Role

    repository = AuthRepository(db)

    # 1. Look up user by email or atomically register a new user (never SYSTEM_ADMIN)
    user = await repository.get_user_by_email(email)
    is_new_user = False
    if user is None:
        try:
            user = await repository.create_user(
                email=email,
                full_name=full_name,
                hashed_password=None,
                oauth_provider=provider,
            )
            is_new_user = True
        except IntegrityError:
            await db.rollback()
            # Concurrent registration race: fetch the winner record
            user = await repository.get_user_by_email(email)
            if user is None:
                raise

        if is_new_user:
            await repository.record_audit_log(
                action="USER_REGISTERED_OAUTH",
                resource_type="AUTHENTICATION",
                resource_id=str(user.id),
                user_id=user.id,
                organization_id=None,
                ip_address=client_ip,
                user_agent=user_agent,
                details={"email": email, "provider": provider},
            )

    # 2. Check active status
    if not user.is_active:
        await repository.record_audit_log(
            action="OAUTH_LOGIN_FAILED",
            resource_type="AUTHENTICATION",
            user_id=user.id,
            organization_id=None,
            ip_address=client_ip,
            user_agent=user_agent,
            details={"email": email, "provider": provider, "reason": "account_inactive"},
        )
        await db.commit()
        error_params = urlencode({
            "error": "account_inactive",
            "message": "Your account is inactive. Contact your System Administrator.",
        })
        return RedirectResponse(
            url=f"{settings.oauth_frontend_redirect_url}?{error_params}",
            status_code=302,
        )

    # 3. Update OAuth provider if not already set
    if user.oauth_provider is None:
        user.oauth_provider = provider

    # 4. Resolve active workspace membership (or issue ONBOARDING token for first-time users)
    membership_info = await repository.get_active_membership_with_org(user.id)
    if membership_info is None:
        access_token, refresh_token, expires_in = await _issue_tokens_for_user(
            user_id=user.id,
            org_id="onboarding",
            role=Role.ONBOARDING,
            settings=settings,
            repository=repository,
            provider=provider,
            email=email,
            client_ip=client_ip,
            user_agent=user_agent,
        )
        params = urlencode({
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_in": str(expires_in),
            "needs_onboarding": "true",
        })
        return RedirectResponse(
            url=f"{settings.oauth_frontend_redirect_url}?{params}",
            status_code=302,
        )

    membership, org = membership_info

    # 5. Issue workspace-scoped tokens
    access_token, refresh_token, expires_in = await _issue_tokens_for_user(
        user_id=user.id,
        org_id=org.id,
        role=membership.role,
        settings=settings,
        repository=repository,
        provider=provider,
        email=email,
        client_ip=client_ip,
        user_agent=user_agent,
    )

    # 6. Redirect to frontend with tokens
    params = urlencode({
        "access_token": access_token,
        "refresh_token": refresh_token,
        "expires_in": str(expires_in),
    })
    return RedirectResponse(
        url=f"{settings.oauth_frontend_redirect_url}?{params}",
        status_code=302,
    )


# ---------------------------------------------------------------------------
# Google OAuth Routes
# ---------------------------------------------------------------------------

@router.get(
    "/google/authorize",
    summary="Initiate Google OAuth 2.0 authorization code flow",
    responses={302: {"description": "Redirect to Google consent screen"}},
)
async def google_authorize(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Redirect the user to Google's OAuth consent screen."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise UnauthorizedError("Google OAuth is not configured on this server.")

    redirect_uri = str(request.url_for("google_callback"))
    client = _build_google_client(settings, redirect_uri)
    state = secrets.token_urlsafe(32)

    uri, _ = client.create_authorization_url(
        GOOGLE_AUTHORIZE_URL,
        state=state,
        access_type="offline",
        prompt="select_account",
    )
    response = RedirectResponse(url=uri, status_code=302)
    _set_oauth_state_cookie(response, request, settings, "google", state)
    return response


@router.get(
    "/google/callback",
    summary="Handle Google OAuth 2.0 callback",
    responses={302: {"description": "Redirect to frontend with JWT tokens"}},
)
async def google_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Exchange Google authorization code for user identity and issue JWT tokens."""
    if not settings.google_client_id or not settings.google_client_secret:
        raise UnauthorizedError("Google OAuth is not configured on this server.")

    state_error = _verify_oauth_state(request, settings, "google")
    if state_error is not None:
        return state_error

    redirect_uri = str(request.url_for("google_callback"))
    client = _build_google_client(settings, redirect_uri)

    try:
        await client.fetch_token(
            GOOGLE_TOKEN_URL,
            authorization_response=str(request.url),
        )
    except Exception:
        logger.warning("Google OAuth token exchange failed")
        return _error_redirect(request, settings, "token_exchange_failed", "Google authentication failed.")

    try:
        resp = await client.get(GOOGLE_USERINFO_URL)
        resp.raise_for_status()
        userinfo = resp.json()
    except Exception:
        logger.warning("Google userinfo fetch failed")
        return _error_redirect(request, settings, "userinfo_failed", "Could not retrieve Google profile.")
    finally:
        await client.aclose()

    email = userinfo.get("email", "").strip().lower()
    email_verified = userinfo.get("email_verified", False)
    full_name = userinfo.get("name", email.split("@")[0])

    if not email:
        return _error_redirect(request, settings, "no_email", "Google account does not have an email address.")
    if email_verified is not True:
        return _error_redirect(
            request,
            settings,
            "email_not_verified",
            "Your Google account email is not verified. Please verify your email with Google and try again.",
        )

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    response = await _handle_oauth_callback(
        provider="google",
        email=email,
        full_name=full_name,
        settings=settings,
        db=db,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    _clear_oauth_state_cookie(response, request, settings)
    return response


# ---------------------------------------------------------------------------
# Microsoft OAuth Routes
# ---------------------------------------------------------------------------

@router.get(
    "/microsoft/authorize",
    summary="Initiate Microsoft OAuth 2.0 authorization code flow",
    responses={302: {"description": "Redirect to Microsoft consent screen"}},
)
async def microsoft_authorize(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Redirect the user to Microsoft's OAuth consent screen."""
    if not settings.microsoft_client_id or not settings.microsoft_client_secret:
        raise UnauthorizedError("Microsoft OAuth is not configured on this server.")

    redirect_uri = str(request.url_for("microsoft_callback"))
    client = _build_microsoft_client(settings, redirect_uri)
    state = secrets.token_urlsafe(32)

    tenant = settings.microsoft_tenant_id
    authorize_url = MICROSOFT_AUTHORIZE_URL.format(tenant=tenant)

    uri, _ = client.create_authorization_url(
        authorize_url,
        state=state,
        prompt="select_account",
    )
    response = RedirectResponse(url=uri, status_code=302)
    _set_oauth_state_cookie(response, request, settings, "microsoft", state)
    return response


@router.get(
    "/microsoft/callback",
    summary="Handle Microsoft OAuth 2.0 callback",
    responses={302: {"description": "Redirect to frontend with JWT tokens"}},
)
async def microsoft_callback(
    request: Request,
    db: AsyncSession = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> RedirectResponse:
    """Exchange Microsoft authorization code for user identity and issue JWT tokens."""
    if not settings.microsoft_client_id or not settings.microsoft_client_secret:
        raise UnauthorizedError("Microsoft OAuth is not configured on this server.")

    state_error = _verify_oauth_state(request, settings, "microsoft")
    if state_error is not None:
        return state_error

    redirect_uri = str(request.url_for("microsoft_callback"))
    client = _build_microsoft_client(settings, redirect_uri)

    tenant = settings.microsoft_tenant_id
    token_url = MICROSOFT_TOKEN_URL.format(tenant=tenant)

    try:
        await client.fetch_token(
            token_url,
            authorization_response=str(request.url),
        )
    except Exception:
        logger.warning("Microsoft OAuth token exchange failed")
        return _error_redirect(request, settings, "token_exchange_failed", "Microsoft authentication failed.")

    try:
        resp = await client.get(MICROSOFT_USERINFO_URL)
        resp.raise_for_status()
        userinfo = resp.json()
    except Exception:
        logger.warning("Microsoft userinfo fetch failed")
        return _error_redirect(request, settings, "userinfo_failed", "Could not retrieve Microsoft profile.")
    finally:
        await client.aclose()

    # Microsoft Graph returns 'mail' or 'userPrincipalName' for email
    email = (userinfo.get("mail") or userinfo.get("userPrincipalName") or "").strip().lower()
    full_name = userinfo.get("displayName", email.split("@")[0])

    if not email:
        return _error_redirect(request, settings, "no_email", "Microsoft account does not have an email address.")

    client_ip = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")

    response = await _handle_oauth_callback(
        provider="microsoft",
        email=email,
        full_name=full_name,
        settings=settings,
        db=db,
        client_ip=client_ip,
        user_agent=user_agent,
    )
    _clear_oauth_state_cookie(response, request, settings)
    return response
