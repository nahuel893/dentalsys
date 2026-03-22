from __future__ import annotations

from sqlalchemy import String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import BaseModel


class Tenant(BaseModel):
    """Tenant model representing a dental clinic organization.

    Each tenant is an independent organization that can have multiple
    branches. Supports multitenancy with data isolation by tenant_id
    filtering across all queries.
    """

    __tablename__ = "tenants"

    name: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )
    slug: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        index=True,
        nullable=False,
    )
    legal_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    cuit: Mapped[str | None] = mapped_column(
        String(13),
        nullable=True,
    )
    logo_s3_key: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    fiscal_config: Mapped[dict | None] = mapped_column(
        JSONB,
        nullable=True,
        default=dict,
    )
    plan: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="free",
        server_default="free",
    )
    is_active: Mapped[bool] = mapped_column(
        nullable=False,
        default=True,
        server_default="true",
    )
