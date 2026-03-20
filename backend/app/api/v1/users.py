"""Users router: CRUD operations for user management (admin-only)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_active_user
from app.core.database import get_db
from app.core.permissions import require_permissions
from app.models.user import User
from app.schemas.user import UserCreate, UserListResponse, UserResponse, UserUpdate
from app.services.user_service import UserService

router = APIRouter()


@router.post(
    "/",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_permissions("users:create"))],
)
async def create_user(
    data: UserCreate,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Create a new user. Requires ``users:create`` permission.

    Args:
        data: Validated user creation data.
        session: The async database session.
        current_user: The authenticated admin user.

    Returns:
        The newly created User.
    """
    return await UserService.create_user(session, data, current_user.id)


@router.get(
    "/",
    response_model=UserListResponse,
    dependencies=[Depends(require_permissions("users:read"))],
)
async def list_users(
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
) -> UserListResponse:
    """List users with pagination. Requires ``users:read`` permission.

    Args:
        session: The async database session.
        current_user: The authenticated user (used to scope by clinic).
        page: Page number (1-based).
        page_size: Number of results per page.

    Returns:
        Paginated list of users.
    """
    return await UserService.list_users(session, current_user.clinic_id, page, page_size)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_permissions("users:read"))],
)
async def get_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_db),
) -> User:
    """Get a single user by ID. Requires ``users:read`` permission.

    Args:
        user_id: The user's UUID.
        session: The async database session.

    Returns:
        The requested User.
    """
    return await UserService.get_user(session, user_id)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_permissions("users:update"))],
)
async def update_user(
    user_id: UUID,
    data: UserUpdate,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Update a user's fields. Requires ``users:update`` permission.

    Args:
        user_id: The user's UUID to update.
        data: Validated update data (partial).
        session: The async database session.
        current_user: The authenticated admin user.

    Returns:
        The updated User.
    """
    return await UserService.update_user(session, user_id, data, current_user.id)


@router.delete(
    "/{user_id}",
    response_model=UserResponse,
    dependencies=[Depends(require_permissions("users:delete"))],
)
async def delete_user(
    user_id: UUID,
    session: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
) -> User:
    """Soft delete a user. Requires ``users:delete`` permission.

    Args:
        user_id: The user's UUID to soft delete.
        session: The async database session.
        current_user: The authenticated admin user.

    Returns:
        The soft-deleted User (with deleted_at set).
    """
    return await UserService.soft_delete_user(session, user_id, current_user.id)
