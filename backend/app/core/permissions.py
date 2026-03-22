"""Role-based access control: permission map and FastAPI dependencies."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from fastapi import Depends, HTTPException, status

from app.models.user import RoleEnum

if TYPE_CHECKING:
    from collections.abc import Callable

ROLE_PERMISSIONS: dict[RoleEnum, set[str]] = {
    RoleEnum.SUPERADMIN: {"*"},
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


def has_permission(role: RoleEnum | str, permission: str) -> bool:
    """Check if a role has the given permission.

    The admin and superadmin wildcard ``*`` matches every permission.

    Args:
        role: The user's role (RoleEnum or string value).
        permission: The permission string to check (e.g. ``"patients:read"``).

    Returns:
        True if the role grants the permission, False otherwise.
    """
    # Normalize string to RoleEnum for lookup
    if isinstance(role, str):
        try:
            role = RoleEnum(role)
        except ValueError:
            return False

    role_perms = ROLE_PERMISSIONS.get(role, set())
    return "*" in role_perms or permission in role_perms


def require_permissions(*permissions: str) -> Callable[..., Any]:
    """FastAPI dependency factory that enforces permission checks.

    Returns a dependency callable that validates the current user's role
    (via ``TenantContext``) against *all* required permissions. Raises
    HTTP 403 if any permission is missing. Superadmin bypasses all checks.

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
    from app.api.deps import get_tenant_context
    from app.core.context import TenantContext

    async def _check_permissions(
        ctx: TenantContext = Depends(get_tenant_context),
    ) -> TenantContext:
        """Validate that the current user holds all required permissions.

        Superadmin users bypass all permission checks.

        Args:
            ctx: The tenant context extracted from the JWT.

        Returns:
            The TenantContext if all permissions are satisfied.

        Raises:
            HTTPException: 403 if the user lacks any required permission.
        """
        if ctx.is_superadmin:
            return ctx

        for perm in permissions:
            if not has_permission(ctx.role, perm):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: {perm} required",
                )

        return ctx

    return _check_permissions


def require_roles(allowed_roles: list[str]) -> Callable[..., Any]:
    """FastAPI dependency factory that restricts access to specific roles.

    Superadmin always passes. For other users, their role (from JWT)
    must be in ``allowed_roles``.

    Usage::

        @router.post(
            "/",
            dependencies=[Depends(require_roles(["admin", "dentist"]))],
        )
        async def create_treatment(...):
            ...

    Args:
        allowed_roles: List of role strings that are allowed access.

    Returns:
        A FastAPI-compatible dependency callable.
    """
    from app.api.deps import get_tenant_context
    from app.core.context import TenantContext

    async def _check(
        ctx: TenantContext = Depends(get_tenant_context),
    ) -> TenantContext:
        """Check the user's role against the allowed list.

        Args:
            ctx: The tenant context extracted from the JWT.

        Returns:
            The TenantContext if the role is allowed.

        Raises:
            HTTPException: 403 if the user's role is not in the allowed list.
        """
        if ctx.is_superadmin:
            return ctx
        if ctx.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions",
            )
        return ctx

    return _check
