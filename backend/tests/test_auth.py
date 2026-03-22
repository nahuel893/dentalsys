"""Tests for auth endpoints: login, refresh, logout, switch-branch, /me."""
from __future__ import annotations

from datetime import timedelta

from app.core.security import create_access_token, hash_password
from app.models.user import User
from app.models.user_branch_access import UserBranchAccess


class TestLogin:
    async def test_login_valid_credentials(self, client, admin_user, test_tenant):
        """Login with tenant_id -> 200 + tokens with branch context."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "admin123456",
                "tenant_id": str(test_tenant.id),
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["token_type"] == "bearer"

    async def test_login_wrong_password(self, client, admin_user, test_tenant):
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "wrongpass",
                "tenant_id": str(test_tenant.id),
            },
        )
        assert response.status_code == 401

    async def test_login_wrong_tenant(self, client, admin_user, tenant_factory):
        """User exists in tenant A but login with tenant B -> 401."""
        other_tenant = await tenant_factory(name="Other", slug="other")
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "admin123456",
                "tenant_id": str(other_tenant.id),
            },
        )
        assert response.status_code == 401

    async def test_login_inactive_user(
        self, client, db_session, test_tenant, test_branch, user_with_access
    ):
        user = await user_with_access(
            test_tenant.id,
            test_branch.id,
            role="dentist",
            email="inactive@test.com",
            password="pass123",
        )
        user.is_active = False
        await db_session.flush()
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "inactive@test.com",
                "password": "pass123",
                "tenant_id": str(test_tenant.id),
            },
        )
        assert response.status_code == 401

    async def test_login_user_no_branch_access(self, client, db_session, test_tenant):
        """User exists but has zero branch accesses -> 403."""
        hashed = await hash_password("orphan123")
        user = User(
            email="orphan@test.com",
            hashed_password=hashed,
            full_name="Orphan",
            tenant_id=test_tenant.id,
            is_active=True,
        )
        db_session.add(user)
        await db_session.flush()
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "orphan@test.com",
                "password": "orphan123",
                "tenant_id": str(test_tenant.id),
            },
        )
        assert response.status_code == 403
        assert "branch access" in response.json()["detail"].lower()


class TestSwitchBranch:
    async def test_switch_branch_happy_path(
        self, client, admin_headers, admin_user, second_branch, db_session
    ):
        """User with access to 2 branches can switch."""
        # Grant access to second branch
        access = UserBranchAccess(
            user_id=admin_user.id,
            branch_id=second_branch.id,
            role="dentist",
            is_active=True,
        )
        db_session.add(access)
        await db_session.flush()

        response = await client.post(
            "/api/v1/auth/switch-branch",
            json={"branch_id": str(second_branch.id)},
            headers=admin_headers,
        )
        assert response.status_code == 200
        assert "access_token" in response.json()

    async def test_switch_branch_no_access(self, client, admin_headers, second_branch):
        """Switch to branch without access -> 403."""
        response = await client.post(
            "/api/v1/auth/switch-branch",
            json={"branch_id": str(second_branch.id)},
            headers=admin_headers,
        )
        assert response.status_code == 403


class TestRefresh:
    async def test_refresh_rotates_token(self, client, admin_user, test_tenant):
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "admin123456",
                "tenant_id": str(test_tenant.id),
            },
        )
        old_refresh = login.json()["refresh_token"]
        resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert resp.status_code == 200
        assert resp.json()["refresh_token"] != old_refresh

    async def test_refresh_replay_detection(self, client, admin_user, test_tenant):
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "admin123456",
                "tenant_id": str(test_tenant.id),
            },
        )
        old_refresh = login.json()["refresh_token"]
        # First refresh -- valid
        resp1 = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert resp1.status_code == 200
        # Replay old token
        resp2 = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert resp2.status_code == 401
        assert "reuse" in resp2.json()["detail"].lower()


class TestLogout:
    async def test_logout(self, client, admin_user, test_tenant, admin_headers):
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "admin@test.com",
                "password": "admin123456",
                "tenant_id": str(test_tenant.id),
            },
        )
        refresh = login.json()["refresh_token"]
        resp = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": refresh},
            headers=admin_headers,
        )
        assert resp.status_code == 200


class TestMe:
    async def test_me_authenticated(self, client, admin_headers, admin_user):
        resp = await client.get("/api/v1/auth/me", headers=admin_headers)
        assert resp.status_code == 200
        body = resp.json()
        assert body["email"] == "admin@test.com"
        assert "branch_accesses" in body
        assert len(body["branch_accesses"]) >= 1

    async def test_me_no_token(self, client):
        resp = await client.get("/api/v1/auth/me")
        assert resp.status_code == 401


class TestAccessToken:
    async def test_expired_token(self, client, admin_user, test_branch):
        token = create_access_token(
            sub=str(admin_user.id),
            tenant_id=str(admin_user.tenant_id) if admin_user.tenant_id else None,
            branch_id=str(test_branch.id),
            role="admin",
            expires_delta=timedelta(seconds=-10),
        )
        resp = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401

    async def test_invalid_token(self, client):
        resp = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer garbage"},
        )
        assert resp.status_code == 401
