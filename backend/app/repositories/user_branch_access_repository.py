from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy import update as sqlalchemy_update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.user_branch_access import UserBranchAccess


class UserBranchAccessRepository:
    """Manages user-branch role assignments.

    Not tenant-scoped — accesses are looked up by user_id and branch_id
    directly. The is_active flag controls soft revocation without
    deleting the junction record.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_user_and_branch(
        self, user_id: UUID, branch_id: UUID
    ) -> UserBranchAccess | None:
        """Get the active access record for a user in a specific branch."""
        query = select(UserBranchAccess).where(
            UserBranchAccess.user_id == user_id,
            UserBranchAccess.branch_id == branch_id,
            UserBranchAccess.is_active == True,  # noqa: E712
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_by_user(self, user_id: UUID) -> list[UserBranchAccess]:
        """List all active branch accesses for a user."""
        query = select(UserBranchAccess).where(
            UserBranchAccess.user_id == user_id,
            UserBranchAccess.is_active == True,  # noqa: E712
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def list_by_user_with_branches(
        self, user_id: UUID
    ) -> list[UserBranchAccess]:
        """Load accesses with branch info (for /me endpoint).

        Uses selectinload to eagerly load the branch relationship,
        avoiding N+1 queries when iterating over accesses.
        """
        query = (
            select(UserBranchAccess)
            .where(
                UserBranchAccess.user_id == user_id,
                UserBranchAccess.is_active == True,  # noqa: E712
            )
            .options(selectinload(UserBranchAccess.branch))
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def grant_access(
        self, user_id: UUID, branch_id: UUID, role: str
    ) -> UserBranchAccess:
        """Grant a user access to a branch with a specific role.

        Creates a new UserBranchAccess record. Does NOT commit.
        """
        access = UserBranchAccess(user_id=user_id, branch_id=branch_id, role=role)
        self.session.add(access)
        await self.session.flush()
        return access

    async def revoke_access(self, user_id: UUID, branch_id: UUID) -> bool:
        """Revoke a user's access to a specific branch.

        Returns True if access was found and revoked, False if not found.
        """
        access = await self.get_by_user_and_branch(user_id, branch_id)
        if access is None:
            return False
        access.is_active = False
        await self.session.flush()
        return True

    async def revoke_all_for_user(self, user_id: UUID) -> int:
        """Revoke all branch accesses for a user (used on soft delete).

        Returns the number of accesses revoked.
        """
        query = (
            sqlalchemy_update(UserBranchAccess)
            .where(
                UserBranchAccess.user_id == user_id,
                UserBranchAccess.is_active == True,  # noqa: E712
            )
            .values(is_active=False)
        )
        result = await self.session.execute(query)
        return result.rowcount
