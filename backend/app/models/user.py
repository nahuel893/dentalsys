import enum
import uuid

from sqlalchemy import Boolean, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import ENUM, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import BaseModel


class RoleEnum(str, enum.Enum):
    """User roles for RBAC."""

    ADMIN = "admin"
    DENTIST = "dentist"
    RECEPTIONIST = "receptionist"
    PATIENT = "patient"


class User(BaseModel):
    """User model for authentication and authorization.

    Supports multitenancy via clinic_id. Email uniqueness is scoped
    per clinic (same email can exist in different clinics).
    """

    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("email", "clinic_id", name="uq_users_email_clinic"),
    )

    email: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    role: Mapped[RoleEnum] = mapped_column(
        ENUM(RoleEnum, name="role_enum", create_type=True),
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
    clinic_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        nullable=False,
        index=True,
    )

    # Relationships
    refresh_tokens: Mapped[list["RefreshToken"]] = relationship(  # noqa: F821
        "RefreshToken",
        back_populates="user",
        lazy="raise",
    )
