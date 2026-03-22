from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, TypeVar
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.base import BaseModel

T = TypeVar("T", bound=BaseModel)


class BaseRepository:
    """Base repository with automatic tenant_id filtering.

    Provides standard CRUD operations scoped to a tenant. Superadmin
    users (tenant_id=None) bypass the tenant filter and see all records.
    Subclasses must set `model` to the SQLAlchemy model class.
    """

    model: type[BaseModel]

    def __init__(self, session: AsyncSession, tenant_id: UUID | None) -> None:
        self.session = session
        self.tenant_id = tenant_id

    def _base_query(self) -> Any:
        """Build base query with tenant filter and soft-delete exclusion.

        Superadmin (tenant_id=None) skips the tenant filter.
        """
        query = select(self.model).where(self.model.deleted_at.is_(None))
        if self.tenant_id is not None:
            query = query.where(self.model.tenant_id == self.tenant_id)
        return query

    async def get_by_id(self, id: UUID) -> BaseModel | None:
        """Get a single record by ID within the tenant scope."""
        query = self._base_query().where(self.model.id == id)
        result = await self.session.execute(query)
        return result.scalar_one_or_none()

    async def list_all(self, **filters: Any) -> list[BaseModel]:
        """List all records matching optional filters within the tenant scope."""
        query = self._base_query()
        for key, value in filters.items():
            if value is not None:
                query = query.where(getattr(self.model, key) == value)
        result = await self.session.execute(query)
        return list(result.scalars().all())

    async def create(self, **data: Any) -> BaseModel:
        """Create a new record, auto-injecting tenant_id. Does NOT commit."""
        if self.tenant_id is not None and hasattr(self.model, "tenant_id"):
            data["tenant_id"] = self.tenant_id
        obj = self.model(**data)
        self.session.add(obj)
        await self.session.flush()
        return obj

    async def update(self, id: UUID, **data: Any) -> BaseModel | None:
        """Update a record by ID. Returns None if not found. Does NOT commit."""
        obj = await self.get_by_id(id)
        if obj is None:
            return None
        for key, value in data.items():
            setattr(obj, key, value)
        await self.session.flush()
        return obj

    async def soft_delete(self, id: UUID) -> BaseModel | None:
        """Soft-delete a record by ID. Returns None if not found. Does NOT commit."""
        obj = await self.get_by_id(id)
        if obj is None:
            return None
        obj.deleted_at = datetime.now(UTC)
        await self.session.flush()
        return obj


class BranchScopedRepository(BaseRepository):
    """Repository with automatic tenant_id + branch_id filtering.

    Extends BaseRepository to also filter by branch_id. Used for
    models that are scoped to a specific branch (appointments,
    clinical records, etc.).
    """

    def __init__(
        self, session: AsyncSession, tenant_id: UUID | None, branch_id: UUID
    ) -> None:
        super().__init__(session, tenant_id)
        self.branch_id = branch_id

    def _base_query(self) -> Any:
        """Build base query with tenant + branch filters.

        Superadmin (tenant_id=None) bypasses the branch filter.
        """
        query = super()._base_query()
        if self.tenant_id is not None:
            query = query.where(self.model.branch_id == self.branch_id)
        return query

    async def create(self, **data: Any) -> BaseModel:
        """Create a new record, auto-injecting branch_id. Does NOT commit."""
        data["branch_id"] = self.branch_id
        return await super().create(**data)
