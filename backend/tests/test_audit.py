"""Tests for audit logging: verify that mutations create audit_logs entries."""

from __future__ import annotations

from sqlalchemy import select

from app.models.audit_log import AuditLog


class TestAuditLogging:
    async def test_user_creation_logged(
        self, client, admin_headers, db_session, test_clinic_id
    ):
        """Create user -> audit_logs has INSERT entry for 'users' table."""
        response = await client.post(
            "/api/v1/users/",
            headers=admin_headers,
            json={
                "email": "audit-create@test.com",
                "password": "auditcreate123456",
                "full_name": "Audit Create User",
                "role": "dentist",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 201
        created_user_id = response.json()["id"]

        # Query audit_logs for the INSERT
        stmt = select(AuditLog).where(
            AuditLog.action == "INSERT",
            AuditLog.table_name == "users",
            AuditLog.record_id == created_user_id,
        )
        result = await db_session.execute(stmt)
        audit_entry = result.scalar_one_or_none()

        assert audit_entry is not None
        assert audit_entry.new_values is not None
        assert audit_entry.new_values["email"] == "audit-create@test.com"

    async def test_user_update_logged(
        self, client, admin_headers, dentist_user, db_session
    ):
        """Update user -> audit_logs has UPDATE entry with old/new values."""
        response = await client.patch(
            f"/api/v1/users/{dentist_user.id}",
            headers=admin_headers,
            json={"role": "receptionist"},
        )
        assert response.status_code == 200

        # Query audit_logs for the UPDATE
        stmt = select(AuditLog).where(
            AuditLog.action == "UPDATE",
            AuditLog.table_name == "users",
            AuditLog.record_id == dentist_user.id,
        )
        result = await db_session.execute(stmt)
        audit_entry = result.scalar_one_or_none()

        assert audit_entry is not None
        assert audit_entry.old_values is not None
        assert audit_entry.new_values is not None
        assert audit_entry.old_values["role"] == "dentist"
        assert audit_entry.new_values["role"] == "receptionist"

    async def test_login_logged(self, client, admin_user, db_session, test_clinic_id):
        """Successful login -> audit_logs has LOGIN entry."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": admin_user.email,
                "password": "admin123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 200

        # Query audit_logs for the LOGIN
        stmt = select(AuditLog).where(
            AuditLog.action == "LOGIN",
            AuditLog.table_name == "users",
            AuditLog.record_id == admin_user.id,
        )
        result = await db_session.execute(stmt)
        audit_entry = result.scalar_one_or_none()

        assert audit_entry is not None
        assert audit_entry.user_id == admin_user.id
