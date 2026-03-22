from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    email: EmailStr
    password: str
    tenant_id: UUID | None = None  # None for superadmin login


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str


class LogoutRequest(BaseModel):
    refresh_token: str


class SwitchBranchRequest(BaseModel):
    branch_id: UUID


class SwitchBranchResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
