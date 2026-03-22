"""Users router: CRUD operations for user management (admin-only)."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_tenant_context
from app.core.context import TenantContext
from app.core.database import get_db
from app.core.permissions import require_permissions
from app.repositories.user_branch_access_repository import UserBranchAccessRepository
from app.schemas.user import (
    BranchAccessResponse,
    UserCreate,
    UserListResponse,
    UserResponse,
    UserUpdate,
)
from app.services.user_service import UserService

router = APIRouter(prefix="/users", tags=["users"])


@router.post("/", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
async def create_user(
    request: UserCreate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("users:create")),
) -> UserResponse:
    """Create a new user within the admin's tenant."""
    service = UserService(db, ctx.tenant_id)
    user = await service.create_user(
        email=request.email,
        password=request.password,
        full_name=request.full_name,
        branch_accesses=[ba.model_dump() for ba in request.branch_accesses],
    )
    # Load branch accesses for response
    access_repo = UserBranchAccessRepository(db)
    accesses = await access_repo.list_by_user_with_branches(user.id)
    return _build_user_response(user, accesses)


@router.get("/", response_model=UserListResponse)
async def list_users(
    skip: int = 0,
    limit: int = 100,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("users:read")),
) -> UserListResponse:
    """List users in the current tenant."""
    service = UserService(db, ctx.tenant_id)
    users, total = await service.list_users(skip=skip, limit=limit)
    # Build response with branch accesses
    access_repo = UserBranchAccessRepository(db)
    user_responses = []
    for user in users:
        accesses = await access_repo.list_by_user_with_branches(user.id)
        user_responses.append(_build_user_response(user, accesses))
    return UserListResponse(
        data=user_responses,
        meta={"total": total, "page": skip // limit + 1 if limit else 1, "page_size": limit},
    )


@router.get("/{user_id}", response_model=UserResponse)
async def get_user(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("users:read")),
) -> UserResponse:
    """Get a user by ID within the current tenant."""
    service = UserService(db, ctx.tenant_id)
    user = await service.get_user(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    access_repo = UserBranchAccessRepository(db)
    accesses = await access_repo.list_by_user_with_branches(user.id)
    return _build_user_response(user, accesses)


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: UUID,
    request: UserUpdate,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("users:update")),
) -> UserResponse:
    """Update a user within the current tenant."""
    update_data = request.model_dump(exclude_unset=True)
    if "branch_accesses" in update_data and update_data["branch_accesses"] is not None:
        update_data["branch_accesses"] = [
            ba.model_dump() if hasattr(ba, "model_dump") else ba
            for ba in request.branch_accesses
        ]
    service = UserService(db, ctx.tenant_id)
    user = await service.update_user(user_id, **update_data)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    access_repo = UserBranchAccessRepository(db)
    accesses = await access_repo.list_by_user_with_branches(user.id)
    return _build_user_response(user, accesses)


@router.delete("/{user_id}", status_code=status.HTTP_200_OK)
async def delete_user(
    user_id: UUID,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(require_permissions("users:delete")),
) -> dict[str, str]:
    """Soft-delete a user."""
    if user_id == ctx.user_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Cannot delete your own account",
        )
    service = UserService(db, ctx.tenant_id)
    user = await service.soft_delete(user_id)
    if user is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
    return {"detail": "User deactivated successfully"}


def _build_user_response(user, accesses) -> UserResponse:
    """Build a UserResponse with branch access details."""
    branch_access_list = [
        BranchAccessResponse(
            branch_id=acc.branch_id,
            branch_name=acc.branch.name if hasattr(acc, "branch") and acc.branch else None,
            role=acc.role,
            is_active=acc.is_active,
        )
        for acc in accesses
    ]
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        tenant_id=user.tenant_id,
        is_active=user.is_active,
        created_at=user.created_at,
        updated_at=user.updated_at,
        branch_accesses=branch_access_list,
    )
