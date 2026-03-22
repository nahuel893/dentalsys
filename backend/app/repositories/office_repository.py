from __future__ import annotations

from app.models.branch import Office
from app.repositories.base import BranchScopedRepository


class OfficeRepository(BranchScopedRepository):
    """Office CRUD, branch-scoped.

    Offices belong to a branch and are automatically filtered by
    both tenant_id and branch_id via BranchScopedRepository.
    Inherits all standard CRUD operations from the base classes.
    """

    model = Office
