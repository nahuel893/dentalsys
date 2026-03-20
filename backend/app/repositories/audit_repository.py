from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.audit_log import AuditLog


class AuditRepository:
    """Repository for AuditLog. INSERT ONLY — no update or delete methods."""

    @staticmethod
    async def create(
        session: AsyncSession,
        user_id: UUID | None,
        action: str,
        table_name: str,
        record_id: UUID | None = None,
        old_values: dict | None = None,
        new_values: dict | None = None,
    ) -> AuditLog:
        """Create an audit log entry. Does NOT commit."""
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            table_name=table_name,
            record_id=record_id,
            old_values=old_values,
            new_values=new_values,
        )
        session.add(audit_log)
        await session.flush()
        return audit_log
