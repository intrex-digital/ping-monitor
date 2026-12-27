"""Integration tests for the auth service.

Each test uses its own administrator name, so they cannot interfere with each other or with a real
account in the same database.
"""

import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import create_engine, create_session_factory, session_scope
from app.core.security import hash_session_token
from app.models import DirectoryConfig, User, UserSession
from app.repositories import UserRepository
from app.services import auth as auth_module
from app.services.auth import (
    SESSION_LIFETIME,
    AuthService,
    InvalidCredentialsError,
    TwoFactorRequiredError,
    WeakPasswordError,
)
from app.services.phase11 import Phase11InvalidError, Phase11Service

pytestmark = pytest.mark.integration

PASSWORD = "correct horse battery staple"
OTHER_PASSWORD = "a different long passphrase"


@dataclass
class Clock:
    """A clock the test can move forward."""

    current: datetime = field(default_factory=lambda: datetime.now(UTC))

    def __call__(self) -> datetime:
        return self.current

    def advance(self, delta: timedelta) -> None:
        self.current += delta


@dataclass
class Fixture:
    service: AuthService
    factory: async_sessionmaker[AsyncSession]
    clock: Clock
    username: str
    usernames: set[str] = field(default_factory=set)


@pytest.fixture
async def auth(database_url: str) -> AsyncIterator[Fixture]:
    engine = create_engine(database_url)
    factory = create_session_factory(engine)
    username = f"admin-{uuid.uuid4().hex[:10]}"
    clock = Clock()
    service = AuthService(factory, username=username, now=clock)

    try:
        fixture = Fixture(
            service=service,
            factory=factory,
            clock=clock,
            username=username,
            usernames={username},
        )
        yield fixture
    finally:
        async with session_scope(factory) as session:
            users = UserRepository(session)
            for name in fixture.usernames:
                user = await users.get_by_username(name)
                if user is not None:
                    await session.delete(user)
        await engine.dispose()


async def test_there_is_no_account_until_one_is_created(auth: Fixture) -> None:
    assert await auth.service.is_configured() is False

    await auth.service.configure_admin(PASSWORD)

    assert await auth.service.is_configured() is True


async def test_signing_in_with_the_right_password_starts_a_session(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)

    grant = await auth.service.login(PASSWORD)

    assert grant.username == auth.username
    assert grant.token
    assert grant.expires_at > auth.clock.current


async def test_signing_in_with_the_wrong_password_is_refused(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)

    with pytest.raises(InvalidCredentialsError, match="not correct"):
        await auth.service.login(OTHER_PASSWORD)


async def test_signing_in_before_an_account_exists_is_refused(auth: Fixture) -> None:
    with pytest.raises(InvalidCredentialsError, match="no administrator account"):
        await auth.service.login(PASSWORD)


async def test_a_session_token_resolves_to_the_account(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    grant = await auth.service.login(PASSWORD)

    user = await auth.service.resolve(grant.token)

    assert user is not None
    assert user.username == auth.username


async def test_an_unknown_token_resolves_to_nothing(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)

    assert await auth.service.resolve("not-a-real-token") is None
    assert await auth.service.resolve("") is None


async def test_only_the_hash_of_the_token_is_stored(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    grant = await auth.service.login(PASSWORD)

    async with session_scope(auth.factory) as session:
        stored = (await session.execute(select(UserSession.token_hash))).scalars().all()

    assert stored == [hash_session_token(grant.token)]
    assert grant.token not in stored


async def test_a_session_expires(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    grant = await auth.service.login(PASSWORD)

    auth.clock.advance(SESSION_LIFETIME + timedelta(seconds=1))

    assert await auth.service.resolve(grant.token) is None


async def test_an_expired_session_is_removed_when_it_is_found(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    grant = await auth.service.login(PASSWORD)
    auth.clock.advance(SESSION_LIFETIME + timedelta(seconds=1))

    await auth.service.resolve(grant.token)

    async with session_scope(auth.factory) as session:
        remaining = (
            (
                await session.execute(
                    select(UserSession).where(
                        UserSession.token_hash == hash_session_token(grant.token)
                    )
                )
            )
            .scalars()
            .all()
        )

    assert remaining == []


async def test_signing_out_ends_the_session(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    grant = await auth.service.login(PASSWORD)

    assert await auth.service.logout(grant.token) is True
    assert await auth.service.resolve(grant.token) is None
    assert await auth.service.logout(grant.token) is False


async def test_changing_the_password_needs_the_current_one(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)

    with pytest.raises(InvalidCredentialsError):
        await auth.service.change_password(current=OTHER_PASSWORD, new="yet another passphrase")


async def test_changing_the_password_replaces_it(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)

    assert await auth.service.change_password(current=PASSWORD, new=OTHER_PASSWORD) is True

    with pytest.raises(InvalidCredentialsError):
        await auth.service.login(PASSWORD)

    grant = await auth.service.login(OTHER_PASSWORD)
    assert grant.username == auth.username


async def test_changing_the_password_signs_every_session_out(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    first = await auth.service.login(PASSWORD)
    second = await auth.service.login(PASSWORD)

    await auth.service.change_password(current=PASSWORD, new=OTHER_PASSWORD)

    assert await auth.service.resolve(first.token) is None
    assert await auth.service.resolve(second.token) is None


async def test_configuring_again_replaces_the_password(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    old_grant = await auth.service.login(PASSWORD)

    await auth.service.configure_admin(OTHER_PASSWORD)

    assert await auth.service.resolve(old_grant.token) is None
    assert (await auth.service.login(OTHER_PASSWORD)).username == auth.username


async def test_installer_username_is_used_only_when_creating_the_first_admin(
    auth: Fixture,
) -> None:
    username = f"first-{uuid.uuid4().hex[:10]}"
    auth.usernames.add(username)

    await auth.service.configure_admin(PASSWORD, username=username)
    first = await auth.service.login(PASSWORD, username=username)
    await auth.service.configure_admin(OTHER_PASSWORD, username="different-name")

    with pytest.raises(InvalidCredentialsError):
        await auth.service.login(PASSWORD, username=username)
    replacement = await auth.service.login(OTHER_PASSWORD, username=username)

    assert first.username == replacement.username == username


async def test_the_installer_created_admin_cannot_be_deleted(auth: Fixture) -> None:
    username = f"first-{uuid.uuid4().hex[:10]}"
    auth.usernames.add(username)
    await auth.service.configure_admin(PASSWORD, username=username)

    async with session_scope(auth.factory) as session:
        user = await UserRepository(session).get_by_username(username)
        assert user is not None
        user_id = user.id

    with pytest.raises(Phase11InvalidError, match="first administrator"):
        await Phase11Service(auth.factory).delete_user(user_id)


async def test_directory_users_can_sign_in_after_initial_provisioning(
    auth: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    username = f"directory-{uuid.uuid4().hex[:10]}"
    auth.usernames.add(username)
    attempts: list[tuple[str, str]] = []

    async def authenticate(
        _directory: DirectoryConfig,
        requested_username: str,
        password: str,
    ) -> bool:
        attempts.append((requested_username, password))
        return password == PASSWORD

    monkeypatch.setattr(auth_module, "_directory_login", authenticate)
    async with session_scope(auth.factory) as session:
        configured_directory = DirectoryConfig(
            enabled=True,
            server="ldap://directory.example.test",
            base_dn="dc=example,dc=test",
        )
        session.add(configured_directory)
        await session.flush()
        directory_id = configured_directory.id

    try:
        first = await auth.service.login(PASSWORD, username=username)
        second = await auth.service.login(PASSWORD, username=username)
    finally:
        async with session_scope(auth.factory) as session:
            directory_record = await session.get(DirectoryConfig, directory_id)
            if directory_record is not None:
                await session.delete(directory_record)

    assert first.role == second.role == "viewer"
    assert attempts == [(username, PASSWORD), (username, PASSWORD)]


async def test_totp_login_requests_a_code_then_verifies_the_protected_secret(
    auth: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    await auth.service.configure_admin(PASSWORD)
    async with session_scope(auth.factory) as session:
        user = await UserRepository(session).get_by_username(auth.username)
        assert user is not None
        user.totp_secret = "protected-secret"
        user.totp_enabled = True

    monkeypatch.setattr(
        auth_module,
        "unprotect",
        lambda secret: "totp-secret" if secret == "protected-secret" else secret,
    )
    monkeypatch.setattr(
        auth_module,
        "_verify_totp",
        lambda secret, code: secret == "totp-secret" and code == "123456",
    )

    with pytest.raises(TwoFactorRequiredError):
        await auth.service.login(PASSWORD, username=auth.username)
    with pytest.raises(InvalidCredentialsError, match="two-factor"):
        await auth.service.login(PASSWORD, username=auth.username, totp_code="000000")

    grant = await auth.service.login(
        PASSWORD,
        username=auth.username,
        totp_code="123456",
    )

    assert grant.username == auth.username


async def test_a_short_password_is_refused(auth: Fixture) -> None:
    with pytest.raises(WeakPasswordError, match="at least"):
        await auth.service.configure_admin("short")

    await auth.service.configure_admin(PASSWORD)
    with pytest.raises(WeakPasswordError, match="at least"):
        await auth.service.change_password(current=PASSWORD, new="short")


async def test_expired_sessions_can_be_purged(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    await auth.service.login(PASSWORD)
    auth.clock.advance(SESSION_LIFETIME + timedelta(hours=1))

    purged = await auth.service.purge_expired()

    assert purged == 1


async def test_a_session_must_last_longer_than_nothing(auth: Fixture) -> None:
    with pytest.raises(ValueError, match="longer than nothing"):
        AuthService(auth.factory, session_lifetime=timedelta(0))


async def test_the_account_name_is_admin_by_default(database_url: str) -> None:
    engine = create_engine(database_url)
    try:
        service = AuthService(create_session_factory(engine))
        assert service.username == "admin"
    finally:
        await engine.dispose()


async def test_a_changed_password_is_stamped(auth: Fixture) -> None:
    await auth.service.configure_admin(PASSWORD)
    await auth.service.change_password(current=PASSWORD, new=OTHER_PASSWORD)

    async with session_scope(auth.factory) as session:
        user = (
            await session.execute(select(User).where(User.username == auth.username))
        ).scalar_one()

    assert user.password_changed_at is not None
