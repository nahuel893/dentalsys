"""Tests for user CRUD endpoints: create, list, update, soft delete."""

from __future__ import annotations

from datetime import UTC, datetime

from app.core.security import hash_password
from app.models.user import RoleEnum, User


class TestCreateUser:
    async def test_admin_creates_user(self, client, admin_headers, test_clinic_id):
        """Admin creates user -> 201 + user data (no password in response)."""
        response = await client.post(
            "/api/v1/users/",
            headers=admin_headers,
            json={
                "email": "newuser@test.com",
                "password": "newuser123456",
                "full_name": "New User",
                "role": "dentist",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 201
        body = response.json()
        assert body["email"] == "newuser@test.com"
        assert body["full_name"] == "New User"
        assert body["role"] == "dentist"
        assert "password" not in body
        assert "hashed_password" not in body

    async def test_duplicate_email_same_clinic(
        self, client, admin_headers, admin_user, test_clinic_id
    ):
        """Same email + clinic -> 409."""
        response = await client.post(
            "/api/v1/users/",
            headers=admin_headers,
            json={
                "email": admin_user.email,
                "password": "somepassword123",
                "full_name": "Duplicate User",
                "role": "dentist",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 409

    async def test_non_admin_cannot_create(
        self, client, dentist_headers, test_clinic_id
    ):
        """Dentist tries to create user -> 403."""
        response = await client.post(
            "/api/v1/users/",
            headers=dentist_headers,
            json={
                "email": "forbidden@test.com",
                "password": "forbidden123456",
                "full_name": "Forbidden User",
                "role": "receptionist",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 403


class TestListUsers:
    async def test_list_excludes_soft_deleted(
        self, client, admin_headers, db_session, test_clinic_id
    ):
        """3 active + 1 deleted -> returns only non-deleted users."""
        # admin_user already exists from admin_headers fixture.
        # Create 2 more active users + 1 soft-deleted.
        for i in range(2):
            hashed = await hash_password(f"user{i}123456")
            user = User(
                email=f"listuser{i}@test.com",
                hashed_password=hashed,
                full_name=f"List User {i}",
                role=RoleEnum.DENTIST,
                clinic_id=test_clinic_id,
                is_active=True,
            )
            db_session.add(user)

        deleted_hashed = await hash_password("deleted123456")
        deleted_user = User(
            email="listdeleted@test.com",
            hashed_password=deleted_hashed,
            full_name="Deleted List User",
            role=RoleEnum.DENTIST,
            clinic_id=test_clinic_id,
            is_active=True,
            deleted_at=datetime.now(UTC),
        )
        db_session.add(deleted_user)
        await db_session.flush()

        response = await client.get("/api/v1/users/", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        # admin_user (from fixture) + 2 active = 3; deleted excluded
        assert body["meta"]["total"] == 3
        emails = [u["email"] for u in body["data"]]
        assert "listdeleted@test.com" not in emails


class TestUpdateUser:
    async def test_update_role(self, client, admin_headers, dentist_user):
        """Update dentist to receptionist -> 200 + updated role."""
        response = await client.patch(
            f"/api/v1/users/{dentist_user.id}",
            headers=admin_headers,
            json={"role": "receptionist"},
        )
        assert response.status_code == 200
        assert response.json()["role"] == "receptionist"


class TestDeleteUser:
    async def test_soft_delete(self, client, admin_headers, dentist_user, test_clinic_id):
        """Delete user -> deleted_at set, can't login anymore."""
        # Soft delete
        delete_resp = await client.delete(
            f"/api/v1/users/{dentist_user.id}",
            headers=admin_headers,
        )
        assert delete_resp.status_code == 200

        # Try to login as deleted user
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": dentist_user.email,
                "password": "dentist123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert login_resp.status_code == 401
