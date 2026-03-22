from __future__ import annotations

import enum
import uuid

from sqlalchemy import Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class RoleEnum(str, enum.Enum):
    """User roles for RBAC.

    SUPERADMIN has cross-tenant access and is not tied to any tenant.
    Other roles are scoped per branch via UserBranchAccess.
    """

    SUPERADMIN = "superadmin"
    ADMIN = "admin"
    DENTIST = "dentist"
    RECEPTIONIST = "receptionist"
    PATIENT = "patient"


class User(BaseModel):
    """User model for authentication and authorization.

    Supports multitenancy via tenant_id. Email uniqueness is scoped
    per tenant (same email can exist in different tenants).
    Roles are assigned per branch through UserBranchAccess.
    Superadmin users have tenant_id=None.
    """

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", "tenant_id", name="uq_users_email_tenant"),
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    full_name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default="true",
    )
    tenant_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id"),
        nullable=True,
        index=True,
    )
    default_branch_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id"),
        nullable=True,
    )

    # Relationships
    refresh_tokens: Mapped[list[RefreshToken]] = relationship(  # noqa: F821
        "RefreshToken",
        back_populates="user",
        lazy="raise",
    )
    branch_accesses: Mapped[list[UserBranchAccess]] = relationship(  # noqa: F821
        "UserBranchAccess",
        back_populates="user",
        lazy="raise",
    )
