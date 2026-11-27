"""Set a password for an existing local development user without storing plaintext."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import sys
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import get_settings  # noqa: E402
from app.core.security import hash_password, validate_password_strength  # noqa: E402


def read_password() -> str:
    password = getpass.getpass("New password (input hidden): ")
    confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        raise ValueError("Passwords do not match.")
    if not validate_password_strength(password):
        raise ValueError("Use at least 12 characters with upper/lowercase and a digit or symbol.")
    return password


async def set_password(email: str, password: str) -> None:
    settings = get_settings()
    if settings.environment.lower() in {"production", "prod", "staging"}:
        raise RuntimeError("This local password utility cannot run in production or staging.")
    if not settings.effective_database_url:
        raise RuntimeError("DATABASE_URL is not configured.")

    engine = create_async_engine(settings.effective_database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            result = await connection.execute(
                text(
                    "UPDATE users SET hashed_password = :password_hash "
                    "WHERE lower(email) = lower(:email) AND is_active IS TRUE"
                ),
                {"password_hash": hash_password(password), "email": email.strip()},
            )
            if result.rowcount != 1:
                raise LookupError("No single active user matched that email; no password was changed.")
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("email", help="Email of an existing active local user")
    args = parser.parse_args()

    try:
        password = read_password()
        asyncio.run(set_password(args.email, password))
    except (ValueError, LookupError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print("Password updated for the active local user.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
