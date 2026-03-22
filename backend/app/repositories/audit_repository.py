from __future__ import annotations

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


class AuditRepository:
    """Repository for AuditLog. INSERT ONLY — no update or delete methods.

    Keeps static methods pattern — audit logs are write-only and not
    tenant-scoped for reads (yet). Accepts tenant_id and branch_id to
    record the context where the action occurred.
    """

    @staticmethod
    async def create(
        session: AsyncSession,
        user_id: uuid.UUID | None,
        action: str,
        table_name: str,
        record_id: uuid.UUID | None = None,
        old_values: dict | None = None,
        new_values: dict | None = None,
        tenant_id: uuid.UUID | None = None,
        branch_id: uuid.UUID | None = None,
    ) -> AuditLog:
        """Create an audit log entry with tenant and branch context.

        Does NOT commit — caller controls the transaction.
        """
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            table_name=table_name,
            record_id=record_id,
            old_values=old_values,
            new_values=new_values,
            tenant_id=tenant_id,
            branch_id=branch_id,
        )
        session.add(audit_log)
        await session.flush()
        return audit_log
