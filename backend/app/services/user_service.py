"""User management service. Admin-only operations for CRUD on users."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User
from app.repositories.token_repository import TokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.user import (
    PaginationMeta,
    UserCreate,
    UserListResponse,
    UserResponse,
    UserUpdate,
)
from app.services.audit_service import AuditService


class UserService:
    """User management service. Admin-only operations."""

    @staticmethod
    async def create_user(
        session: AsyncSession,
        data: UserCreate,
        current_user_id: UUID,
    ) -> User:
        """Create a new user.

        1. Check email uniqueness within clinic
        2. Hash password (async)
        3. Create user via repository
        4. Log to audit (INSERT, users)
        5. Commit

        Args:
            session: The async database session.
            data: Validated user creation data.
            current_user_id: ID of the admin performing the action.

        Returns:
            The newly created User.

        Raises:
            HTTPException: 409 if email already exists in the clinic.
        """
        existing = await UserRepository.get_by_email(session, data.email, data.clinic_id)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A user with this email already exists in this clinic.",
            )

        hashed_pw = await hash_password(data.password)

        user = await UserRepository.create(
            session,
            email=data.email,
            hashed_password=hashed_pw,
            full_name=data.full_name,
            role=data.role,
            clinic_id=data.clinic_id,
        )

        await AuditService.log_action(
            session=session,
            user_id=current_user_id,
            action="INSERT",
            table_name="users",
            record_id=user.id,
            new_values={
                "email": data.email,
                "full_name": data.full_name,
                "role": data.role.value,
                "clinic_id": str(data.clinic_id),
            },
        )

        await session.commit()
        return user

    @staticmethod
    async def list_users(
        session: AsyncSession,
        clinic_id: UUID,
        page: int = 1,
        page_size: int = 20,
    ) -> UserListResponse:
        """List users with pagination.

        Args:
            session: The async database session.
            clinic_id: Filter users by clinic.
            page: Page number (1-based).
            page_size: Number of results per page.

        Returns:
            UserListResponse with paginated data and metadata.
        """
        skip = (page - 1) * page_size
        users, total = await UserRepository.list_users(
            session, clinic_id, skip=skip, limit=page_size
        )

        return UserListResponse(
            data=[UserResponse.model_validate(u) for u in users],
            meta=PaginationMeta(total=total, page=page, page_size=page_size),
        )

    @staticmethod
    async def get_user(session: AsyncSession, user_id: UUID) -> User:
        """Get a single user by ID.

        Args:
            session: The async database session.
            user_id: The user's UUID.

        Returns:
            The User object.

        Raises:
            HTTPException: 404 if user not found.
        """
        user = await UserRepository.get_by_id(session, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )
        return user

    @staticmethod
    async def update_user(
        session: AsyncSession,
        user_id: UUID,
        data: UserUpdate,
        current_user_id: UUID,
    ) -> User:
        """Update user fields.

        1. Get existing user (404 if not found)
        2. Capture old values for audit
        3. If password in update data, hash it
        4. Update via repository
        5. Log to audit (UPDATE, with old/new values)
        6. Commit

        Args:
            session: The async database session.
            user_id: The user's UUID to update.
            data: Validated update data (only set fields are applied).
            current_user_id: ID of the admin performing the action.

        Returns:
            The updated User.

        Raises:
            HTTPException: 404 if user not found.
        """
        user = await UserRepository.get_by_id(session, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        # Build update kwargs and track old/new for audit
        update_data = data.model_dump(exclude_unset=True)
        if not update_data:
            return user

        old_values: dict[str, object] = {}
        new_values: dict[str, object] = {}

        for field, value in update_data.items():
            old_values[field] = getattr(user, field) if field != "password" else "***"

            if field == "password":
                new_values[field] = "***"
            elif field == "role":
                new_values[field] = value.value if hasattr(value, "value") else value
            else:
                new_values[field] = value

        # Hash password if being updated
        kwargs = {}
        for field, value in update_data.items():
            if field == "password":
                kwargs["hashed_password"] = await hash_password(value)
            else:
                kwargs[field] = value

        user = await UserRepository.update(session, user, **kwargs)

        # Serialize old_values role for JSON compatibility
        for key, val in old_values.items():
            if hasattr(val, "value"):
                old_values[key] = val.value

        await AuditService.log_action(
            session=session,
            user_id=current_user_id,
            action="UPDATE",
            table_name="users",
            record_id=user.id,
            old_values=old_values,
            new_values=new_values,
        )

        await session.commit()
        return user

    @staticmethod
    async def soft_delete_user(
        session: AsyncSession,
        user_id: UUID,
        current_user_id: UUID,
    ) -> User:
        """Soft delete a user and revoke all their refresh tokens.

        1. Get user (404 if not found)
        2. Soft delete via repository
        3. Revoke all refresh tokens for this user
        4. Log to audit (DELETE)
        5. Commit

        Args:
            session: The async database session.
            user_id: The user's UUID to soft delete.
            current_user_id: ID of the admin performing the action.

        Returns:
            The soft-deleted User (with deleted_at set).

        Raises:
            HTTPException: 404 if user not found.
        """
        user = await UserRepository.get_by_id(session, user_id)
        if user is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found.",
            )

        user = await UserRepository.soft_delete(session, user)
        await TokenRepository.revoke_all_for_user(session, user_id)

        await AuditService.log_action(
            session=session,
            user_id=current_user_id,
            action="DELETE",
            table_name="users",
            record_id=user.id,
            old_values={
                "email": user.email,
                "full_name": user.full_name,
                "role": user.role.value,
                "is_active": user.is_active,
            },
        )

        await session.commit()
        return user
