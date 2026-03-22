"""Tests for audit logging: verify that mutations create audit_logs entries."""
from __future__ import annotations

from sqlalchemy import select

from app.models.audit_log import AuditLog


class TestAuditLogging:
    async def test_user_creation_logged(
        self, client, admin_headers, db_session, test_branch
    ):
        await client.post(
            "/api/v1/users/",
            json={
                "email": "audited@test.com",
                "password": "pass123",
                "full_name": "Audited",
                "branch_accesses": [
                    {"branch_id": str(test_branch.id), "role": "dentist"}
                ],
            },
            headers=admin_headers,
        )
        result = await db_session.execute(
            select(AuditLog).where(
                AuditLog.action == "INSERT",
                AuditLog.table_name == "users",
            )
        )
        logs = result.scalars().all()
        assert len(logs) >= 1
        log = logs[-1]
        assert log.tenant_id is not None  # Should have tenant context

    async def test_login_logged(
        self, client, admin_user, test_tenant, db_session
    ):
        await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "admin123456",
                "tenant_id": str(test_tenant.id),
            },
        )
        result = await db_session.execute(
            select(AuditLog).where(AuditLog.action == "LOGIN_SUCCESS")
        )
        logs = result.scalars().all()
        assert len(logs) >= 1
