"""Authentication service: login, token refresh with rotation + replay detection, logout."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_token,
    verify_password,
)
from app.models.user import User
from app.repositories.token_repository import TokenRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth import TokenResponse
from app.services.audit_service import AuditService


class AuthService:
    """Authentication service: login, token refresh with rotation + replay detection, logout."""

    @staticmethod
    async def login(
        session: AsyncSession, email: str, password: str, clinic_id: uuid.UUID
    ) -> TokenResponse:
        """Authenticate user and issue token pair.

        1. Find user by email + clinic_id (must be active, not soft-deleted)
        2. Verify password with bcrypt (async)
        3. Create access token (JWT)
        4. Create refresh token (random), hash it, store in DB with new family_id
        5. Log LOGIN action to audit
        6. Commit transaction
        7. Return TokenResponse

        Args:
            session: The async database session.
            email: User's email address.
            password: Plain-text password to verify.
            clinic_id: The clinic the user belongs to.

        Returns:
            TokenResponse with access_token and refresh_token.

        Raises:
            HTTPException: 401 if credentials are invalid or user is inactive.
        """
        user = await UserRepository.get_by_email(session, email, clinic_id)

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        if not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account is inactive.",
            )

        if not await verify_password(password, user.hashed_password):
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        # Create access token
        access_token = create_access_token(
            sub=str(user.id),
            role=user.role.value,
            clinic_id=str(user.clinic_id),
        )

        # Create refresh token and store hash in DB
        settings = get_settings()
        raw_refresh = create_refresh_token()
        token_hash = hash_token(raw_refresh)
        family_id = uuid.uuid4()
        expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        await TokenRepository.create(
            session=session,
            token_hash=token_hash,
            user_id=user.id,
            family_id=family_id,
            expires_at=expires_at,
        )

        # Audit log
        await AuditService.log_action(
            session=session,
            user_id=user.id,
            action="LOGIN",
            table_name="users",
            record_id=user.id,
        )

        await session.commit()

        return TokenResponse(
            access_token=access_token,
            refresh_token=raw_refresh,
        )

    @staticmethod
    async def refresh(session: AsyncSession, raw_refresh_token: str) -> TokenResponse:
        """Rotate refresh token with replay detection.

        1. Hash the raw token
        2. Look up by hash in DB
        3. If not found or expired -> raise 401
        4. If already revoked -> REPLAY DETECTED:
           - Revoke ALL tokens in this family
           - Raise 401
        5. Revoke the current token
        6. Issue new refresh token with SAME family_id
        7. Load user to create new access token
        8. Commit
        9. Return TokenResponse

        Args:
            session: The async database session.
            raw_refresh_token: The raw (unhashed) refresh token from the client.

        Returns:
            TokenResponse with new access_token and refresh_token.

        Raises:
            HTTPException: 401 if token is invalid, expired, or replay detected.
        """
        token_hash = hash_token(raw_refresh_token)
        stored_token = await TokenRepository.get_by_hash(session, token_hash)

        if stored_token is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token.",
            )

        # Check expiration
        now = datetime.now(UTC)
        token_expires = stored_token.expires_at
        if token_expires.tzinfo is None:
            # Safety: treat naive datetime as UTC
            from datetime import timezone

            token_expires = token_expires.replace(tzinfo=timezone.utc)

        if token_expires < now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired.",
            )

        # Replay detection: if token is already revoked, someone reused an old token
        if stored_token.revoked_at is not None:
            await TokenRepository.revoke_family(session, stored_token.family_id)
            await session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token reuse detected. All sessions revoked.",
            )

        # Revoke current token
        await TokenRepository.revoke(session, stored_token.id)

        # Issue new refresh token in the same family
        settings = get_settings()
        new_raw_refresh = create_refresh_token()
        new_token_hash = hash_token(new_raw_refresh)
        new_expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        await TokenRepository.create(
            session=session,
            token_hash=new_token_hash,
            user_id=stored_token.user_id,
            family_id=stored_token.family_id,
            expires_at=new_expires_at,
        )

        # Load user for access token creation (lazy="raise" requires explicit load)
        user = await UserRepository.get_by_id(session, stored_token.user_id)
        if user is None or not user.is_active:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive.",
            )

        access_token = create_access_token(
            sub=str(user.id),
            role=user.role.value,
            clinic_id=str(user.clinic_id),
        )

        await session.commit()

        return TokenResponse(
            access_token=access_token,
            refresh_token=new_raw_refresh,
        )

    @staticmethod
    async def logout(session: AsyncSession, raw_refresh_token: str) -> None:
        """Revoke the given refresh token. Idempotent — does not raise if not found.

        1. Hash the raw token
        2. Find in DB
        3. If found and not already revoked, revoke it
        4. Commit

        Args:
            session: The async database session.
            raw_refresh_token: The raw (unhashed) refresh token to revoke.
        """
        token_hash = hash_token(raw_refresh_token)
        stored_token = await TokenRepository.get_by_hash(session, token_hash)

        if stored_token is not None and stored_token.revoked_at is None:
            await TokenRepository.revoke(session, stored_token.id)

        await session.commit()
