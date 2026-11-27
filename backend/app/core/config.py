"""Environment-based application configuration and security validation."""

import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_REPO_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"

# Format requirement for cryptographic secrets: exactly 64 hex characters (256 bits of entropy)
HEX_SECRET_REGEX = re.compile(r"^[0-9a-fA-F]{64}$")

# Hostname validation regex (RFC 1123 compliant label format: localhost, IP addresses, domains)
HOSTNAME_REGEX = re.compile(
    r"^(?:[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?\.)*"
    r"[a-zA-Z0-9](?:[a-zA-Z0-9\-]{0,61}[a-zA-Z0-9])?$"
)


class Settings(BaseSettings):
    """Typed application settings loaded from environment variables or .env."""

    app_name: str = "Cloud Cost Allocation Auditor"
    environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000,http://127.0.0.1:3000"
    )
    log_level: str = "INFO"

    # Database Configuration
    database_url: str | None = None
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "finops_db"
    postgres_user: str | None = None
    postgres_password: str | None = None

    # Connection Pool Settings
    db_pool_size: int = 10
    db_max_overflow: int = 20
    db_pool_timeout: int = 30
    db_pool_recycle: int = 1800
    db_echo: bool = False

    # Security & Cryptography (HS256 requires a securely generated 256-bit key: 64 hex characters)
    # Excluded from representations, model_dump, model_dump_json, and logs via repr=False, exclude=True
    secret_key: str | None = Field(
        default=None,
        repr=False,
        exclude=True,
        description="Cryptographic secret key (exactly 64 hex characters / 256 bits of entropy)",
    )
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    local_storage_dir: str = "data/uploads"

    # OAuth2 Configuration (None = OAuth disabled for that provider)
    google_client_id: str | None = None
    google_client_secret: str | None = Field(default=None, repr=False, exclude=True)
    microsoft_client_id: str | None = None
    microsoft_client_secret: str | None = Field(default=None, repr=False, exclude=True)
    microsoft_tenant_id: str = "common"
    oauth_frontend_redirect_url: str = "http://localhost:5173/auth/callback"

    model_config = SettingsConfigDict(
        env_file=(str(_REPO_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @field_validator("api_v1_prefix")
    @classmethod
    def ensure_leading_slash(cls, value: str) -> str:
        """Ensure API prefix starts cleanly with a single slash and has no trailing slash."""
        cleaned = value.strip().rstrip("/")
        return cleaned if cleaned.startswith("/") else f"/{cleaned}"

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, value: str) -> str:
        """Validate configured CORS origins with strict hostname, port, credentials, and whitespace checks."""
        raw_origins = [o.strip() for o in value.split(",") if o.strip()]
        if not raw_origins:
            raise ValueError("CORS_ORIGINS cannot be empty. Specify at least one valid HTTP/HTTPS origin.")

        validated_origins: list[str] = []
        for origin in raw_origins:
            # 1. Reject internal whitespace within origin
            if any(c.isspace() for c in origin):
                raise ValueError(f"Invalid CORS origin: '{origin}'. Origins must not contain whitespace.")

            # 2. Reject wildcard origins when credentials are enabled
            if origin == "*":
                raise ValueError(
                    "Wildcard CORS origin '*' is strictly prohibited when credentials are enabled."
                )

            parsed = urlparse(origin)

            # 3. Validate scheme (only HTTP or HTTPS permitted)
            if parsed.scheme not in ("http", "https"):
                raise ValueError(
                    f"Invalid CORS origin scheme: '{origin}'. Scheme must be http or https."
                )

            # 4. Reject origins containing credentials (username or password)
            if parsed.username or parsed.password or "@" in parsed.netloc:
                raise ValueError(
                    f"Invalid CORS origin: '{origin}'. Origins must not contain credentials (username or password)."
                )

            # 5. Reject origins containing path, query, or fragment components
            if parsed.path and parsed.path != "/":
                raise ValueError(
                    f"Invalid CORS origin: '{origin}'. Origins must not include a URL path."
                )
            if parsed.query or parsed.fragment:
                raise ValueError(
                    f"Invalid CORS origin: '{origin}'. Origins must not include queries or fragments."
                )

            # 6. Validate hostname format
            hostname = parsed.hostname
            if not hostname or not HOSTNAME_REGEX.match(hostname):
                raise ValueError(
                    f"Invalid CORS origin format: '{origin}'. Hostname is malformed or missing."
                )

            # 7. Validate port when explicitly specified
            if ":" in parsed.netloc:
                port_str = parsed.netloc.rsplit(":", 1)[1]
                if not port_str.isdigit():
                    raise ValueError(
                        f"Invalid CORS origin port in '{origin}'. Port must be a numeric integer."
                    )
                port_val = int(port_str)
                if port_val <= 0 or port_val > 65535:
                    raise ValueError(
                        f"Invalid CORS origin port in '{origin}'. Port must be between 1 and 65535."
                    )

            # 8. Canonical scheme://netloc
            canonical = f"{parsed.scheme}://{parsed.netloc}"
            validated_origins.append(canonical)

        return ",".join(validated_origins)

    @model_validator(mode="after")
    def validate_security_configuration(self) -> "Settings":
        """Validate that SECRET_KEY is a 256-bit hexadecimal key with sufficient entropy."""
        is_production = self.environment.lower() in ("production", "staging", "prod")

        if is_production:
            if not self.secret_key or not self.secret_key.strip():
                raise ValueError(
                    "SECRET_KEY is mandatory in production/staging and must be a 64-character hexadecimal key "
                    "(256 bits of entropy, compatible with 'openssl rand -hex 32')."
                )

        if self.secret_key is not None:
            cleaned_key = self.secret_key.strip()

            # 1. Exact 64-character hexadecimal format check
            if not HEX_SECRET_REGEX.fullmatch(cleaned_key):
                raise ValueError(
                    "SECRET_KEY must be a 64-character hexadecimal string representing a 256-bit cryptographic key "
                    "(compatible with 'openssl rand -hex 32')."
                )

            # 2. Reject low-entropy repeated characters (e.g. 'a'*64 or '01'*32)
            if len(set(cleaned_key.lower())) < 8:
                raise ValueError(
                    "Configured SECRET_KEY has insufficient character entropy (repeated or low-diversity character sequence)."
                )

            # 3. Reject repeating block patterns (e.g. repeated 2, 4, 8, 16, 32 char slices)
            for block_size in (1, 2, 4, 8, 16, 32):
                if cleaned_key[:block_size] * (64 // block_size) == cleaned_key:
                    raise ValueError(
                        "Configured SECRET_KEY is predictable (repeating block pattern detected)."
                    )

        return self

    @property
    def cors_origins_list(self) -> list[str]:
        """Parse comma-separated CORS origins into a clean list."""
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_database_url(self) -> str | None:
        """Return explicit DATABASE_URL or construct asyncpg URL if components exist."""
        if self.database_url:
            return self.database_url
        if self.postgres_user and self.postgres_password is not None:
            return (
                f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
                f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            )
        return None


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
