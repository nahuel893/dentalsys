"""Branch and office management service. Tenant-scoped operations."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.branch import Branch, Office
from app.repositories.branch_repository import BranchRepository
from app.repositories.office_repository import OfficeRepository


class BranchService:
    """Branch management business logic.

    Instance-based service scoped to a tenant. Handles CRUD for
    branches and their offices within the tenant.
    """

    def __init__(self, session: AsyncSession, tenant_id: UUID) -> None:
        self.session = session
        self.tenant_id = tenant_id
        self.repo = BranchRepository(session, tenant_id)

    async def create_branch(self, name: str, **kwargs: object) -> Branch:
        """Create a new branch within the tenant.

        Args:
            name: Branch display name.
            **kwargs: Additional fields (address, city, phone, etc.).

        Returns:
            The newly created Branch.
        """
        branch = await self.repo.create(name=name, **kwargs)
        await self.session.commit()
        return branch

    async def get_branch(self, branch_id: UUID) -> Branch | None:
        """Get a branch by ID within the tenant scope.

        Args:
            branch_id: The branch's UUID.

        Returns:
            The Branch object or None if not found.
        """
        return await self.repo.get_by_id(branch_id)

    async def list_branches(
        self, skip: int = 0, limit: int = 100
    ) -> list[Branch]:
        """List all branches within the tenant scope with pagination.

        Args:
            skip: Number of records to skip.
            limit: Maximum number of records to return.

        Returns:
            List of Branch objects.
        """
        return await self.repo.list_by_tenant(skip=skip, limit=limit)

    async def update_branch(self, branch_id: UUID, **data: object) -> Branch | None:
        """Update a branch by ID within the tenant scope.

        Args:
            branch_id: The branch's UUID to update.
            **data: Fields to update.

        Returns:
            The updated Branch, or None if not found.
        """
        branch = await self.repo.update(branch_id, **data)
        if branch is not None:
            await self.session.commit()
        return branch

    async def soft_delete_branch(self, branch_id: UUID) -> Branch | None:
        """Soft-delete a branch by ID within the tenant scope.

        Args:
            branch_id: The branch's UUID to soft-delete.

        Returns:
            The soft-deleted Branch, or None if not found.
        """
        branch = await self.repo.soft_delete(branch_id)
        if branch is not None:
            await self.session.commit()
        return branch

    async def create_office(self, branch_id: UUID, name: str) -> Office:
        """Create a new office within a branch.

        Args:
            branch_id: The branch to add the office to.
            name: Office display name (e.g., "Sillon 1").

        Returns:
            The newly created Office.
        """
        office_repo = OfficeRepository(self.session, self.tenant_id, branch_id)
        office = await office_repo.create(name=name, is_active=True)
        await self.session.commit()
        return office

    async def list_offices(self, branch_id: UUID) -> list[Office]:
        """List all offices within a branch.

        Args:
            branch_id: The branch to list offices for.

        Returns:
            List of Office objects.
        """
        office_repo = OfficeRepository(self.session, self.tenant_id, branch_id)
        return await office_repo.list_all()
