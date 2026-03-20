"""Tests for auth endpoints: login, refresh, logout, /me."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.security import create_access_token, hash_password, hash_token
from app.models.refresh_token import RefreshToken
from app.models.user import RoleEnum, User


class TestLogin:
    async def test_login_valid_credentials(self, client, admin_user, test_clinic_id):
        """GIVEN registered active user, WHEN login with correct creds, THEN 200 + tokens."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": admin_user.email,
                "password": "admin123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 200
        body = response.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["token_type"] == "bearer"

    async def test_login_invalid_password(self, client, admin_user, test_clinic_id):
        """GIVEN registered user, WHEN wrong password, THEN 401."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": admin_user.email,
                "password": "wrongpassword",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 401
        assert "Invalid credentials" in response.json()["detail"]

    async def test_login_nonexistent_email(self, client, test_clinic_id):
        """GIVEN no user with this email, WHEN login, THEN 401."""
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "ghost@test.com",
                "password": "somepassword",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 401

    async def test_login_inactive_user(self, client, db_session, test_clinic_id):
        """GIVEN user with is_active=False, WHEN login, THEN 401."""
        hashed = await hash_password("inactive123456")
        user = User(
            email="inactive@test.com",
            hashed_password=hashed,
            full_name="Inactive User",
            role=RoleEnum.DENTIST,
            clinic_id=test_clinic_id,
            is_active=False,
        )
        db_session.add(user)
        await db_session.flush()

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "inactive@test.com",
                "password": "inactive123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        assert response.status_code == 401
        assert "inactive" in response.json()["detail"].lower()

    async def test_login_soft_deleted_user(self, client, db_session, test_clinic_id):
        """GIVEN soft-deleted user, WHEN login, THEN 401."""
        hashed = await hash_password("deleted123456")
        user = User(
            email="deleted@test.com",
            hashed_password=hashed,
            full_name="Deleted User",
            role=RoleEnum.DENTIST,
            clinic_id=test_clinic_id,
            is_active=True,
            deleted_at=datetime.now(UTC),
        )
        db_session.add(user)
        await db_session.flush()

        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "deleted@test.com",
                "password": "deleted123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        # get_by_email excludes soft-deleted → user not found → 401
        assert response.status_code == 401


class TestAccessToken:
    async def test_expired_token_rejected(self, client, admin_user):
        """GIVEN expired access token, WHEN GET /me, THEN 401."""
        expired_token = create_access_token(
            sub=str(admin_user.id),
            role=admin_user.role.value,
            clinic_id=str(admin_user.clinic_id),
            expires_delta=timedelta(seconds=-10),
        )
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {expired_token}"},
        )
        assert response.status_code == 401
        assert "expired" in response.json()["detail"].lower()

    async def test_invalid_token_rejected(self, client):
        """GIVEN garbage token, WHEN GET /me, THEN 401."""
        response = await client.get(
            "/api/v1/auth/me",
            headers={"Authorization": "Bearer not.a.valid.token"},
        )
        assert response.status_code == 401


class TestRefresh:
    async def test_refresh_rotates_token(self, client, admin_user, test_clinic_id):
        """GIVEN valid refresh token, WHEN refresh, THEN new tokens + old invalid."""
        # Login to get initial tokens
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": admin_user.email,
                "password": "admin123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        old_refresh = login_resp.json()["refresh_token"]

        # Refresh
        refresh_resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert refresh_resp.status_code == 200
        body = refresh_resp.json()
        assert "access_token" in body
        assert "refresh_token" in body
        assert body["refresh_token"] != old_refresh

    async def test_refresh_replay_detection(self, client, admin_user, test_clinic_id):
        """GIVEN already-used refresh token, WHEN reuse, THEN 401 + family revoked."""
        # Login
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": admin_user.email,
                "password": "admin123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        old_refresh = login_resp.json()["refresh_token"]

        # First refresh — valid
        refresh_resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert refresh_resp.status_code == 200
        new_refresh = refresh_resp.json()["refresh_token"]

        # Replay: reuse the OLD token
        replay_resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": old_refresh},
        )
        assert replay_resp.status_code == 401
        assert "reuse" in replay_resp.json()["detail"].lower()

        # The new token from the first refresh should also be revoked (family revoked)
        family_resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": new_refresh},
        )
        assert family_resp.status_code == 401

    async def test_refresh_expired_token(
        self, client, db_session, admin_user, test_clinic_id
    ):
        """GIVEN 8-day-old refresh token, WHEN refresh, THEN 401."""
        import uuid

        from app.core.security import create_refresh_token

        raw_token = create_refresh_token()
        token_hash_val = hash_token(raw_token)
        expired_token = RefreshToken(
            token_hash=token_hash_val,
            user_id=admin_user.id,
            family_id=uuid.uuid4(),
            expires_at=datetime.now(UTC) - timedelta(days=1),
        )
        db_session.add(expired_token)
        await db_session.flush()

        response = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": raw_token},
        )
        assert response.status_code == 401
        assert "expired" in response.json()["detail"].lower()


class TestLogout:
    async def test_logout_revokes_token(self, client, admin_user, test_clinic_id):
        """GIVEN valid refresh token, WHEN logout, THEN token no longer usable."""
        # Login
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": admin_user.email,
                "password": "admin123456",
                "clinic_id": str(test_clinic_id),
            },
        )
        refresh_token = login_resp.json()["refresh_token"]

        # Logout
        logout_resp = await client.post(
            "/api/v1/auth/logout",
            json={"refresh_token": refresh_token},
        )
        assert logout_resp.status_code == 204

        # Try to use revoked refresh token
        refresh_resp = await client.post(
            "/api/v1/auth/refresh",
            json={"refresh_token": refresh_token},
        )
        assert refresh_resp.status_code == 401


class TestMe:
    async def test_me_authenticated(self, client, admin_headers, admin_user):
        """GIVEN valid token, WHEN GET /me, THEN 200 + user data."""
        response = await client.get("/api/v1/auth/me", headers=admin_headers)
        assert response.status_code == 200
        body = response.json()
        assert body["email"] == admin_user.email
        assert body["full_name"] == admin_user.full_name
        assert body["role"] == admin_user.role.value
        assert "hashed_password" not in body

    async def test_me_no_token(self, client):
        """GIVEN no auth header, WHEN GET /me, THEN 401."""
        response = await client.get("/api/v1/auth/me")
        assert response.status_code == 401
