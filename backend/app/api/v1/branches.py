"""Branches router: CRUD for branches and nested offices (admin/superadmin)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.context import TenantContext
from app.core.database import get_db
from app.core.permissions import require_permissions, require_roles
from app.schemas.branch import (
    BranchCreate,
    BranchResponse,
    BranchUpdate,
    BranchWithOfficesResponse,
    OfficeCreate,
    OfficeResponse,
)
from app.services.branch_service import BranchService

router = APIRouter(prefix="/branches", tags=["branches"])


# ---------------------------------------------------------------------------
# Branch CRUD
# ---------------------------------------------------------------------------


@router.post("/", response_model=BranchResponse, status_code=status.HTTP_201_CREATED)
async def create_branch(
    request: BranchCreate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["admin", "superadmin"])),
) -> BranchResponse:
    """Create a new branch within the current tenant."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Superadmin must specify a tenant context to create branches.",
        )
    service = BranchService(db, ctx.tenant_id)
    branch = await service.create_branch(
        name=request.name,
        address=request.address,
        city=request.city,
        phone=request.phone,
        email=request.email,
    )
    return BranchResponse.model_validate(branch)


@router.get("/", response_model=list[BranchResponse])
async def list_branches(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("branches:read")),
) -> list[BranchResponse]:
    """List all branches within the current tenant."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    service = BranchService(db, ctx.tenant_id)
    branches = await service.list_branches(skip=skip, limit=limit)
    return [BranchResponse.model_validate(b) for b in branches]


@router.get("/{branch_id}", response_model=BranchWithOfficesResponse)
async def get_branch(
    branch_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("branches:read")),
) -> BranchWithOfficesResponse:
    """Get a branch by ID with its offices."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    service = BranchService(db, ctx.tenant_id)
    branch = await service.get_branch(branch_id)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    # Load offices for the response
    offices = await service.list_offices(branch_id)
    office_responses = [OfficeResponse.model_validate(o) for o in offices]
    return BranchWithOfficesResponse(
        id=branch.id,
        tenant_id=branch.tenant_id,
        name=branch.name,
        address=branch.address,
        city=branch.city,
        phone=branch.phone,
        email=branch.email,
        is_active=branch.is_active,
        created_at=branch.created_at,
        updated_at=branch.updated_at,
        offices=office_responses,
    )


@router.put("/{branch_id}", response_model=BranchResponse)
async def update_branch(
    branch_id: UUID,
    request: BranchUpdate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["admin", "superadmin"])),
) -> BranchResponse:
    """Update a branch by ID."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    service = BranchService(db, ctx.tenant_id)
    update_data = request.model_dump(exclude_unset=True)
    branch = await service.update_branch(branch_id, **update_data)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    return BranchResponse.model_validate(branch)


@router.delete("/{branch_id}", status_code=status.HTTP_200_OK)
async def delete_branch(
    branch_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["admin", "superadmin"])),
) -> dict[str, str]:
    """Soft-delete a branch."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    service = BranchService(db, ctx.tenant_id)
    branch = await service.soft_delete_branch(branch_id)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    return {"detail": "Branch deactivated successfully"}


# ---------------------------------------------------------------------------
# Nested office endpoints
# ---------------------------------------------------------------------------


@router.post(
    "/{branch_id}/offices",
    response_model=OfficeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_office(
    branch_id: UUID,
    request: OfficeCreate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["admin", "superadmin"])),
) -> OfficeResponse:
    """Create a new office within a branch."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    # Verify the branch exists within the tenant
    service = BranchService(db, ctx.tenant_id)
    branch = await service.get_branch(branch_id)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    office = await service.create_office(branch_id, name=request.name)
    return OfficeResponse.model_validate(office)


@router.get("/{branch_id}/offices", response_model=list[OfficeResponse])
async def list_offices(
    branch_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("branches:read")),
) -> list[OfficeResponse]:
    """List all offices within a branch."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    service = BranchService(db, ctx.tenant_id)
    branch = await service.get_branch(branch_id)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    offices = await service.list_offices(branch_id)
    return [OfficeResponse.model_validate(o) for o in offices]


@router.delete("/{branch_id}/offices/{office_id}", status_code=status.HTTP_200_OK)
async def delete_office(
    branch_id: UUID,
    office_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_roles(["admin", "superadmin"])),
) -> dict[str, str]:
    """Deactivate an office within a branch."""
    if ctx.tenant_id is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Tenant context required.",
        )
    service = BranchService(db, ctx.tenant_id)
    branch = await service.get_branch(branch_id)
    if branch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Branch not found")
    # Use the office repository to soft-delete
    from app.repositories.office_repository import OfficeRepository

    office_repo = OfficeRepository(db, ctx.tenant_id, branch_id)
    office = await office_repo.get_by_id(office_id)
    if office is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Office not found")
    office.is_active = False
    await db.flush()
    await db.commit()
    return {"detail": "Office deactivated successfully"}
