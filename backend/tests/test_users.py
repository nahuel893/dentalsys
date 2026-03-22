"""Tests for user CRUD endpoints: create, list, update, soft delete."""
from __future__ import annotations

from datetime import UTC, datetime


class TestCreateUser:
    async def test_admin_creates_user(self, client, admin_headers, test_branch):
        resp = await client.post(
            "/api/v1/users/",
            json={
                "email": "new@test.com",
                "password": "newpass123",
                "full_name": "New User",
                "branch_accesses": [
                    {"branch_id": str(test_branch.id), "role": "receptionist"}
                ],
            },
            headers=admin_headers,
        )
        assert resp.status_code == 201
        body = resp.json()
        assert body["email"] == "new@test.com"
        assert "hashed_password" not in body
        assert len(body["branch_accesses"]) == 1

    async def test_duplicate_email(
        self, client, admin_headers, admin_user, test_branch
    ):
        resp = await client.post(
            "/api/v1/users/",
            json={
                "email": "admin@test.com",
                "password": "pass",
                "full_name": "Dup",
                "branch_accesses": [
                    {"branch_id": str(test_branch.id), "role": "dentist"}
                ],
            },
            headers=admin_headers,
        )
        assert resp.status_code == 409

    async def test_non_admin_denied(self, client, dentist_headers, test_branch):
        resp = await client.post(
            "/api/v1/users/",
            json={
                "email": "x@test.com",
                "password": "pass",
                "full_name": "X",
                "branch_accesses": [
                    {"branch_id": str(test_branch.id), "role": "dentist"}
                ],
            },
            headers=dentist_headers,
        )
        assert resp.status_code == 403


class TestListUsers:
    async def test_list_excludes_deleted(
        self,
        client,
        admin_headers,
        db_session,
        test_tenant,
        test_branch,
        user_with_access,
    ):
        deleted = await user_with_access(
            test_tenant.id,
            test_branch.id,
            email="deleted@test.com",
        )
        deleted.deleted_at = datetime.now(UTC)
        await db_session.flush()
        resp = await client.get("/api/v1/users/", headers=admin_headers)
        assert resp.status_code == 200
        emails = [u["email"] for u in resp.json()["data"]]
        assert "deleted@test.com" not in emails


class TestUpdateUser:
    async def test_update_name(self, client, admin_headers, dentist_user):
        resp = await client.patch(
            f"/api/v1/users/{dentist_user.id}",
            json={"full_name": "Updated Name"},
            headers=admin_headers,
        )
        assert resp.status_code == 200
        assert resp.json()["full_name"] == "Updated Name"


class TestDeleteUser:
    async def test_soft_delete(self, client, admin_headers, dentist_user, test_tenant):
        resp = await client.delete(
            f"/api/v1/users/{dentist_user.id}",
            headers=admin_headers,
        )
        assert resp.status_code == 200
        # Verify can't login anymore
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "dentist@test.com",
                "password": "dentist123456",
                "tenant_id": str(test_tenant.id),
            },
        )
        assert login.status_code == 401

    async def test_cannot_delete_self(self, client, admin_headers, admin_user):
        resp = await client.delete(
            f"/api/v1/users/{admin_user.id}",
            headers=admin_headers,
        )
        assert resp.status_code == 400
