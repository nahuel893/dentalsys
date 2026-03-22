"""Auth router: login, refresh, logout, and current user info."""

from __future__ import annotations

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse
from app.schemas.user import UserResponse
from app.services.auth_service import AuthService

router = APIRouter()


@router.post("/login", response_model=TokenResponse)
async def login(
    data: LoginRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Authenticate user with email + password and return JWT token pair.

    Args:
        data: Login credentials including email, password, and clinic_id.
        session: The async database session.

    Returns:
        TokenResponse with access_token and refresh_token.
    """
    return await AuthService.login(session, data.email, data.password, data.clinic_id)


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(
    data: RefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> TokenResponse:
    """Rotate refresh token and issue a new token pair.

    Args:
        data: The refresh token to rotate.
        session: The async database session.

    Returns:
        TokenResponse with new access_token and refresh_token.
    """
    return await AuthService.refresh(session, data.refresh_token)


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    data: RefreshRequest,
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Revoke the given refresh token. Idempotent.

    Args:
        data: The refresh token to revoke.
        session: The async database session.

    Returns:
        Confirmation message.
    """
    await AuthService.logout(session, data.refresh_token)
    return {"detail": "Logged out successfully"}


@router.get("/me", response_model=UserResponse)
async def get_me(
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Return the currently authenticated user's profile.

    Args:
        current_user: The authenticated user from the JWT token.

    Returns:
        The current user's data.
    """
    return current_user
