"""The users and sessions tables."""

from datetime import datetime

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import User, UserSession


class UserRepository:
    """Reads and writes the administrator account."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get(self, user_id: int) -> User | None:
        """One account by id."""
        return await self._session.get(User, user_id)

    async def get_by_username(self, username: str) -> User | None:
        """One account by name, which is unique."""
        result = await self._session.execute(select(User).where(User.username == username))
        return result.scalar_one_or_none()

    async def get_first_admin(self) -> User | None:
        """The original administrator account, retained across installer upgrades."""
        result = await self._session.execute(
            select(User).where(User.role == "admin").order_by(User.id).limit(1)
        )
        return result.scalar_one_or_none()

    async def add(self, *, username: str, password_hash: str) -> User:
        """Create an account."""
        user = User(username=username, password_hash=password_hash)
        self._session.add(user)
        await self._session.flush()
        return user

    async def set_password(self, user_id: int, password_hash: str, *, changed_at: datetime) -> bool:
        """Replace the stored hash. False means the account does not exist."""
        user = await self.get(user_id)
        if user is None:
            return False

        user.password_hash = password_hash
        user.password_changed_at = changed_at
        await self._session.flush()
        return True

    async def count(self) -> int:
        """How many local accounts exist."""
        result = await self._session.execute(select(func.count()).select_from(User))
        return int(result.scalar_one())


class SessionRepository:
    """Reads and writes logins."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add(self, *, user_id: int, token_hash: str, expires_at: datetime) -> UserSession:
        """Record a login."""
        record = UserSession(user_id=user_id, token_hash=token_hash, expires_at=expires_at)
        self._session.add(record)
        await self._session.flush()
        return record

    async def get_by_token_hash(self, token_hash: str) -> UserSession | None:
        """The login a token belongs to, if it is still stored."""
        result = await self._session.execute(
            select(UserSession).where(UserSession.token_hash == token_hash)
        )
        return result.scalar_one_or_none()

    async def delete(self, token_hash: str) -> bool:
        """Forget one login. False means it was not there."""
        result = await self._session.execute(
            delete(UserSession)
            .where(UserSession.token_hash == token_hash)
            .returning(UserSession.id)
        )
        return len(result.scalars().all()) == 1

    async def delete_all_for_user(self, user_id: int) -> int:
        """Sign the account out everywhere, which a password change does."""
        result = await self._session.execute(
            delete(UserSession).where(UserSession.user_id == user_id).returning(UserSession.id)
        )
        return len(result.scalars().all())

    async def delete_expired(self, now: datetime) -> int:
        """Remove logins that have expired."""
        result = await self._session.execute(
            delete(UserSession).where(UserSession.expires_at < now).returning(UserSession.id)
        )
        return len(result.scalars().all())
