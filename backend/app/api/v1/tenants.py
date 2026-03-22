"""Tenants router: CRUD operations for tenant management (superadmin-only)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import TenantContext
from app.core.database import get_db
from app.core.permissions import require_roles
from app.schemas.tenant import TenantCreate, TenantResponse, TenantUpdate
from app.services.tenant_service import TenantService

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.post("/", response_model=TenantResponse, status_code=status.HTTP_201_CREATED)
async def create_tenant(
    request: TenantCreate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["superadmin"])),
) -> TenantResponse:
    """Create a new tenant. Superadmin only."""
    service = TenantService(db)
    tenant = await service.create_tenant(
        name=request.name,
        slug=request.slug,
        legal_name=request.legal_name,
        cuit=request.cuit,
        plan=request.plan,
    )
    return TenantResponse.model_validate(tenant)


@router.get("/", response_model=list[TenantResponse])
async def list_tenants(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["superadmin"])),
) -> list[TenantResponse]:
    """List all active tenants. Superadmin only."""
    service = TenantService(db)
    tenants = await service.list_tenants(skip=skip, limit=limit)
    return [TenantResponse.model_validate(t) for t in tenants]


@router.get("/{tenant_id}", response_model=TenantResponse)
async def get_tenant(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["superadmin"])),
) -> TenantResponse:
    """Get a tenant by ID. Superadmin only."""
    service = TenantService(db)
    tenant = await service.get_tenant(tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return TenantResponse.model_validate(tenant)


@router.put("/{tenant_id}", response_model=TenantResponse)
async def update_tenant(
    tenant_id: UUID,
    request: TenantUpdate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["superadmin"])),
) -> TenantResponse:
    """Update a tenant by ID. Superadmin only."""
    service = TenantService(db)
    update_data = request.model_dump(exclude_unset=True)
    tenant = await service.update_tenant(tenant_id, **update_data)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return TenantResponse.model_validate(tenant)


@router.delete("/{tenant_id}", status_code=status.HTTP_200_OK)
async def delete_tenant(
    tenant_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["superadmin"])),
) -> dict[str, str]:
    """Soft-delete a tenant. Superadmin only."""
    service = TenantService(db)
    tenant = await service.soft_delete_tenant(tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant not found")
    return {"detail": "Tenant deactivated successfully"}
