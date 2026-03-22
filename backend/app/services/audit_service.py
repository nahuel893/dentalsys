"""Audit service: single entry point for all audit logging."""

from __future__ import annotations

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog
from app.repositories.audit_repository import AuditRepository


class AuditService:
    """Service for creating immutable audit log entries.

    This is the single entry point for all audit logging across the application.
    Other services call this after mutations to maintain a complete audit trail.

    Uses a static method for convenience — audit logging is a cross-cutting
    concern and does not need instance state.
    """

    @staticmethod
    async def log_action(
        session: AsyncSession,
        user_id: UUID | None,
        action: str,
        table_name: str,
        record_id: UUID | None = None,
        old_values: dict | None = None,
        new_values: dict | None = None,
        tenant_id: UUID | None = None,
        branch_id: UUID | None = None,
    ) -> AuditLog:
        """Log an action to the audit trail.

        Called by other services after mutations (INSERT, UPDATE, DELETE,
        LOGIN_SUCCESS, LOGIN_FAIL, etc.). Does NOT commit — the calling
        service controls the transaction boundary.

        Args:
            session: The async database session.
            user_id: ID of the user performing the action (None for system actions).
            action: The action type (INSERT, UPDATE, DELETE, LOGIN_SUCCESS, etc.).
            table_name: The database table affected.
            record_id: The ID of the affected record, if applicable.
            old_values: Previous values before mutation, for UPDATE/DELETE.
            new_values: New values after mutation, for INSERT/UPDATE.
            tenant_id: The tenant context where the action occurred.
            branch_id: The branch context where the action occurred.

        Returns:
            The created AuditLog entry.
        """
        return await AuditRepository.create(
            session=session,
            user_id=user_id,
            action=action,
            table_name=table_name,
            record_id=record_id,
            old_values=old_values,
            new_values=new_values,
            tenant_id=tenant_id,
            branch_id=branch_id,
        )
