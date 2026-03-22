from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr


class BranchAccessCreate(BaseModel):
    branch_id: UUID
    role: str  # admin, dentist, receptionist, patient


class BranchAccessResponse(BaseModel):
    branch_id: UUID
    branch_name: str | None = None
    role: str
    is_active: bool = True

    model_config = {"from_attributes": True}


class UserCreate(BaseModel):
    email: EmailStr
    password: str
    full_name: str
    branch_accesses: list[BranchAccessCreate]  # Must have at least one


class UserUpdate(BaseModel):
    full_name: str | None = None
    is_active: bool | None = None
    branch_accesses: list[BranchAccessCreate] | None = None  # If provided, replaces all


class UserResponse(BaseModel):
    id: UUID
    email: str
    full_name: str
    tenant_id: UUID | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None
    branch_accesses: list[BranchAccessResponse] = []

    model_config = {"from_attributes": True}


class UserMeResponse(BaseModel):
    """Response for GET /me — includes active branch context."""

    id: UUID
    email: str
    full_name: str
    tenant_id: UUID | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None
    active_branch: BranchAccessResponse | None = None
    branch_accesses: list[BranchAccessResponse] = []

    model_config = {"from_attributes": True}


class UserListResponse(BaseModel):
    data: list[UserResponse]
    meta: dict  # {"total": int, "page": int, "page_size": int}
