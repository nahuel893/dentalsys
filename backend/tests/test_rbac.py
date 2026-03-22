"""Tests for RBAC: role-based permission enforcement on endpoints."""
from __future__ import annotations


class TestPermissions:
    async def test_admin_accesses_users(self, client, admin_headers):
        resp = await client.get("/api/v1/users/", headers=admin_headers)
        assert resp.status_code == 200

    async def test_dentist_denied_users(self, client, dentist_headers):
        resp = await client.get("/api/v1/users/", headers=dentist_headers)
        assert resp.status_code == 403

    async def test_patient_denied_users(self, client, patient_headers):
        resp = await client.get("/api/v1/users/", headers=patient_headers)
        assert resp.status_code == 403

    async def test_superadmin_accesses_tenants(self, client, superadmin_headers):
        resp = await client.get("/api/v1/tenants/", headers=superadmin_headers)
        assert resp.status_code == 200

    async def test_admin_denied_tenants(self, client, admin_headers):
        resp = await client.get("/api/v1/tenants/", headers=admin_headers)
        assert resp.status_code == 403
