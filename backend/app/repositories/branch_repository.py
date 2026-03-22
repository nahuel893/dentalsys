from __future__ import annotations

from uuid import UUID

from sqlalchemy.orm import selectinload

from app.models.branch import Branch
from app.repositories.base import BaseRepository


class BranchRepository(BaseRepository):
    """Branch CRUD, tenant-scoped.

    Branches belong to a tenant and are automatically filtered by
    tenant_id via BaseRepository. Provides additional methods for
    listing and eager-loading offices.
    """

    model = Branch

    async def list_by_tenant(self, skip: int = 0, limit: int = 100) -> list[Branch]:
        """List all branches within the tenant scope with pagination."""
        query = self._base_query().order_by(Branch.created_at).offset(skip).limit(limit)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def get_with_offices(self, id: UUID) -> Branch | None:
        """Get a branch by ID with eagerly loaded offices.

        Uses selectinload to avoid N+1 queries when accessing
        branch.offices after the query.
        """
        query = (
            self._base_query()
            .where(Branch.id == id)
            .options(selectinload(Branch.offices))
        )
        result = await self.session.execute(query)
        return result.scalar_one_or_none()
