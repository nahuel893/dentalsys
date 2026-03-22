from __future__ import annotations

from app.schemas.auth import (
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    SwitchBranchRequest,
    SwitchBranchResponse,
    TokenResponse,
)
from app.schemas.branch import (
    BranchCreate,
    BranchResponse,
    BranchUpdate,
    BranchWithOfficesResponse,
    OfficeCreate,
    OfficeResponse,
    OfficeUpdate,
)
from app.schemas.tenant import (
    TenantCreate,
    TenantResponse,
    TenantUpdate,
)
from app.schemas.user import (
    BranchAccessCreate,
    BranchAccessResponse,
    UserCreate,
    UserListResponse,
    UserMeResponse,
    UserResponse,
    UserUpdate,
)

__all__ = [
    # auth
    "LoginRequest",
    "LogoutRequest",
    "RefreshRequest",
    "SwitchBranchRequest",
    "SwitchBranchResponse",
    "TokenResponse",
    # branch
    "BranchCreate",
    "BranchResponse",
    "BranchUpdate",
    "BranchWithOfficesResponse",
    "OfficeCreate",
    "OfficeResponse",
    "OfficeUpdate",
    # tenant
    "TenantCreate",
    "TenantResponse",
    "TenantUpdate",
    # user
    "BranchAccessCreate",
    "BranchAccessResponse",
    "UserCreate",
    "UserListResponse",
    "UserMeResponse",
    "UserResponse",
    "UserUpdate",
]
