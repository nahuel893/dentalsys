from __future__ import annotations

import uuid

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class Branch(BaseModel):
    """Branch model representing a physical location of a tenant.

    A tenant can have multiple branches (e.g., different offices in
    different cities). Each branch can have multiple offices/chairs.
    """

    __tablename__ = "branches"

    tenant_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("tenants.id"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    address: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    city: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )
    phone: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )
    email: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    schedule: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
        default=dict,
    )
    is_active: Mapped[bool] = mapped_column(
        nullable=False,
        default=True,
        server_default="true",
    )

    # Relationships
    tenant: Mapped[Tenant] = relationship(
        "Tenant",
        lazy="raise",
    )
    offices: Mapped[list[Office]] = relationship(
        "Office",
        back_populates="branch",
        lazy="raise",
    )


class Office(BaseModel):
    """Office model representing a chair/room within a branch.

    Each branch can have multiple offices (e.g., "Sillon 1",
    "Consultorio A"). Appointments are scheduled per office.
    """

    __tablename__ = "offices"

    branch_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("branches.id"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(
        nullable=False,
        default=True,
        server_default="true",
    )

    # Relationships
    branch: Mapped[Branch] = relationship(
        "Branch",
        back_populates="offices",
        lazy="raise",
    )
