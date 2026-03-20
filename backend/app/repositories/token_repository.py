from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token import RefreshToken


class TokenRepository:
    """Repository for RefreshToken data access."""

    @staticmethod
    async def create(
        session: AsyncSession,
        token_hash: str,
        user_id: UUID,
        family_id: UUID,
        expires_at: datetime,
    ) -> RefreshToken:
        """Store a new refresh token hash."""
        token = RefreshToken(
            token_hash=token_hash,
            user_id=user_id,
            family_id=family_id,
            expires_at=expires_at,
        )
        session.add(token)
        await session.flush()
        return token

    @staticmethod
    async def get_by_hash(
        session: AsyncSession, token_hash: str
    ) -> RefreshToken | None:
        """Find refresh token by its SHA-256 hash."""
        stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def revoke(session: AsyncSession, token_id: UUID) -> None:
        """Mark a single token as revoked (set revoked_at)."""
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.id == token_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=func.now())
        )
        await session.execute(stmt)
        await session.flush()

    @staticmethod
    async def revoke_family(session: AsyncSession, family_id: UUID) -> None:
        """Revoke ALL tokens in a family (replay detection response)."""
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.family_id == family_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=func.now())
        )
        await session.execute(stmt)
        await session.flush()

    @staticmethod
    async def revoke_all_for_user(session: AsyncSession, user_id: UUID) -> None:
        """Revoke all active tokens for a user (e.g., on password change)."""
        stmt = (
            update(RefreshToken)
            .where(
                RefreshToken.user_id == user_id,
                RefreshToken.revoked_at.is_(None),
            )
            .values(revoked_at=func.now())
        )
        await session.execute(stmt)
        await session.flush()

    @staticmethod
    async def cleanup_expired(session: AsyncSession) -> int:
        """Delete tokens that are expired. Returns count deleted."""
        stmt = delete(RefreshToken).where(RefreshToken.expires_at < func.now())
        result = await session.execute(stmt)
        await session.flush()
        return result.rowcount
