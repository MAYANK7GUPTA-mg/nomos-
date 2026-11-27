"""Cryptographic tests for Argon2id hashing parameters and HS256 JWT access tokens."""

import uuid
from datetime import timedelta

import jwt
import pytest

from app.core.security import (
    argon2_hasher,
    create_access_token,
    decode_access_token,
    dummy_verify_password,
    hash_password,
    validate_password_strength,
    verify_password,
)

SAMPLE_SECRET = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"


def test_argon2id_parameters_match_specification() -> None:
    """Verify Argon2id parameters strictly adhere to System Design §17.1."""
    assert argon2_hasher.time_cost == 3
    assert argon2_hasher.memory_cost == 65536
    assert argon2_hasher.parallelism == 4
    # Argon2 Type 2 is Argon2id
    assert argon2_hasher.type.name == "ID"


def test_password_hash_and_verify_success() -> None:
    """Verify correct password verifies cleanly against generated hash."""
    plain = "SecureFinOps#2026!"
    hashed = hash_password(plain)
    assert hashed != plain
    assert "$argon2id$" in hashed
    assert verify_password(plain, hashed) is True


def test_password_verify_fails_with_wrong_password() -> None:
    """Verify wrong password returns False in constant time."""
    plain = "CorrectPassword123!"
    hashed = hash_password(plain)
    assert verify_password("IncorrectPassword123!", hashed) is False


def test_password_verify_handles_invalid_hash_safely() -> None:
    """Verify corrupted or invalid hash strings do not raise unhandled exceptions."""
    assert verify_password("password", "not-a-valid-argon2-hash") is False
    assert verify_password("password", "$argon2id$v=19$corrupted$garbage") is False
    assert verify_password("password", "") is False


def test_dummy_verify_password_runs_cleanly() -> None:
    """Verify dummy verification executes without raising exceptions."""
    result = dummy_verify_password("AnyPasswordAttempt")
    assert result is False


def test_validate_password_strength() -> None:
    """Verify password complexity requirements (minimum 12 chars, mixed case, digit or symbol)."""
    assert validate_password_strength("Str0ng!Passw0rd") is True  # 15 chars, mixed case, digit, symbol
    assert validate_password_strength("ValidPass12345") is True  # 14 chars, mixed case, digit
    assert validate_password_strength("ValidPass!@#$%") is True  # 14 chars, mixed case, symbol
    assert validate_password_strength("Str0ng!Pass") is False    # 11 chars: too short (< 12)
    assert validate_password_strength("short") is False          # 5 chars: too short
    assert validate_password_strength("alllowercase1234!") is False  # 16 chars: no uppercase
    assert validate_password_strength("ALLUPPERCASE1234!") is False  # 16 chars: no lowercase
    assert validate_password_strength("NoDigitsOrSymbolsAtAll") is False  # letters only


def test_create_and_decode_access_token_success() -> None:
    """Verify HS256 JWT creation, claims population (§17.2), and decoding."""
    user_id = uuid.uuid4()
    org_id = uuid.uuid4()
    role = "SYSTEM_ADMIN"

    token = create_access_token(
        user_id=user_id,
        org_id=org_id,
        role=role,
        secret_key=SAMPLE_SECRET,
        expires_delta=timedelta(minutes=15),
    )

    claims = decode_access_token(token, SAMPLE_SECRET)
    assert claims["sub"] == str(user_id)
    assert claims["org_id"] == str(org_id)
    assert claims["role"] == role
    assert "exp" in claims
    assert "iat" in claims
    assert "jti" in claims


def test_decode_access_token_fails_with_wrong_secret() -> None:
    """Verify JWT decoding fails when signature does not match secret."""
    token = create_access_token(
        user_id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        role="VIEWER",
        secret_key=SAMPLE_SECRET,
    )
    wrong_secret = "fedcba9876543210fedcba9876543210fedcba9876543210fedcba9876543210"
    with pytest.raises(jwt.InvalidSignatureError):
        decode_access_token(token, wrong_secret)


def test_decode_access_token_fails_when_expired() -> None:
    """Verify expired token raises ExpiredSignatureError."""
    token = create_access_token(
        user_id=uuid.uuid4(),
        org_id=uuid.uuid4(),
        role="FINOPS_MANAGER",
        secret_key=SAMPLE_SECRET,
        expires_delta=timedelta(seconds=-10),  # expired 10 seconds ago
    )
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token, SAMPLE_SECRET)
