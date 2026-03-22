from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class BranchCreate(BaseModel):
    name: str
    address: str | None = None
    city: str | None = None
    phone: str | None = None
    email: str | None = None


class BranchUpdate(BaseModel):
    name: str | None = None
    address: str | None = None
    city: str | None = None
    phone: str | None = None
    email: str | None = None
    is_active: bool | None = None


class BranchResponse(BaseModel):
    id: UUID
    tenant_id: UUID
    name: str
    address: str | None = None
    city: str | None = None
    phone: str | None = None
    email: str | None = None
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}


class OfficeCreate(BaseModel):
    name: str


class OfficeUpdate(BaseModel):
    name: str | None = None
    is_active: bool | None = None


class OfficeResponse(BaseModel):
    id: UUID
    branch_id: UUID
    name: str
    is_active: bool

    model_config = {"from_attributes": True}


class BranchWithOfficesResponse(BranchResponse):
    offices: list[OfficeResponse] = []
