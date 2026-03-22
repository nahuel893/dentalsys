from __future__ import annotations

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload

from app.models.user import User
from app.models.user_branch_access import UserBranchAccess
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository):
    """Repository for User data access, tenant-scoped.

    Extends BaseRepository for automatic tenant filtering and soft-delete
    exclusion. All queries are scoped to the current tenant unless the
    caller is a superadmin (tenant_id=None).
    """

    model = User

    async def get_by_email(self, email: str) -> User | None:
        """Get user by email within the tenant scope, excluding soft-deleted."""
        query = self._base_query().where(User.email == email)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_users(
        self,
        skip: int = 0,
        limit: int = 20,
    ) -> tuple[list[User], int]:
        """List users with pagination within the tenant scope.

        Returns (users, total_count).
        """
        base_query = self._base_query()

        # Count query
        count_stmt = select(func.count()).select_from(base_query.subquery())
        total = await self.session.execute(count_stmt)
        total_count: int = total.scalar_one()

        # Data query
        data_stmt = base_query.order_by(User.created_at).offset(skip).limit(limit)
        result = await self.session.execute(data_stmt)
        users = list(result.scalars().all())

        return users, total_count

    async def get_with_branch_accesses(self, user_id: UUID) -> User | None:
        """Load user with eagerly loaded UserBranchAccess entries.

        Uses selectinload to avoid N+1 queries when accessing
        user.branch_accesses after the session is closed.
        """
        query = (
            self._base_query()
            .where(User.id == user_id)
            .options(selectinload(User.branch_accesses))
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
