"""Shared test fixtures: async DB session with rollback, HTTP client, user factories."""

from __future__ import annotations

import asyncio
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import hash_password
from app.main import app
from app.models.base import Base
from app.models.user import RoleEnum, User

# Ensure all models are imported so Base.metadata knows about them
import app.models.audit_log  # noqa: F401
import app.models.refresh_token  # noqa: F401

settings = get_settings()


@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for the test session."""
    loop = asyncio.new_event_loop()
    yield loop
    loop.close()


@pytest.fixture(scope="session")
async def test_engine():
    """Create test engine. Uses TEST_DATABASE_URL from settings."""
    engine = create_async_engine(
        settings.TEST_DATABASE_URL,
        echo=False,
        pool_pre_ping=True,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest.fixture
async def db_session(test_engine):
    """Per-test session with transaction rollback for clean isolation."""
    async with test_engine.connect() as conn:
        transaction = await conn.begin()
        session = AsyncSession(bind=conn, expire_on_commit=False)

        # Nested transaction so that service-level commits don't
        # actually persist — they commit the savepoint, not the outer txn.
        nested = await conn.begin_nested()

        # Use event listener to restart nested after each commit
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
    """Async HTTP client with DB dependency overridden."""

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac

    app.dependency_overrides.clear()


@pytest.fixture
def test_clinic_id():
    """Shared clinic ID for tests."""
    return uuid4()


@pytest.fixture
async def admin_user(db_session, test_clinic_id):
    """Create an admin user fixture."""
    hashed = await hash_password("admin123456")
    user = User(
        email="admin@test.com",
        hashed_password=hashed,
        full_name="Test Admin",
        role=RoleEnum.ADMIN,
        clinic_id=test_clinic_id,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def dentist_user(db_session, test_clinic_id):
    """Create a dentist user fixture."""
    hashed = await hash_password("dentist123456")
    user = User(
        email="dentist@test.com",
        hashed_password=hashed,
        full_name="Test Dentist",
        role=RoleEnum.DENTIST,
        clinic_id=test_clinic_id,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def receptionist_user(db_session, test_clinic_id):
    """Create a receptionist user fixture."""
    hashed = await hash_password("recep123456")
    user = User(
        email="receptionist@test.com",
        hashed_password=hashed,
        full_name="Test Receptionist",
        role=RoleEnum.RECEPTIONIST,
        clinic_id=test_clinic_id,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def patient_user(db_session, test_clinic_id):
    """Create a patient user fixture."""
    hashed = await hash_password("patient123456")
    user = User(
        email="patient@test.com",
        hashed_password=hashed,
        full_name="Test Patient",
        role=RoleEnum.PATIENT,
        clinic_id=test_clinic_id,
        is_active=True,
    )
    db_session.add(user)
    await db_session.flush()
    return user


@pytest.fixture
async def admin_headers(client, admin_user, test_clinic_id):
    """Get auth headers for admin user."""
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": admin_user.email,
            "password": "admin123456",
            "clinic_id": str(test_clinic_id),
        },
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def dentist_headers(client, dentist_user, test_clinic_id):
    """Get auth headers for dentist user."""
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": dentist_user.email,
            "password": "dentist123456",
            "clinic_id": str(test_clinic_id),
        },
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
async def patient_headers(client, patient_user, test_clinic_id):
    """Get auth headers for patient user."""
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": patient_user.email,
            "password": "patient123456",
            "clinic_id": str(test_clinic_id),
        },
    )
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
