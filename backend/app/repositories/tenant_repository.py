from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.tenant import Tenant


class TenantRepository:
    """Tenant CRUD. NOT tenant-scoped (tenants are top-level entities).

    Tenants are the root of the multitenancy hierarchy. They are not
    filtered by tenant_id — each tenant is accessed directly by its
    own ID or slug.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_id(self, id: UUID) -> Tenant | None:
        """Get a tenant by ID, excluding soft-deleted."""
        query = select(Tenant).where(Tenant.id == id, Tenant.deleted_at.is_(None))
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def get_by_slug(self, slug: str) -> Tenant | None:
        """Get a tenant by its URL-safe slug, excluding soft-deleted."""
        query = select(Tenant).where(Tenant.slug == slug, Tenant.deleted_at.is_(None))
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_active(self, skip: int = 0, limit: int = 100) -> list[Tenant]:
        """List all active tenants with pagination."""
        query = (
            select(Tenant)
            .where(Tenant.deleted_at.is_(None), Tenant.is_active.is_(True))
            .order_by(Tenant.created_at)
            .offset(skip)
            .limit(limit)
        )
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def create(self, **data: object) -> Tenant:
        """Create a new tenant. Does NOT commit — caller controls transaction."""
        tenant = Tenant(**data)
        self.session.add(tenant)
        await self.session.flush()
        return tenant

    async def update(self, id: UUID, **data: object) -> Tenant | None:
        """Update a tenant by ID. Returns None if not found. Does NOT commit."""
        tenant = await self.get_by_id(id)
        if tenant is None:
            return None
        for key, value in data.items():
            setattr(tenant, key, value)
        await self.session.flush()
        return tenant

    async def soft_delete(self, id: UUID) -> Tenant | None:
        """Soft-delete a tenant by ID. Returns None if not found. Does NOT commit."""
        tenant = await self.get_by_id(id)
        if tenant is None:
            return None
        tenant.deleted_at = datetime.now(UTC)
        await self.session.flush()
        return tenant
