"""Tests for RBAC: role-based permission enforcement on endpoints."""

from __future__ import annotations


class TestPermissions:
    async def test_admin_has_all_permissions(
        self, client, admin_headers, test_clinic_id
    ):
        """Admin can access user management endpoints."""
        # GET /users — requires users:read
        response = await client.get("/api/v1/users/", headers=admin_headers)
        assert response.status_code == 200

        # POST /users — requires users:create
        response = await client.post(
            "/api/v1/users/",
            headers=admin_headers,
            json={
                "email": "rbac-admin-test@test.com",
                "password": "rbacadmin123456",
                "full_name": "RBAC Admin Test",
                "role": "dentist",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 201

    async def test_dentist_denied_user_management(
        self, client, dentist_headers, test_clinic_id
    ):
        """Dentist gets 403 on POST /users."""
        response = await client.post(
            "/api/v1/users/",
            headers=dentist_headers,
            json={
                "email": "rbac-dentist-test@test.com",
                "password": "rbacdentist123456",
                "full_name": "RBAC Dentist Test",
                "role": "receptionist",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 403
        assert "permission" in response.json()["detail"].lower()

    async def test_patient_denied_user_management(
        self, client, patient_headers, test_clinic_id
    ):
        """Patient gets 403 on GET /users."""
        response = await client.get("/api/v1/users/", headers=patient_headers)
        assert response.status_code == 403
        assert "permission" in response.json()["detail"].lower()
