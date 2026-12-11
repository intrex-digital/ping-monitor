"""Signing the administrator in and out.

One local account (ADR-009): a password, hashed with Argon2, and a server-side session whose token
the browser holds in an HttpOnly cookie. Nothing here knows about HTTP, so the API layer stays thin
and the rules below are testable on their own.
"""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol, runtime_checkable

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import session_scope
from app.core.security import (
    dummy_password_hash,
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)
from app.models import User
from app.repositories.users import SessionRepository, UserRepository

#: Version 1 has one administrator, and the installer only asks for a password (TASK-035).
ADMIN_USERNAME: Final = "admin"

#: Long enough for a working day, short enough that a forgotten session does not last forever.
SESSION_LIFETIME: Final = timedelta(hours=12)


@dataclass(frozen=True, slots=True)
class SessionGrant:
    """What a successful sign in hands back."""

    token: str
    username: str
    expires_at: datetime


class AuthError(Exception):
    """A reason to refuse a sign in."""


class InvalidCredentialsError(AuthError):
    """The password did not match, or there is no account yet."""


class WeakPasswordError(AuthError):
    """The password is shorter than the minimum."""


@runtime_checkable
class Authenticator(Protocol):
    """What the API needs from authentication.

    The routes depend on this rather than on `AuthService`, so the API can be tested without a
    database and the sign in flow can gain throttling (TASK-018) without the routes changing.
    """

    async def login(self, password: str) -> SessionGrant:
        """Check the password and start a session."""
        ...

    async def resolve(self, token: str) -> User | None:
        """The account a session token belongs to, or None."""
        ...

    async def logout(self, token: str) -> bool:
        """End a session."""
        ...


class AuthService:
    """The rules for the administrator account and its sessions."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        username: str = ADMIN_USERNAME,
        session_lifetime: timedelta = SESSION_LIFETIME,
        now: Callable[[], datetime] | None = None,
    ) -> None:
        if session_lifetime <= timedelta(0):
            raise ValueError("a session must last longer than nothing")

        self._session_factory = session_factory
        self._username = username
        self._session_lifetime = session_lifetime
        self._now = now if now is not None else (lambda: datetime.now(UTC))

    @property
    def username(self) -> str:
        """The account name, which the interface shows once signed in."""
        return self._username

    async def is_configured(self) -> bool:
        """True once an administrator account exists."""
        async with session_scope(self._session_factory) as session:
            return await UserRepository(session).count() > 0

    async def configure_admin(self, password: str) -> None:
        """Create the administrator, or replace its password.

        This is what the installer and the setup script call; it is deliberately separate from
        `change_password`, which needs the current password.
        """
        try:
            password_hash = hash_password(password)
        except ValueError as error:
            raise WeakPasswordError(str(error)) from error

        async with session_scope(self._session_factory) as session:
            users = UserRepository(session)
            existing = await users.get_by_username(self._username)

            if existing is None:
                await users.add(username=self._username, password_hash=password_hash)
                return

            await users.set_password(existing.id, password_hash, changed_at=self._now())
            await SessionRepository(session).delete_all_for_user(existing.id)

    async def login(self, password: str) -> SessionGrant:
        """Check the password and start a session.

        When there is no account, the password is still checked against a throwaway hash so that a
        missing account and a wrong password take the same time to answer.
        """
        async with session_scope(self._session_factory) as session:
            users = UserRepository(session)
            user = await users.get_by_username(self._username)

            if user is None:
                verify_password(password, dummy_password_hash())
                raise InvalidCredentialsError("there is no administrator account yet")

            if not verify_password(password, user.password_hash):
                raise InvalidCredentialsError("the password is not correct")

            token = new_session_token()
            expires_at = self._now() + self._session_lifetime

            await SessionRepository(session).add(
                user_id=user.id,
                token_hash=hash_session_token(token),
                expires_at=expires_at,
            )
            return SessionGrant(token=token, username=user.username, expires_at=expires_at)

    async def resolve(self, token: str) -> User | None:
        """The account a session token belongs to, or None when it is not usable.

        An expired session is removed as it is found, so the table cleans itself as people use it.
        """
        if not token:
            return None

        async with session_scope(self._session_factory) as session:
            sessions = SessionRepository(session)
            token_hash = hash_session_token(token)
            record = await sessions.get_by_token_hash(token_hash)

            if record is None:
                return None

            if record.expires_at <= self._now():
                await sessions.delete(token_hash)
                return None

            return await UserRepository(session).get(record.user_id)

    async def logout(self, token: str) -> bool:
        """End a session. False means there was nothing to end."""
        if not token:
            return False

        async with session_scope(self._session_factory) as session:
            return await SessionRepository(session).delete(hash_session_token(token))

    async def change_password(self, *, current: str, new: str) -> bool:
        """Replace the password, given the current one.

        Every session is ended afterwards, so a password change signs out anyone holding an old
        cookie, including whoever made the change.
        """
        try:
            new_hash = hash_password(new)
        except ValueError as error:
            raise WeakPasswordError(str(error)) from error

        async with session_scope(self._session_factory) as session:
            users = UserRepository(session)
            user = await users.get_by_username(self._username)

            if user is None:
                verify_password(current, dummy_password_hash())
                raise InvalidCredentialsError("there is no administrator account yet")

            if not verify_password(current, user.password_hash):
                raise InvalidCredentialsError("the password is not correct")

            await users.set_password(user.id, new_hash, changed_at=self._now())
            await SessionRepository(session).delete_all_for_user(user.id)
            return True

    async def purge_expired(self) -> int:
        """Delete expired sessions and report how many went."""
        async with session_scope(self._session_factory) as session:
            return await SessionRepository(session).delete_expired(self._now())


__all__ = [
    "ADMIN_USERNAME",
    "SESSION_LIFETIME",
    "AuthError",
    "AuthService",
    "Authenticator",
    "InvalidCredentialsError",
    "SessionGrant",
    "WeakPasswordError",
]
