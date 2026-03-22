"""Security utilities: password hashing, JWT management, and token helpers."""

from __future__ import annotations

import asyncio
import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import bcrypt
import jwt

from app.core.config import get_settings


def _hash_password_sync(password: str) -> str:
    """Synchronous bcrypt hash."""
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def _verify_password_sync(plain_password: str, hashed_password: str) -> bool:
    """Synchronous bcrypt verify."""
    return bcrypt.checkpw(plain_password.encode(), hashed_password.encode())


async def hash_password(password: str) -> str:
    """Hash password using bcrypt via asyncio.to_thread to avoid blocking.

    Args:
        password: The plain-text password to hash.

    Returns:
        The bcrypt hashed password string.
    """
    return await asyncio.to_thread(_hash_password_sync, password)


async def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against a bcrypt hash.

    Uses asyncio.to_thread to avoid blocking the event loop since
    bcrypt verification is CPU-intensive.

    Args:
        plain_password: The plain-text password to verify.
        hashed_password: The bcrypt hash to verify against.

    Returns:
        True if the password matches, False otherwise.
    """
    return await asyncio.to_thread(_verify_password_sync, plain_password, hashed_password)


def create_access_token(
    sub: str,
    tenant_id: str | None,
    branch_id: str | None,
    role: str,
    expires_delta: timedelta | None = None,
) -> str:
    """Create a JWT access token with HS256 algorithm.

    Uses short claim names (``tid``, ``bid``) to keep token size small.

    Args:
        sub: The subject (user ID) for the token.
        tenant_id: The tenant ID (None for superadmin).
        branch_id: The branch ID (None for superadmin or no branch selected).
        role: The user's role for the current branch/context.
        expires_delta: Optional custom expiration delta. Defaults to
            ACCESS_TOKEN_EXPIRE_MINUTES from settings.

    Returns:
        The encoded JWT string.
    """
    settings = get_settings()
    now = datetime.now(UTC)

    if expires_delta is None:
        expires_delta = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    payload: dict[str, str | float | None] = {
        "sub": sub,
        "tid": tenant_id,
        "bid": branch_id,
        "role": role,
        "exp": now + expires_delta,
        "iat": now,
        "jti": str(uuid.uuid4()),
    }

    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> dict:
    """Decode and validate a JWT access token.

    Args:
        token: The encoded JWT string.

    Returns:
        The decoded payload as a dictionary.

    Raises:
        jwt.ExpiredSignatureError: If the token has expired.
        jwt.InvalidTokenError: If the token is invalid.
    """
    settings = get_settings()
    return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])


def create_refresh_token() -> str:
    """Generate a cryptographically secure random refresh token.

    Returns:
        A URL-safe random string (43 characters).
    """
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    """SHA-256 hash a token for secure DB storage.

    Refresh tokens are stored hashed so that a database leak does not
    compromise active sessions.

    Args:
        token: The raw token string to hash.

    Returns:
        The hex digest of the SHA-256 hash.
    """
    return hashlib.sha256(token.encode()).hexdigest()
