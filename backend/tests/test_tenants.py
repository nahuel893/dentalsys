"""Tests for tenant CRUD endpoints (superadmin-only)."""
from __future__ import annotations


class TestTenantCRUD:
    async def test_superadmin_creates_tenant(self, client, superadmin_headers):
        resp = await client.post(
            "/api/v1/tenants/",
            json={"name": "New Clinic", "slug": "new-clinic"},
            headers=superadmin_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["slug"] == "new-clinic"

    async def test_duplicate_slug(self, client, superadmin_headers, test_tenant):
        resp = await client.post(
            "/api/v1/tenants/",
            json={"name": "Dup", "slug": "test-clinic"},
            headers=superadmin_headers,
        )
        assert resp.status_code == 409

    async def test_admin_denied(self, client, admin_headers):
        resp = await client.post(
            "/api/v1/tenants/",
            json={"name": "Nope", "slug": "nope"},
            headers=admin_headers,
        )
        assert resp.status_code == 403
