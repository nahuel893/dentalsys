"""Shared test fixtures for tenant-branch-auth."""
from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password
from app.main import app as fastapi_app
from app.models.base import Base
from app.models.user import User, RoleEnum
from app.models.tenant import Tenant
from app.models.branch import Branch, Office
from app.models.user_branch_access import UserBranchAccess

# Ensure all models registered
from app.models import audit_log as _audit_log  # noqa: F401
from app.models import refresh_token as _refresh_token  # noqa: F401

settings = get_settings()


@pytest.fixture(scope="session")
async def test_engine():
    engine = create_async_engine(settings.TEST_DATABASE_URL, echo=False, pool_pre_ping=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest.fixture
async def db_session(test_engine):
    async with test_engine.connect() as conn:
        transaction = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)
        nested = await conn.begin_nested()

        from sqlalchemy import event

        @event.listens_for(session.sync_session, "after_transaction_end")
        def restart_savepoint(session_sync, trans):
            nonlocal nested
            if trans.nested and not trans._parent.nested:
                nested = conn.sync_connection.begin_nested()

        yield session
        await session.close()
        await transaction.rollback()


@pytest.fixture
async def client(db_session):
    async def _override_get_db():
        yield db_session

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    fastapi_app.dependency_overrides.clear()


# === Factories ===


@pytest.fixture
async def tenant_factory(db_session):
    """Factory to create Tenant records."""

    async def _create(name="Test Clinic", slug=None, **kwargs):
        slug = slug or f"test-{uuid4().hex[:8]}"
        tenant = Tenant(name=name, slug=slug, is_active=True, **kwargs)
        db_session.add(tenant)
        await db_session.flush()
        return tenant

    return _create


@pytest.fixture
async def branch_factory(db_session):
    """Factory to create Branch records."""

    async def _create(tenant_id, name="Sede Central", **kwargs):
        branch = Branch(tenant_id=tenant_id, name=name, is_active=True, **kwargs)
        db_session.add(branch)
        await db_session.flush()
        return branch

    return _create


@pytest.fixture
async def user_with_access(db_session):
    """Factory: creates User + UserBranchAccess."""

    async def _create(
        tenant_id,
        branch_id,
        role="admin",
        email=None,
        password="testpass123",
        full_name="Test User",
    ):
        email = email or f"{uuid4().hex[:8]}@test.com"
        hashed = await hash_password(password)
        user = User(
            email=email,
            hashed_password=hashed,
            full_name=full_name,
            tenant_id=tenant_id,
            default_branch_id=branch_id,
            is_active=True,
        )
        db_session.add(user)
        await db_session.flush()
        access = UserBranchAccess(
            user_id=user.id,
            branch_id=branch_id,
            role=role,
            is_active=True,
        )
        db_session.add(access)
        await db_session.flush()
        return user

    return _create


# === Convenience fixtures ===


@pytest.fixture
async def test_tenant(tenant_factory):
    return await tenant_factory(name="Test Clinic", slug="test-clinic")


@pytest.fixture
async def test_branch(branch_factory, test_tenant):
    return await branch_factory(test_tenant.id, name="Sede Central")


@pytest.fixture
async def second_branch(branch_factory, test_tenant):
    return await branch_factory(test_tenant.id, name="Sede Norte")


@pytest.fixture
async def admin_user(user_with_access, test_tenant, test_branch):
    return await user_with_access(
        test_tenant.id,
        test_branch.id,
        role="admin",
        email="admin@test.com",
        password="admin123456",
    )


@pytest.fixture
async def dentist_user(user_with_access, test_tenant, test_branch):
    return await user_with_access(
        test_tenant.id,
        test_branch.id,
        role="dentist",
        email="dentist@test.com",
        password="dentist123456",
    )


@pytest.fixture
async def receptionist_user(user_with_access, test_tenant, test_branch):
    return await user_with_access(
        test_tenant.id,
        test_branch.id,
        role="receptionist",
        email="receptionist@test.com",
        password="recep123456",
    )


@pytest.fixture
async def patient_user(user_with_access, test_tenant, test_branch):
    return await user_with_access(
        test_tenant.id,
        test_branch.id,
        role="patient",
        email="patient@test.com",
        password="patient123456",
    )


@pytest.fixture
async def superadmin_user(db_session):
    """Platform-level superadmin (no tenant)."""
    hashed = await hash_password("super123456")
    user = User(
        email="superadmin@platform.com",
        hashed_password=hashed,
        full_name="Platform Admin",
        tenant_id=None,
        default_branch_id=None,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    # No UserBranchAccess for superadmin
    return user


# === Auth header factories ===


async def _get_auth_headers(client, email, password, tenant_id=None):
    payload = {"email": email, "password": password}
    if tenant_id:
        payload["tenant_id"] = str(tenant_id)
    response = await client.post("/api/v1/auth/login", json=payload)
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def admin_headers(client, admin_user, test_tenant):
    return await _get_auth_headers(client, "admin@test.com", "admin123456", test_tenant.id)


@pytest.fixture
async def dentist_headers(client, dentist_user, test_tenant):
    return await _get_auth_headers(
        client, "dentist@test.com", "dentist123456", test_tenant.id
    )


@pytest.fixture
async def receptionist_headers(client, receptionist_user, test_tenant):
    return await _get_auth_headers(
        client, "receptionist@test.com", "recep123456", test_tenant.id
    )


@pytest.fixture
async def patient_headers(client, patient_user, test_tenant):
    return await _get_auth_headers(
        client, "patient@test.com", "patient123456", test_tenant.id
    )


@pytest.fixture
async def superadmin_headers(client, superadmin_user):
    return await _get_auth_headers(
        client, "superadmin@platform.com", "super123456", None
    )
