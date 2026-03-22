"""Shared FastAPI dependencies: authentication, session injection, and tenant context."""

from __future__ import annotations

from uuid import UUID

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import TenantContext
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.user import User
from app.repositories.user_repository import UserRepository

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")


async def get_current_user(
    token: str = Depends(oauth2_scheme),
    session: AsyncSession = Depends(get_db),
) -> User:
    """Decode JWT access token, load user from DB.

    Extracts ``sub``, ``tid`` (tenant_id), ``bid`` (branch_id), and ``role``
    from the JWT payload, then loads and validates the user.

    Raises 401 if:
    - Token is invalid or expired
    - User not found
    - User is inactive (is_active=False)
    - User is soft-deleted (deleted_at is not None)

    Args:
        token: The Bearer token extracted by OAuth2PasswordBearer.
        session: The async database session.

    Returns:
        The authenticated User object.

    Raises:
        HTTPException: 401 Unauthorized on any authentication failure.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise credentials_exception

    user_id_str: str | None = payload.get("sub")
    if user_id_str is None:
        raise credentials_exception

    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise credentials_exception

    # Extract tenant_id from JWT for tenant-scoped lookup
    tid_raw: str | None = payload.get("tid")
    tenant_id = UUID(tid_raw) if tid_raw else None
    repo = UserRepository(session, tenant_id)
    user = await repo.get_by_id(user_id)

    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account is inactive.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if user.deleted_at is not None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account has been deleted.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return user


async def get_current_active_user(
    current_user: User = Depends(get_current_user),
) -> User:
    """Alias/wrapper for get_current_user. Could add extra checks later.

    Args:
        current_user: The authenticated user from get_current_user.

    Returns:
        The authenticated User object.
    """
    return current_user


async def get_tenant_context(
    token: str = Depends(oauth2_scheme),
) -> TenantContext:
    """Extract tenant context from JWT without hitting the database.

    Reads the short claim names (``tid``, ``bid``, ``role``) from the
    decoded JWT payload and returns an immutable ``TenantContext``.

    This is a lightweight dependency for authorization checks that
    don't require the full user object from DB.

    Args:
        token: The Bearer token extracted by OAuth2PasswordBearer.

    Returns:
        A frozen TenantContext with user_id, tenant_id, branch_id, and role.

    Raises:
        HTTPException: 401 if the token is invalid, expired, or missing
            required claims.
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials.",
        headers={"WWW-Authenticate": "Bearer"},
    )

    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token has expired.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except jwt.InvalidTokenError:
        raise credentials_exception

    # Extract required claims
    user_id_str: str | None = payload.get("sub")
    if user_id_str is None:
        raise credentials_exception

    try:
        user_id = UUID(user_id_str)
    except ValueError:
        raise credentials_exception

    role: str | None = payload.get("role")
    if role is None:
        raise credentials_exception

    # Extract tenant/branch claims (None for superadmin)
    tid_raw: str | None = payload.get("tid")
    bid_raw: str | None = payload.get("bid")

    # Validate: non-superadmin must have tenant_id
    if tid_raw is None and role != "superadmin":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid token: missing tenant context.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    # Parse UUIDs (None stays None)
    tenant_id: UUID | None = None
    branch_id: UUID | None = None

    if tid_raw is not None:
        try:
            tenant_id = UUID(tid_raw)
        except ValueError:
            raise credentials_exception

    if bid_raw is not None:
        try:
            branch_id = UUID(bid_raw)
        except ValueError:
            raise credentials_exception

    return TenantContext(
        user_id=user_id,
        tenant_id=tenant_id,
        branch_id=branch_id,
        role=role,
    )
