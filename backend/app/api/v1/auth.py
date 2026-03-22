"""Auth router: login, refresh, logout, switch branch, and current user info."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_tenant_context
from app.core.context import TenantContext
from app.core.database import get_db
from app.models.user import User
from app.repositories.user_branch_access_repository import UserBranchAccessRepository
from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    SwitchBranchRequest,
    SwitchBranchResponse,
    TokenResponse,
)
from app.schemas.user import BranchAccessResponse, UserMeResponse
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
async def login(
    request: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Authenticate user and return tokens."""
    auth_service = AuthService(db)
    result = await auth_service.login(
        email=request.email,
        password=request.password,
        tenant_id=request.tenant_id,
    )
    return result


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    request: RefreshRequest,
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Refresh access token."""
    auth_service = AuthService(db)
    return await auth_service.refresh(request.refresh_token)


@router.post("/logout", status_code=status.HTTP_200_OK)
async def logout(
    request: LogoutRequest,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict[str, str]:
    """Revoke refresh token."""
    auth_service = AuthService(db)
    await auth_service.logout(request.refresh_token)
    return {"detail": "Logged out successfully"}


@router.post("/switch-branch", response_model=SwitchBranchResponse)
async def switch_branch(
    request: SwitchBranchRequest,
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(get_tenant_context),
) -> dict:
    """Switch active branch. Issues new access token with updated role."""
    if ctx.is_superadmin:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Superadmin does not have branches",
        )
    auth_service = AuthService(db)
    return await auth_service.switch_branch(
        user_id=ctx.user_id,
        tenant_id=ctx.tenant_id,
        target_branch_id=request.branch_id,
    )


@router.get("/me", response_model=UserMeResponse)
async def get_me(
    db: AsyncSession = Depends(get_db),
    ctx: TenantContext = Depends(get_tenant_context),
    current_user: User = Depends(get_current_user),
) -> UserMeResponse:
    """Get current user profile with branch accesses."""
    access_repo = UserBranchAccessRepository(db)
    accesses = await access_repo.list_by_user_with_branches(current_user.id)

    # Build response
    branch_accesses = []
    active_branch = None
    for acc in accesses:
        ba = BranchAccessResponse(
            branch_id=acc.branch_id,
            branch_name=acc.branch.name if acc.branch else None,
            role=acc.role,
            is_active=acc.is_active,
        )
        branch_accesses.append(ba)
        if ctx.branch_id and acc.branch_id == ctx.branch_id:
            active_branch = ba

    return UserMeResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        tenant_id=current_user.tenant_id,
        is_active=current_user.is_active,
        created_at=current_user.created_at,
        updated_at=current_user.updated_at,
        active_branch=active_branch,
        branch_accesses=branch_accesses,
    )
