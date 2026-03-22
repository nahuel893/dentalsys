"""Tenant context: request-scoped identity extracted from JWT claims."""

from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenantContext:
    """Immutable request-scoped context derived from JWT claims.

    Carries the authenticated user's identity, tenant/branch scope,
    and role for the current session. Superadmin users have
    ``tenant_id`` and ``branch_id`` set to ``None``.

    Attributes:
        user_id: The authenticated user's UUID.
        tenant_id: The tenant UUID (None for superadmin).
        branch_id: The branch UUID (None for superadmin or no branch selected).
        role: The user's role string for the current branch/context.
    """

    user_id: UUID
    tenant_id: UUID | None
    branch_id: UUID | None
    role: str

    @property
    def is_superadmin(self) -> bool:
        """Return True if this context belongs to a superadmin user."""
        return self.role == "superadmin"
