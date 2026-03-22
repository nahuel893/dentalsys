"""Tests for tenant and branch isolation."""
from __future__ import annotations

from app.models.user_branch_access import UserBranchAccess


class TestTenantIsolation:
    async def test_cross_tenant_user_invisible(
        self, client, tenant_factory, branch_factory, user_with_access
    ):
        """Create user in tenant A, login as tenant B admin -> can't see user."""
        # Tenant A
        t_a = await tenant_factory(name="Clinic A", slug="clinic-a")
        b_a = await branch_factory(t_a.id, name="Branch A")
        await user_with_access(t_a.id, b_a.id, email="a_user@a.com", role="dentist")

        # Tenant B with admin
        t_b = await tenant_factory(name="Clinic B", slug="clinic-b")
        b_b = await branch_factory(t_b.id, name="Branch B")
        await user_with_access(
            t_b.id, b_b.id, email="b_admin@b.com", role="admin", password="badmin123"
        )

        # Login as tenant B admin
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "b_admin@b.com",
                "password": "badmin123",
                "tenant_id": str(t_b.id),
            },
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        # List users from tenant B -> should NOT see tenant A users
        resp = await client.get("/api/v1/users/", headers=headers)
        assert resp.status_code == 200
        emails = [u["email"] for u in resp.json()["data"]]
        assert "a_user@a.com" not in emails

    async def test_login_wrong_tenant_denied(
        self, client, tenant_factory, branch_factory, user_with_access
    ):
        """User in tenant A cannot login with tenant B's ID."""
        t_a = await tenant_factory(slug="iso-a")
        b_a = await branch_factory(t_a.id)
        await user_with_access(t_a.id, b_a.id, email="iso@a.com", password="isopass")

        t_b = await tenant_factory(slug="iso-b")

        resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "iso@a.com",
                "password": "isopass",
                "tenant_id": str(t_b.id),
            },
        )
        assert resp.status_code == 401


class TestBranchIsolation:
    async def test_switch_to_unauthorized_branch(
        self, client, tenant_factory, branch_factory, user_with_access
    ):
        """User with access to branch A cannot switch to branch B."""
        t = await tenant_factory(slug="br-iso")
        b_a = await branch_factory(t.id, name="A")
        b_b = await branch_factory(t.id, name="B")
        await user_with_access(
            t.id, b_a.id, email="br@test.com", password="brpass", role="admin"
        )

        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "br@test.com",
                "password": "brpass",
                "tenant_id": str(t.id),
            },
        )
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        resp = await client.post(
            "/api/v1/auth/switch-branch",
            json={"branch_id": str(b_b.id)},
            headers=headers,
        )
        assert resp.status_code == 403
