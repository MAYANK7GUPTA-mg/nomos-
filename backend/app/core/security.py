"""Cryptographic security utilities: Argon2id password hashing and HS256 JWT tokens."""

import hashlib
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

logger = logging.getLogger("app.core.security")

# OWASP & System Design §17.1 Argon2id parameters:
# - Time cost: 3 iterations
# - Memory cost: 65536 KiB (64 MiB)
# - Parallelism: 4 lanes
# - Salt: 16 cryptographically random bytes per password
argon2_hasher = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    salt_len=16,
)

# Dummy hash pre-computed with identical Argon2id parameters for timing attack mitigation
_DUMMY_ARGON2_HASH = (
    "$argon2id$v=19$m=65536,t=3,p=4$c29tZXNhbHQxNmJ5dGVz$uW8rI4R/0V9BwB4aXf8I+A"
)


def hash_password(plain_password: str) -> str:
    """Hash plaintext password using Argon2id with OWASP parameters."""
    return argon2_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify password against Argon2id hash in constant time without raising exceptions."""
    try:
        return argon2_hasher.verify(hashed_password, plain_password)
    except (VerifyMismatchError, InvalidHashError, VerificationError):
        return False
    except Exception as exc:
        logger.warning("Unexpected error during password verification: %s", exc)
        return False


def dummy_verify_password(plain_password: str) -> bool:
    """Execute dummy password verification to equalize response timing against non-existent accounts."""
    try:
        return argon2_hasher.verify(_DUMMY_ARGON2_HASH, plain_password)
    except Exception:
        return False


def validate_password_strength(password: str) -> bool:
    """Validate password complexity for new passwords (min 12 chars, mixed case, digit or symbol)."""
    if len(password) < 12:
        return False
    has_upper = any(c.isupper() for c in password)
    has_lower = any(c.islower() for c in password)
    has_digit_or_symbol = any(c.isdigit() or not c.isalnum() for c in password)
    return has_upper and has_lower and has_digit_or_symbol


def create_access_token(
    user_id: uuid.UUID | str,
    org_id: uuid.UUID | str,
    role: str,
    secret_key: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Generate a short-lived HS256 JWT access token matching System Design §17.2."""
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=30))

    payload: dict[str, Any] = {
        "sub": str(user_id),
        "org_id": str(org_id),
        "role": role,
        "exp": int(expire.timestamp()),
        "iat": int(now.timestamp()),
        "jti": str(uuid.uuid4()),
    }
    return jwt.encode(payload, secret_key, algorithm="HS256")


def decode_access_token(token: str, secret_key: str) -> dict[str, Any]:
    """Decode and validate an HS256 JWT access token; raises jwt.PyJWTError on invalid token."""
    return jwt.decode(
        token,
        secret_key,
        algorithms=["HS256"],
        options={"require": ["sub", "org_id", "role", "exp"]},
    )


def generate_refresh_token() -> str:
    """Generate high-entropy random string for refresh token session management (§17.2)."""
    return secrets.token_urlsafe(32)


def hash_token(raw_token: str) -> str:
    """Compute deterministic SHA-256 hash of plaintext token for secure storage (§17.2)."""
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
