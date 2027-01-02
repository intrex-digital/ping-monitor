"""Users, role, site scope and TOTP."""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import secrets
import struct
import time
from datetime import UTC, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.audit import audit
from app.core.credentials import protect
from app.core.database import session_scope
from app.core.security import hash_password
from app.models import Site, User, UserSiteScope
from app.schemas.phase11 import (
    TotpSetupRead,
    UserUpdate,
    UserWrite,
)


class Phase11Error(Exception):
    pass


class Phase11NotFoundError(Phase11Error):
    pass


class Phase11ConflictError(Phase11Error):
    pass


class Phase11InvalidError(Phase11Error):
    pass


class Phase11Service:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self._session_factory = session_factory

    async def users(self) -> list[tuple[User, list[int]]]:
        async with session_scope(self._session_factory) as session:
            users = list((await session.execute(select(User).order_by(User.username))).scalars())
            rows: list[tuple[User, list[int]]] = []
            for user in users:
                site_ids = list(
                    (
                        await session.execute(
                            select(UserSiteScope.site_id)
                            .where(UserSiteScope.user_id == user.id)
                            .order_by(UserSiteScope.site_id)
                        )
                    ).scalars()
                )
                rows.append((user, site_ids))
            return rows

    async def create_user(self, payload: UserWrite) -> tuple[User, list[int]]:
        async with session_scope(self._session_factory) as session:
            existing = await session.scalar(
                select(User.id).where(User.username == payload.username.strip())
            )
            if existing is not None:
                raise Phase11ConflictError("a user with that username already exists")
            if payload.site_ids:
                found = set(
                    (
                        await session.execute(select(Site.id).where(Site.id.in_(payload.site_ids)))
                    ).scalars()
                )
                missing = set(payload.site_ids) - found
                if missing:
                    raise Phase11NotFoundError(
                        f"sites do not exist: {', '.join(map(str, sorted(missing)))}"
                    )
            try:
                password_hash = hash_password(payload.password)
            except ValueError as error:
                raise Phase11InvalidError(str(error)) from error
            user = User(
                username=payload.username.strip(),
                password_hash=password_hash,
                role=payload.role,
                enabled=payload.enabled,
                totp_enabled=False,
                failed_attempts=0,
                created_at=datetime.now(UTC),
            )
            session.add(user)
            await session.flush()
            session.add_all(
                UserSiteScope(user_id=user.id, site_id=site_id)
                for site_id in dict.fromkeys(payload.site_ids)
            )
            await session.flush()
            await session.refresh(user)
            audit("user.created", user_id=user.id, username=user.username, role=user.role)
            return user, payload.site_ids

    async def update_user(self, user_id: int, payload: UserUpdate) -> tuple[User, list[int]]:
        async with session_scope(self._session_factory) as session:
            user = await session.get(User, user_id)
            if user is None:
                raise Phase11NotFoundError("user does not exist")
            if payload.password is not None:
                try:
                    user.password_hash = hash_password(payload.password)
                except ValueError as error:
                    raise Phase11InvalidError(str(error)) from error
                user.password_changed_at = datetime.now(UTC)
            if payload.role is not None:
                user.role = payload.role
            if payload.enabled is not None:
                user.enabled = payload.enabled
            if payload.site_ids is not None:
                found = set(
                    (
                        await session.execute(select(Site.id).where(Site.id.in_(payload.site_ids)))
                    ).scalars()
                )
                missing = set(payload.site_ids) - found
                if missing:
                    raise Phase11NotFoundError(
                        f"sites do not exist: {', '.join(map(str, sorted(missing)))}"
                    )
                await session.execute(delete(UserSiteScope).where(UserSiteScope.user_id == user_id))
                session.add_all(
                    UserSiteScope(user_id=user_id, site_id=site_id)
                    for site_id in dict.fromkeys(payload.site_ids)
                )
            await session.flush()
            site_ids = list(
                (
                    await session.execute(
                        select(UserSiteScope.site_id)
                        .where(UserSiteScope.user_id == user_id)
                        .order_by(UserSiteScope.site_id)
                    )
                ).scalars()
            )
            audit("user.updated", user_id=user.id, username=user.username, role=user.role)
            return user, site_ids

    async def delete_user(self, user_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            user = await session.get(User, user_id)
            if user is None:
                raise Phase11NotFoundError("user does not exist")
            first_admin = await session.scalar(
                select(User).where(User.role == "admin").order_by(User.id).limit(1)
            )
            if first_admin is not None and user.id == first_admin.id:
                raise Phase11InvalidError("the first administrator account cannot be deleted")
            await session.delete(user)
            audit("user.deleted", user_id=user_id, username=user.username)

    async def totp_setup(self, user_id: int) -> TotpSetupRead:
        async with session_scope(self._session_factory) as session:
            user = await session.get(User, user_id)
            if user is None:
                raise Phase11NotFoundError("user does not exist")
            secret = _totp_secret()
            user.totp_secret = protect(secret)
            await session.flush()
            issuer = "PulseMonitor"
            uri = (
                f"otpauth://totp/{issuer}:{user.username}"
                f"?secret={secret}&issuer={issuer}&digits=6&period=30"
            )
            audit("totp.setup", user_id=user.id, username=user.username)
            return TotpSetupRead(secret=secret, provisioning_uri=uri)

    async def totp_verify(self, user_id: int, code: str) -> bool:
        from app.core.credentials import unprotect

        async with session_scope(self._session_factory) as session:
            user = await session.get(User, user_id)
            if user is None:
                raise Phase11NotFoundError("user does not exist")
            if not user.totp_secret:
                raise Phase11InvalidError("TOTP is not configured")
            secret = unprotect(user.totp_secret)
            if not _verify_totp(secret, code):
                raise Phase11InvalidError("the TOTP code is not valid")
            user.totp_enabled = True
            audit("totp.enabled", user_id=user.id, username=user.username)
            return True

    async def disable_totp(self, user_id: int) -> None:
        async with session_scope(self._session_factory) as session:
            user = await session.get(User, user_id)
            if user is None:
                raise Phase11NotFoundError("user does not exist")
            user.totp_secret = None
            user.totp_enabled = False
            audit("totp.disabled", user_id=user.id, username=user.username)



def _totp_secret() -> str:
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _verify_totp(secret: str, code: str) -> bool:
    try:
        key = base64.b32decode(secret.upper() + "=" * ((8 - len(secret) % 8) % 8), casefold=True)
        timestamp = int(time.time()) // 30
        for counter in (timestamp - 1, timestamp, timestamp + 1):
            digest = hmac.new(
                key,
                struct.pack(">Q", counter),
                hashlib.sha1,
            ).digest()
            offset = digest[-1] & 0x0F
            value = (struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF) % 1_000_000
            if hmac.compare_digest(code, f"{value:06d}"):
                return True
    except (ValueError, binascii.Error):
        return False
    return False


__all__ = [
    "Phase11ConflictError",
    "Phase11Error",
    "Phase11InvalidError",
    "Phase11NotFoundError",
    "Phase11Service",
]
