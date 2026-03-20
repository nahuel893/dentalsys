import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field

from app.models.user import RoleEnum


class UserCreate(BaseModel):
    """Schema for creating a new user."""

    email: EmailStr
    password: str = Field(min_length=8)
    full_name: str
    role: RoleEnum
    clinic_id: uuid.UUID


class UserUpdate(BaseModel):
    """Schema for updating an existing user. All fields optional."""

    email: EmailStr | None = None
    password: str | None = None
    full_name: str | None = None
    role: RoleEnum | None = None
    is_active: bool | None = None


class UserResponse(BaseModel):
    """Schema for user data in API responses."""

    model_config = {"from_attributes": True}

    id: uuid.UUID
    email: str
    full_name: str
    role: RoleEnum
    clinic_id: uuid.UUID
    is_active: bool
    created_at: datetime
    updated_at: datetime | None


class PaginationMeta(BaseModel):
    """Pagination metadata for list responses."""

    total: int
    page: int
    page_size: int


class UserListResponse(BaseModel):
    """Paginated list of users."""

    data: list[UserResponse]
    meta: PaginationMeta
