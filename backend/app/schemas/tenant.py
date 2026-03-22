from __future__ import annotations

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class TenantCreate(BaseModel):
    name: str
    slug: str
    legal_name: str | None = None
    cuit: str | None = None
    plan: str = "free"


class TenantUpdate(BaseModel):
    name: str | None = None
    legal_name: str | None = None
    cuit: str | None = None
    is_active: bool | None = None
    plan: str | None = None


class TenantResponse(BaseModel):
    id: UUID
    name: str
    slug: str
    legal_name: str | None = None
    cuit: str | None = None
    plan: str
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None

    model_config = {"from_attributes": True}
