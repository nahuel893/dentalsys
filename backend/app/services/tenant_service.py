"""Tenant management service. Superadmin-only operations for tenant CRUD."""

from __future__ import annotations

from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import Tenant
from app.repositories.tenant_repository import TenantRepository


class TenantService:
    """Tenant management business logic.

    Handles CRUD for top-level tenant entities. Only superadmin users
    should have access to these operations.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session
        self.repo = TenantRepository(session)

    async def create_tenant(self, name: str, slug: str, **kwargs: object) -> Tenant:
        """Create a new tenant.

        Args:
            name: Display name for the tenant.
            slug: URL-safe unique identifier.
            **kwargs: Additional fields (legal_name, cuit, plan, etc.).

        Returns:
            The newly created Tenant.

        Raises:
            HTTPException: 409 if the slug is already taken.
        """
        existing = await self.repo.get_by_slug(slug)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Tenant slug already exists.",
            )

        tenant = await self.repo.create(name=name, slug=slug, **kwargs)
        await self.session.commit()
        return tenant

    async def get_tenant(self, tenant_id: UUID) -> Tenant | None:
        """Get a tenant by ID.

        Args:
            tenant_id: The tenant's UUID.

        Returns:
            The Tenant object or None if not found.
        """
        return await self.repo.get_by_id(tenant_id)

    async def get_by_slug(self, slug: str) -> Tenant | None:
        """Get a tenant by its URL-safe slug.

        Args:
            slug: The tenant's slug.

        Returns:
            The Tenant object or None if not found.
        """
        return await self.repo.get_by_slug(slug)

    async def list_tenants(
        self, skip: int = 0, limit: int = 100
    ) -> list[Tenant]:
        """List all active tenants with pagination.

        Args:
            skip: Number of records to skip.
            limit: Maximum number of records to return.

        Returns:
            List of active Tenant objects.
        """
        return await self.repo.list_active(skip=skip, limit=limit)

    async def update_tenant(self, tenant_id: UUID, **data: object) -> Tenant | None:
        """Update a tenant by ID.

        Args:
            tenant_id: The tenant's UUID to update.
            **data: Fields to update.

        Returns:
            The updated Tenant, or None if not found.
        """
        tenant = await self.repo.update(tenant_id, **data)
        if tenant is not None:
            await self.session.commit()
        return tenant

    async def soft_delete_tenant(self, tenant_id: UUID) -> Tenant | None:
        """Soft-delete a tenant by ID.

        Args:
            tenant_id: The tenant's UUID to soft-delete.

        Returns:
            The soft-deleted Tenant, or None if not found.
        """
        tenant = await self.repo.soft_delete(tenant_id)
        if tenant is not None:
            await self.session.commit()
        return tenant
