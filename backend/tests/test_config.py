"""Environment configuration, cryptographic secret, and strict CORS validation tests."""

import secrets
from pathlib import Path

import pytest

from app.core.config import Settings

# Standard valid 256-bit hex key (64 hex characters)
SAMPLE_VALID_HEX_KEY = "9f86d081884c7d659a2feaa0c55ad015a3bf4f1b2b0b822cd15d6c15b0f00a08"


def test_settings_loads_database_url_and_cors(monkeypatch) -> None:
    """Verify Settings parses explicit DATABASE_URL, CORS origins, and API prefix."""
    monkeypatch.setenv(
        "DATABASE_URL",
        "postgresql+asyncpg://test_user:test_pass@localhost:5432/finops_db",
    )
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173, http://127.0.0.1:5173")
    monkeypatch.setenv("API_V1_PREFIX", "api/v1/")
    monkeypatch.setenv("SECRET_KEY", SAMPLE_VALID_HEX_KEY)

    settings = Settings(_env_file=None)
    assert settings.effective_database_url == (
        "postgresql+asyncpg://test_user:test_pass@localhost:5432/finops_db"
    )
    assert settings.cors_origins_list == [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    assert settings.api_v1_prefix == "/api/v1"


def test_settings_builds_database_url_from_postgres_components(tmp_path: Path, monkeypatch) -> None:
    """Verify Settings constructs an asyncpg URL from POSTGRES_* env vars in an env file."""
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("SECRET_KEY", SAMPLE_VALID_HEX_KEY)
    env_file = tmp_path / ".env.test"
    env_file.write_text(
        "POSTGRES_USER=postgres\n"
        "POSTGRES_PASSWORD=placeholder_pass\n"
        "POSTGRES_HOST=127.0.0.1\n"
        "POSTGRES_PORT=5432\n"
        "POSTGRES_DB=finops_db\n",
        encoding="utf-8",
    )

    settings = Settings(_env_file=env_file)
    assert settings.effective_database_url == (
        "postgresql+asyncpg://postgres:placeholder_pass@127.0.0.1:5432/finops_db"
    )


# -----------------------------------------------------------------------------
# Strict CORS Origin Validation Tests
# -----------------------------------------------------------------------------


def test_cors_valid_origins_canonicalized(monkeypatch) -> None:
    """Verify valid HTTP/HTTPS origins, ports, and IP addresses are parsed cleanly."""
    monkeypatch.setenv(
        "CORS_ORIGINS",
        "http://localhost:5173, https://app.finops.example.com, http://127.0.0.1:3000/",
    )
    settings = Settings(_env_file=None)
    assert settings.cors_origins_list == [
        "http://localhost:5173",
        "https://app.finops.example.com",
        "http://127.0.0.1:3000",
    ]


def test_cors_rejects_wildcard(monkeypatch) -> None:
    """Verify wildcard '*' origin is strictly rejected due to allow_credentials=True."""
    monkeypatch.setenv("CORS_ORIGINS", "*")
    with pytest.raises(ValueError, match=r"Wildcard CORS origin '\*' is strictly prohibited"):
        Settings(_env_file=None)


def test_cors_rejects_credentials_in_origin(monkeypatch) -> None:
    """Verify origins containing username or password are strictly rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "http://admin:secret@localhost:5173")
    with pytest.raises(ValueError, match="Origins must not contain credentials"):
        Settings(_env_file=None)

    monkeypatch.setenv("CORS_ORIGINS", "https://user@app.example.com")
    with pytest.raises(ValueError, match="Origins must not contain credentials"):
        Settings(_env_file=None)


def test_cors_rejects_invalid_ports(monkeypatch) -> None:
    """Verify out-of-range, negative, and non-numeric ports are rejected."""
    # Port out of range (>65535)
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:99999")
    with pytest.raises(ValueError, match="Port must be between 1 and 65535"):
        Settings(_env_file=None)

    # Port 0
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:0")
    with pytest.raises(ValueError, match="Port must be between 1 and 65535"):
        Settings(_env_file=None)

    # Non-numeric port
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:abc")
    with pytest.raises(ValueError, match="Port must be a numeric integer"):
        Settings(_env_file=None)


def test_cors_rejects_whitespace_in_origin(monkeypatch) -> None:
    """Verify origins with embedded whitespace are rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "http://local host:5173")
    with pytest.raises(ValueError, match="Origins must not contain whitespace"):
        Settings(_env_file=None)


def test_cors_rejects_malformed_hostnames(monkeypatch) -> None:
    """Verify malformed hostnames (leading hyphens, double dots) are rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "http://-badhost.com")
    with pytest.raises(ValueError, match="Hostname is malformed or missing"):
        Settings(_env_file=None)

    monkeypatch.setenv("CORS_ORIGINS", "https://bad..host.com")
    with pytest.raises(ValueError, match="Hostname is malformed or missing"):
        Settings(_env_file=None)


def test_cors_rejects_non_http_schemes(monkeypatch) -> None:
    """Verify non-HTTP/HTTPS schemes (ftp, ws, javascript) are rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "ftp://example.com")
    with pytest.raises(ValueError, match="Scheme must be http or https"):
        Settings(_env_file=None)


def test_cors_rejects_missing_scheme(monkeypatch) -> None:
    """Verify origins without an explicit scheme are rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "localhost:5173")
    with pytest.raises(ValueError, match="Scheme must be http or https"):
        Settings(_env_file=None)


def test_cors_rejects_path_components(monkeypatch) -> None:
    """Verify origins with URL path segments are rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173/api/v1")
    with pytest.raises(ValueError, match="Origins must not include a URL path"):
        Settings(_env_file=None)


def test_cors_rejects_queries_and_fragments(monkeypatch) -> None:
    """Verify origins with query strings or fragments are rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "http://localhost:5173?param=val")
    with pytest.raises(ValueError, match="Origins must not include queries or fragments"):
        Settings(_env_file=None)


def test_cors_rejects_empty_origins(monkeypatch) -> None:
    """Verify empty CORS_ORIGINS string is rejected."""
    monkeypatch.setenv("CORS_ORIGINS", "   ")
    with pytest.raises(ValueError, match="CORS_ORIGINS cannot be empty"):
        Settings(_env_file=None)


# -----------------------------------------------------------------------------
# Cryptographic Secret Validation Tests (256-bit Hexadecimal)
# -----------------------------------------------------------------------------


def test_secret_key_valid_64_hex_accepted(monkeypatch) -> None:
    """Verify valid randomly generated 64-character hexadecimal keys are accepted."""
    generated_key = secrets.token_hex(32)
    monkeypatch.setenv("SECRET_KEY", generated_key)
    settings = Settings(_env_file=None)
    assert settings.secret_key == generated_key


def test_secret_key_production_missing_fails(monkeypatch) -> None:
    """Verify missing SECRET_KEY in production causes safe startup failure."""
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.delenv("SECRET_KEY", raising=False)
    with pytest.raises(ValueError, match="SECRET_KEY is mandatory in production/staging"):
        Settings(_env_file=None, secret_key=None)


def test_secret_key_rejects_non_hex_characters(monkeypatch) -> None:
    """Verify keys containing non-hexadecimal characters are rejected."""
    non_hex_key = "z" * 64
    monkeypatch.setenv("SECRET_KEY", non_hex_key)
    with pytest.raises(ValueError, match="must be a 64-character hexadecimal string"):
        Settings(_env_file=None)


def test_secret_key_rejects_incorrect_lengths(monkeypatch) -> None:
    """Verify keys that are not exactly 64 characters long are rejected."""
    # 32 characters
    monkeypatch.setenv("SECRET_KEY", "a" * 32)
    with pytest.raises(ValueError, match="must be a 64-character hexadecimal string"):
        Settings(_env_file=None)

    # 63 characters
    monkeypatch.setenv("SECRET_KEY", "f" * 63)
    with pytest.raises(ValueError, match="must be a 64-character hexadecimal string"):
        Settings(_env_file=None)

    # 65 characters
    monkeypatch.setenv("SECRET_KEY", "f" * 65)
    with pytest.raises(ValueError, match="must be a 64-character hexadecimal string"):
        Settings(_env_file=None)


def test_secret_key_rejects_repeated_single_character(monkeypatch) -> None:
    """Verify repeated single-character strings (e.g. '0'*64 or 'a'*64) are rejected."""
    for char in ["0", "a", "f", "9"]:
        monkeypatch.setenv("SECRET_KEY", char * 64)
        with pytest.raises(ValueError, match="insufficient character entropy"):
            Settings(_env_file=None)


def test_secret_key_rejects_repeating_patterns(monkeypatch) -> None:
    """Verify predictable repeating block patterns are rejected."""
    # 2-character repeating pattern ("01" * 32)
    monkeypatch.setenv("SECRET_KEY", "01" * 32)
    with pytest.raises(ValueError, match="insufficient character entropy"):
        Settings(_env_file=None)

    # 8-character repeating pattern ("01234567" * 8)
    monkeypatch.setenv("SECRET_KEY", "01234567" * 8)
    with pytest.raises(ValueError, match="repeating block pattern detected"):
        Settings(_env_file=None)

    # 16-character repeating pattern ("0123456789abcdef" * 4)
    monkeypatch.setenv("SECRET_KEY", "0123456789abcdef" * 4)
    with pytest.raises(ValueError, match="repeating block pattern detected"):
        Settings(_env_file=None)


def test_secret_key_masked_in_repr(monkeypatch) -> None:
    """Verify secret_key is not leaked when stringifying or inspecting Settings."""
    valid_key = SAMPLE_VALID_HEX_KEY
    monkeypatch.setenv("SECRET_KEY", valid_key)
    settings = Settings(_env_file=None)
    settings_repr = repr(settings)
    assert valid_key not in settings_repr
    assert "secret_key" not in settings_repr


def test_secret_key_excluded_from_serialization(monkeypatch) -> None:
    """Verify secret_key is strictly excluded from model_dump() and model_dump_json()."""
    valid_key = SAMPLE_VALID_HEX_KEY
    monkeypatch.setenv("SECRET_KEY", valid_key)
    settings = Settings(_env_file=None)

    # 1. model_dump() dictionary exclusion
    dumped = settings.model_dump()
    assert "secret_key" not in dumped

    # 2. model_dump_json() string exclusion
    dumped_json = settings.model_dump_json()
    assert "secret_key" not in dumped_json
    assert valid_key not in dumped_json

    # 3. Normal internal access preserved for authentication logic
    assert settings.secret_key == valid_key
