from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import User


class UserRepository:
    """Repository for User data access. All methods are static and receive session."""

    @staticmethod
    async def get_by_id(session: AsyncSession, user_id: UUID) -> User | None:
        """Get user by ID, excluding soft-deleted."""
        stmt = select(User).where(User.id == user_id, User.deleted_at.is_(None))
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def get_by_email(
        session: AsyncSession, email: str, clinic_id: UUID
    ) -> User | None:
        """Get user by email within a clinic, excluding soft-deleted."""
        stmt = select(User).where(
            User.email == email,
            User.clinic_id == clinic_id,
            User.deleted_at.is_(None),
        )
        result = await session.execute(stmt)
        return result.scalar_one_or_none()

    @staticmethod
    async def list_users(
        session: AsyncSession,
        clinic_id: UUID,
        skip: int = 0,
        limit: int = 20,
        exclude_deleted: bool = True,
    ) -> tuple[list[User], int]:
        """List users with pagination. Returns (users, total_count)."""
        base_filter = [User.clinic_id == clinic_id]
        if exclude_deleted:
            base_filter.append(User.deleted_at.is_(None))

        # Count query
        count_stmt = select(func.count(User.id)).where(*base_filter)
        total = await session.execute(count_stmt)
        total_count: int = total.scalar_one()

        # Data query
        data_stmt = (
            select(User)
            .where(*base_filter)
            .order_by(User.created_at)
            .offset(skip)
            .limit(limit)
        )
        result = await session.execute(data_stmt)
        users = list(result.scalars().all())

        return users, total_count

    @staticmethod
    async def create(session: AsyncSession, **kwargs: object) -> User:
        """Create a new user. Does NOT commit — caller controls transaction."""
        user = User(**kwargs)
        session.add(user)
        await session.flush()
        return user

    @staticmethod
    async def update(session: AsyncSession, user: User, **kwargs: object) -> User:
        """Update user fields. Does NOT commit."""
        for key, value in kwargs.items():
            setattr(user, key, value)
        await session.flush()
        return user

    @staticmethod
    async def soft_delete(session: AsyncSession, user: User) -> User:
        """Set deleted_at on user. Does NOT commit."""
        user.deleted_at = datetime.now(UTC)
        await session.flush()
        return user
