"""Role-based access control: permission map and FastAPI dependencies."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import HTTPException, status

from app.models.user import RoleEnum

if TYPE_CHECKING:
    from collections.abc import Callable

ROLE_PERMISSIONS: dict[RoleEnum, set[str]] = {
    RoleEnum.ADMIN: {"*"},
    RoleEnum.DENTIST: {
        "patients:read",
        "patients:write",
        "clinical:read",
        "clinical:write",
        "appointments:read",
        "appointments:write",
        "appointments:own",
        "treatments:read",
        "treatments:write",
        "imaging:read",
        "imaging:write",
    },
    RoleEnum.RECEPTIONIST: {
        "patients:read",
        "patients:write",
        "appointments:read",
        "appointments:write",
        "billing:read",
        "billing:write",
    },
    RoleEnum.PATIENT: {
        "appointments:own:read",
        "clinical:own:read",
    },
}


def has_permission(role: RoleEnum, permission: str) -> bool:
    """Check if a role has the given permission.

    The admin wildcard ``*`` matches every permission.

    Args:
        role: The user's role.
        permission: The permission string to check (e.g. ``"patients:read"``).

    Returns:
        True if the role grants the permission, False otherwise.
    """
    role_perms = ROLE_PERMISSIONS.get(role, set())
    return "*" in role_perms or permission in role_perms


def require_permissions(*permissions: str) -> Callable[..., Any]:
    """FastAPI dependency factory that enforces permission checks.

    Returns a dependency callable that validates the current user's role
    against *all* required permissions. Raises HTTP 403 if any permission
    is missing.

    The returned dependency uses ``get_current_user`` from ``app.api.deps``
    to resolve the authenticated user via FastAPI's DI system.

    Usage::

        @router.get(
            "/",
            dependencies=[Depends(require_permissions("patients:read"))],
        )
        async def list_patients(...):
            ...

    Args:
        *permissions: One or more permission strings the user must hold.

    Returns:
        A FastAPI-compatible dependency callable.
    """

    from fastapi import Depends

    from app.api.deps import get_current_user

    async def _check_permissions(
        current_user: Any = Depends(get_current_user),
    ) -> None:
        """Validate that the current user holds all required permissions.

        Args:
            current_user: The authenticated user object (injected by
                ``get_current_user``).

        Raises:
            HTTPException: 403 if the user lacks any required permission.
        """
        for perm in permissions:
            if not has_permission(current_user.role, perm):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {perm} required",
                )

    return _check_permissions
