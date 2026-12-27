"""Signing local accounts in and out.

One local account (ADR-009): a password, hashed with Argon2, and a server-side session whose token
the browser holds in an HttpOnly cookie. Nothing here knows about HTTP, so the API layer stays thin
and the rules below are testable on their own.
"""

import base64
import binascii
import hashlib
import hmac
import secrets
import struct
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Final, Protocol, runtime_checkable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.credentials import unprotect
from app.core.database import session_scope
from app.core.security import (
    dummy_password_hash,
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)
from app.models import DirectoryConfig, User
from app.repositories.users import SessionRepository, UserRepository

#: Legacy/default account name for existing installs and password-only API clients.
ADMIN_USERNAME: Final = "admin"

#: Long enough for a working day, short enough that a forgotten session does not last forever.
SESSION_LIFETIME: Final = timedelta(hours=12)


@dataclass(frozen=True, slots=True)
class SessionGrant:
    """What a successful sign in hands back."""

    token: str
    username: str
    expires_at: datetime
    role: str = "admin"


class AuthError(Exception):
    """A reason to refuse a sign in."""


class InvalidCredentialsError(AuthError):
    """The password did not match, or there is no account yet."""


class InvalidUsernameError(AuthError):
    """The requested initial username is outside the supported bounds."""


class TwoFactorRequiredError(AuthError):
    """The password was correct and this account needs a second factor."""


class WeakPasswordError(AuthError):
    """The password is shorter than the minimum."""


@runtime_checkable
class Authenticator(Protocol):
    """What the API needs from authentication.

    The routes depend on this rather than on `AuthService`, so the API can be tested without a
    database and the sign in flow can gain throttling (TASK-018) without the routes changing.
    """

    async def login(
        self,
        password: str,
        *,
        username: str | None = None,
        totp_code: str | None = None,
    ) -> SessionGrant:
        """Check the password and start a session."""
        ...

    async def resolve(self, token: str) -> User | None:
        """The account a session token belongs to, or None."""
        ...

    async def logout(self, token: str) -> bool:
        """End a session."""
        ...


class AuthService:
    """The rules for local accounts and their sessions."""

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

    async def configure_admin(self, password: str, *, username: str | None = None) -> None:
        """Create the administrator, or replace its password.

        This is what the installer and the setup script call; it is deliberately separate from
        `change_password`, which needs the current password. Once an administrator exists, its
        username is preserved during upgrades.
        """
        chosen_username = self._username if username is None else username.strip()
        if not 3 <= len(chosen_username) <= 100:
            raise InvalidUsernameError("the username must be between 3 and 100 characters")

        try:
            password_hash = hash_password(password)
        except ValueError as error:
            raise WeakPasswordError(str(error)) from error

        async with session_scope(self._session_factory) as session:
            users = UserRepository(session)
            existing = await users.get_first_admin()

            if existing is None:
                if await users.count() > 0:
                    raise AuthError("an administrator account could not be found to update")
                await users.add(username=chosen_username, password_hash=password_hash)
                return

            await users.set_password(existing.id, password_hash, changed_at=self._now())
            await SessionRepository(session).delete_all_for_user(existing.id)

    async def login(
        self,
        password: str,
        *,
        username: str | None = None,
        totp_code: str | None = None,
    ) -> SessionGrant:
        """Check the password and start a session.

        When there is no account, the password is still checked against a throwaway hash so that a
        missing account and a wrong password take the same time to answer.
        """
        async with session_scope(self._session_factory) as session:
            users = UserRepository(session)
            chosen_username = (username or self._username).strip()
            user = await users.get_by_username(chosen_username)

            if user is not None:
                if not user.enabled:
                    raise InvalidCredentialsError("the account is disabled")
                if user.locked_until is not None and user.locked_until > self._now():
                    raise InvalidCredentialsError("the account is temporarily locked")

            if user is None or user.directory_subject is not None:
                directory = await session.scalar(select(DirectoryConfig).limit(1))
                if user is None and (directory is None or not directory.enabled):
                    verify_password(password, dummy_password_hash())
                    raise InvalidCredentialsError("there is no administrator account yet")

                directory_ok = (
                    directory is not None
                    and directory.enabled
                    and await _directory_login(directory, chosen_username, password)
                )
                if not directory_ok:
                    password_hash = (
                        user.password_hash if user is not None else dummy_password_hash()
                    )
                    verify_password(password, password_hash)
                    if user is not None:
                        user.failed_attempts = getattr(user, "failed_attempts", 0) + 1
                        if user.failed_attempts >= 5:
                            user.locked_until = self._now() + timedelta(minutes=15)
                    raise InvalidCredentialsError("the password is not correct")
                if user is None:
                    user = await users.add(
                        username=chosen_username,
                        password_hash=dummy_password_hash(),
                    )
                    user.role = "viewer"
                    user.directory_subject = chosen_username
                    await session.flush()
            else:
                if not verify_password(password, user.password_hash):
                    user.failed_attempts = getattr(user, "failed_attempts", 0) + 1
                    if user.failed_attempts >= 5:
                        user.locked_until = self._now() + timedelta(minutes=15)
                    raise InvalidCredentialsError("the password is not correct")
            if user.totp_enabled:
                if totp_code is None:
                    raise TwoFactorRequiredError
                secret = unprotect(user.totp_secret or "")
                if not _verify_totp(secret, totp_code):
                    raise InvalidCredentialsError("the two-factor code is not correct")

            token = new_session_token()
            expires_at = self._now() + self._session_lifetime

            await SessionRepository(session).add(
                user_id=user.id,
                token_hash=hash_session_token(token),
                expires_at=expires_at,
            )
            user.failed_attempts = 0
            user.locked_until = None
            return SessionGrant(
                token=token,
                username=user.username,
                expires_at=expires_at,
                role=getattr(user, "role", "admin"),
            )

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

    async def change_password(self, *, current: str, new: str, username: str | None = None) -> bool:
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
            user = await users.get_by_username(username or self._username)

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


def _base32_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _verify_totp(secret: str, code: str) -> bool:
    try:
        key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8), casefold=True)
        timestamp = int(time.time()) // 30
        for counter in (timestamp - 1, timestamp, timestamp + 1):
            message = struct.pack(">Q", counter)
            digest = hmac.new(key, message, hashlib.sha1).digest()
            offset = digest[-1] & 0x0F
            value = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
            if hmac.compare_digest(code, f"{value:06d}"):
                return True
    except (ValueError, binascii.Error):
        return False
    return False


async def _directory_login(
    directory: DirectoryConfig,
    username: str,
    password: str,
) -> bool:
    if not directory.server or not directory.base_dn:
        return False
    try:
        from ldap3 import SUBTREE, Connection, Server

        server = Server(directory.server, get_info=None)
        bind_password = ""
        if directory.bind_user and directory.encrypted_bind_password:
            from app.core.credentials import unprotect

            bind_password = unprotect(directory.encrypted_bind_password)
        bind = Connection(
            server,
            user=directory.bind_user,
            password=bind_password,
            auto_bind=True,
        )
        search_filter = directory.user_filter.replace("{username}", username)
        found = bind.search(
            directory.base_dn,
            search_filter,
            search_scope=SUBTREE,
            attributes=["dn"],
        )
        if not found or not bind.entries:
            bind.unbind()
            return False
        user_dn = str(bind.entries[0].entry_dn)
        bind.unbind()
        user_connection = Connection(server, user=user_dn, password=password, auto_bind=True)
        authenticated = user_connection.bound
        user_connection.unbind()
        return bool(authenticated)
    except Exception:
        return False


__all__ = [
    "ADMIN_USERNAME",
    "SESSION_LIFETIME",
    "AuthError",
    "AuthService",
    "Authenticator",
    "InvalidCredentialsError",
    "InvalidUsernameError",
    "SessionGrant",
    "TwoFactorRequiredError",
    "WeakPasswordError",
]
