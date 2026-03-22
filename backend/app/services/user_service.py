"""User management service. Admin-only operations for CRUD on users."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import hash_password
from app.models.user import User
from app.repositories.token_repository import TokenRepository
from app.repositories.user_branch_access_repository import UserBranchAccessRepository
from app.repositories.user_repository import UserRepository
from app.services.audit_service import AuditService


class UserService:
    """User management business logic.

    Instance-based service scoped to a tenant. Handles user CRUD,
    branch access management, and cascading side-effects (audit,
    token revocation on delete).
    """

    def __init__(self, session: AsyncSession, tenant_id: UUID | None) -> None:
        self.session = session
        self.tenant_id = tenant_id
        self.user_repo = UserRepository(session, tenant_id)
        self.access_repo = UserBranchAccessRepository(session)

    async def create_user(
        self,
        email: str,
        password: str,
        full_name: str,
        branch_accesses: list[dict],
    ) -> User:
        """Create a new user with branch access entries.

        Args:
            email: User email (must be unique within tenant).
            password: Plain-text password (will be hashed).
            full_name: User's full name.
            branch_accesses: List of dicts with ``branch_id`` (UUID) and
                ``role`` (str) keys.

        Returns:
            The newly created User.

        Raises:
            HTTPException: 409 if email already exists in this tenant.
        """
        existing = await self.user_repo.get_by_email(email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already registered in this tenant.",
            )

        hashed = await hash_password(password)
        user = await self.user_repo.create(
            email=email,
            hashed_password=hashed,
            full_name=full_name,
            is_active=True,
        )

        # Create branch access entries
        for ba in branch_accesses:
            await self.access_repo.grant_access(
                user_id=user.id,
                branch_id=ba["branch_id"],
                role=ba["role"],
            )

        # Set default branch to first access
        if branch_accesses:
            user.default_branch_id = branch_accesses[0]["branch_id"]
            await self.session.flush()

        # Audit
        await AuditService.log_action(
            session=self.session,
            user_id=user.id,
            action="INSERT",
            table_name="users",
            record_id=user.id,
            new_values={"email": email, "full_name": full_name},
            tenant_id=self.tenant_id,
            branch_id=None,
        )

        await self.session.commit()
        return user

    async def get_user(self, user_id: UUID) -> User | None:
        """Get a single user by ID within the tenant scope.

        Args:
            user_id: The user's UUID.

        Returns:
            The User object or None if not found.
        """
        return await self.user_repo.get_by_id(user_id)

    async def list_users(
        self, skip: int = 0, limit: int = 100
    ) -> tuple[list[User], int]:
        """List users with pagination within the tenant scope.

        Args:
            skip: Number of records to skip.
            limit: Maximum number of records to return.

        Returns:
            Tuple of (users list, total count).
        """
        return await self.user_repo.list_users(skip=skip, limit=limit)

    async def update_user(self, user_id: UUID, **data: object) -> User | None:
        """Update user fields and optionally replace branch accesses.

        If ``branch_accesses`` is included in data, all existing accesses
        are revoked and replaced with the new list.

        Args:
            user_id: The user's UUID to update.
            **data: Fields to update. May include ``branch_accesses``
                (list of dicts with ``branch_id`` and ``role``).

        Returns:
            The updated User, or None if not found.
        """
        # Extract branch_accesses if provided (not a model field)
        branch_accesses = data.pop("branch_accesses", None)

        old_user = await self.user_repo.get_by_id(user_id)
        if old_user is None:
            return None

        # Capture old values for audit
        old_values: dict[str, str | None] = {}
        new_values: dict[str, str | None] = {}
        for key, value in data.items():
            old_val = getattr(old_user, key, None)
            if old_val != value:
                old_values[key] = str(old_val) if old_val is not None else None
                new_values[key] = str(value) if value is not None else None

        user = await self.user_repo.update(user_id, **data)

        # Handle branch access updates if provided
        if branch_accesses is not None:
            await self.access_repo.revoke_all_for_user(user_id)
            for ba in branch_accesses:
                await self.access_repo.grant_access(
                    user_id=user_id,
                    branch_id=ba["branch_id"],
                    role=ba["role"],
                )

        if old_values:
            await AuditService.log_action(
                session=self.session,
                user_id=user_id,
                action="UPDATE",
                table_name="users",
                record_id=user_id,
                old_values=old_values,
                new_values=new_values,
                tenant_id=self.tenant_id,
                branch_id=None,
            )

        await self.session.commit()
        return user

    async def soft_delete(self, user_id: UUID) -> User | None:
        """Soft-delete a user and cascade: revoke branch accesses and tokens.

        Args:
            user_id: The user's UUID to soft-delete.

        Returns:
            The soft-deleted User, or None if not found.
        """
        user = await self.user_repo.soft_delete(user_id)
        if user is None:
            return None

        # Revoke all branch accesses
        await self.access_repo.revoke_all_for_user(user_id)

        # Revoke all refresh tokens
        await TokenRepository.revoke_all_for_user(self.session, user_id)

        await AuditService.log_action(
            session=self.session,
            user_id=user_id,
            action="DELETE",
            table_name="users",
            record_id=user_id,
            tenant_id=self.tenant_id,
            branch_id=None,
        )

        await self.session.commit()
        return user
