"""Tests for branch and office CRUD endpoints."""
from __future__ import annotations


class TestBranchCRUD:
    async def test_admin_creates_branch(self, client, admin_headers):
        resp = await client.post(
            "/api/v1/branches/",
            json={"name": "Sucursal Nueva"},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["name"] == "Sucursal Nueva"

    async def test_receptionist_denied(self, client, receptionist_headers):
        resp = await client.post(
            "/api/v1/branches/",
            json={"name": "X"},
            headers=receptionist_headers,
        )
        assert resp.status_code == 403


class TestOfficeCRUD:
    async def test_create_office(self, client, admin_headers, test_branch):
        resp = await client.post(
            f"/api/v1/branches/{test_branch.id}/offices",
            json={"name": "Sillon 1"},
            headers=admin_headers,
        )
        assert resp.status_code == 201
        assert resp.json()["name"] == "Sillon 1"
