"""Authentication service: login, token refresh with rotation + replay detection, logout, branch switching."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import (
    create_access_token,
    create_refresh_token,
    hash_token,
    verify_password,
)
from app.repositories.branch_repository import BranchRepository
from app.repositories.token_repository import TokenRepository
from app.repositories.user_branch_access_repository import UserBranchAccessRepository
from app.repositories.user_repository import UserRepository
from app.services.audit_service import AuditService


class AuthService:
    """Authentication business logic.

    Instance-based service that receives a session on construction.
    Handles login, token refresh (with replay detection), branch
    switching, and logout.
    """

    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def login(self, email: str, password: str, tenant_id: UUID | None) -> dict:
        """Authenticate user and return tokens.

        Flow:
            1. Look up user by email + tenant_id
            2. Verify password (bcrypt, async)
            3. Check user is active and not soft-deleted
            4. Determine branch access (superadmin skips this)
            5. Create access + refresh tokens
            6. Audit log
            7. Commit and return token dict

        Args:
            email: User email.
            password: Plain text password.
            tenant_id: Tenant UUID (None for superadmin login).

        Returns:
            Dict with access_token, refresh_token, token_type.

        Raises:
            HTTPException: 401 for invalid credentials or inactive account.
            HTTPException: 403 for user with no branch access configured.
        """
        user_repo = UserRepository(self.session, tenant_id)
        user = await user_repo.get_by_email(email)

        if user is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        if not await verify_password(password, user.hashed_password):
            # Log failed attempt before raising
            await AuditService.log_action(
                session=self.session,
                user_id=user.id,
                action="LOGIN_FAIL",
                table_name="users",
                record_id=user.id,
                tenant_id=tenant_id,
                branch_id=None,
            )
            await self.session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid credentials.",
            )

        if not user.is_active or user.deleted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Account is inactive.",
            )

        # Determine branch access
        if user.tenant_id is None:
            # Superadmin path — no branch scoping
            branch_id = None
            role = "superadmin"
        else:
            access_repo = UserBranchAccessRepository(self.session)
            accesses = await access_repo.list_by_user(user.id)

            if not accesses:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User has no branch access configured.",
                )

            # Pick default branch (user's default_branch_id, or first access)
            default_access = None
            for acc in accesses:
                if user.default_branch_id and acc.branch_id == user.default_branch_id:
                    default_access = acc
                    break
            if default_access is None:
                default_access = accesses[0]

            branch_id = default_access.branch_id
            role = default_access.role

        # Create tokens
        access_token = create_access_token(
            sub=str(user.id),
            tenant_id=str(user.tenant_id) if user.tenant_id else None,
            branch_id=str(branch_id) if branch_id else None,
            role=role,
        )

        settings = get_settings()
        raw_refresh = create_refresh_token()
        token_hash = hash_token(raw_refresh)
        family_id = uuid.uuid4()
        expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        await TokenRepository.create(
            session=self.session,
            token_hash=token_hash,
            user_id=user.id,
            family_id=family_id,
            expires_at=expires_at,
            tenant_id=user.tenant_id,
            branch_id=branch_id,
        )

        # Audit log
        await AuditService.log_action(
            session=self.session,
            user_id=user.id,
            action="LOGIN_SUCCESS",
            table_name="users",
            record_id=user.id,
            tenant_id=user.tenant_id,
            branch_id=branch_id,
        )

        await self.session.commit()

        return {
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "token_type": "bearer",
        }

    async def refresh(self, refresh_token: str) -> dict:
        """Refresh access token with rotation and replay detection.

        Re-queries UserBranchAccess so the new token picks up any
        role/branch changes since the last refresh.

        Flow:
            1. Hash and find stored token
            2. Replay detection (revoked token → revoke entire family)
            3. Check expiration
            4. Revoke old token
            5. Load user and re-query branch access
            6. Issue new access + refresh tokens (same family)
            7. Commit

        Args:
            refresh_token: The raw (unhashed) refresh token from the client.

        Returns:
            Dict with access_token, refresh_token, token_type.

        Raises:
            HTTPException: 401 for invalid, expired, or replayed tokens.
            HTTPException: 403 if user lost all branch access.
        """
        token_hash = hash_token(refresh_token)
        stored = await TokenRepository.get_by_hash(self.session, token_hash)

        if stored is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid refresh token.",
            )

        # Replay detection: if already revoked, someone reused an old token
        if stored.revoked_at is not None:
            await TokenRepository.revoke_family(self.session, stored.family_id)
            await self.session.commit()
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token reuse detected. All sessions revoked.",
            )

        # Check expiration (handle naive datetimes safely)
        now = datetime.now(UTC)
        token_expires = stored.expires_at
        if token_expires.tzinfo is None:
            from datetime import timezone

            token_expires = token_expires.replace(tzinfo=timezone.utc)

        if token_expires < now:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Refresh token has expired.",
            )

        # Revoke old token
        await TokenRepository.revoke(self.session, stored.id)

        # Load user (bypass tenant filter for lookup by ID)
        user_repo = UserRepository(self.session, None)
        user = await user_repo.get_by_id(stored.user_id)

        if user is None or not user.is_active or user.deleted_at is not None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="User account not found or inactive.",
            )

        # Re-query branch access (picks up any changes since last token)
        if user.tenant_id is None:
            branch_id = None
            role = "superadmin"
        else:
            access_repo = UserBranchAccessRepository(self.session)
            accesses = await access_repo.list_by_user(user.id)

            if not accesses:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="User has no branch access configured.",
                )

            # Try to keep the same branch from the old token
            old_branch_id = stored.branch_id
            current_access = None
            for acc in accesses:
                if old_branch_id and acc.branch_id == old_branch_id:
                    current_access = acc
                    break
            if current_access is None:
                current_access = accesses[0]  # Fallback to first

            branch_id = current_access.branch_id
            role = current_access.role

        # Issue new tokens
        access_token = create_access_token(
            sub=str(user.id),
            tenant_id=str(user.tenant_id) if user.tenant_id else None,
            branch_id=str(branch_id) if branch_id else None,
            role=role,
        )

        settings = get_settings()
        raw_refresh = create_refresh_token()
        new_hash = hash_token(raw_refresh)
        new_expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        await TokenRepository.create(
            session=self.session,
            token_hash=new_hash,
            user_id=user.id,
            family_id=stored.family_id,
            expires_at=new_expires_at,
            tenant_id=user.tenant_id,
            branch_id=branch_id,
        )

        await self.session.commit()

        return {
            "access_token": access_token,
            "refresh_token": raw_refresh,
            "token_type": "bearer",
        }

    async def switch_branch(
        self, user_id: UUID, tenant_id: UUID, target_branch_id: UUID
    ) -> dict:
        """Switch to a different branch. Issues new access token with updated role.

        Does NOT rotate the refresh token — only the access token changes.

        Args:
            user_id: The authenticated user's ID.
            tenant_id: The user's tenant ID.
            target_branch_id: The branch to switch to.

        Returns:
            Dict with access_token and token_type.

        Raises:
            HTTPException: 403 if user has no access to the target branch
                or the branch doesn't belong to the tenant.
        """
        access_repo = UserBranchAccessRepository(self.session)
        access = await access_repo.get_by_user_and_branch(user_id, target_branch_id)

        if access is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to requested branch.",
            )

        # Verify branch belongs to user's tenant
        branch_repo = BranchRepository(self.session, tenant_id)
        branch = await branch_repo.get_by_id(target_branch_id)

        if branch is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Access denied to requested branch.",
            )

        access_token = create_access_token(
            sub=str(user_id),
            tenant_id=str(tenant_id),
            branch_id=str(target_branch_id),
            role=access.role,
        )

        return {
            "access_token": access_token,
            "token_type": "bearer",
        }

    async def logout(self, refresh_token: str) -> None:
        """Revoke the given refresh token. Idempotent — does not raise if not found.

        Args:
            refresh_token: The raw (unhashed) refresh token to revoke.
        """
        token_hash = hash_token(refresh_token)
        stored = await TokenRepository.get_by_hash(self.session, token_hash)

        if stored is not None and stored.revoked_at is None:
            await TokenRepository.revoke(self.session, stored.id)

        await self.session.commit()
