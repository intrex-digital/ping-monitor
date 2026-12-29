"""Test doubles shared by the API tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.models import User
from app.services.auth import InvalidCredentialsError, SessionGrant, TwoFactorRequiredError

PASSWORD = "correct horse battery staple"


class FakeAuthenticator:
    """An authenticator that answers from memory, so API tests need no database."""

    def __init__(
        self,
        *,
        username: str = "admin",
        password: str = PASSWORD,
        totp_code: str | None = None,
        role: str = "admin",
        user_id: int = 1,
    ) -> None:
        self._username = username
        self._password = password
        self._totp_code = totp_code
        self._role = role
        self._user_id = user_id
        self._tokens: dict[str, User] = {}
        self.login_attempts: list[str] = []

    async def login(
        self,
        password: str,
        *,
        username: str | None = None,
        totp_code: str | None = None,
    ) -> SessionGrant:
        self.login_attempts.append(password)
        if username is not None and username != self._username:
            raise InvalidCredentialsError("the username is not correct")
        if password != self._password:
            raise InvalidCredentialsError("the password is not correct")
        if self._totp_code is not None:
            if totp_code is None:
                raise TwoFactorRequiredError
            if totp_code != self._totp_code:
                raise InvalidCredentialsError("the two-factor code is not correct")

        token = f"token-{len(self._tokens) + 1}"
        self._tokens[token] = User(
            id=self._user_id,
            username=self._username,
            role=self._role,
        )
        return SessionGrant(
            token=token,
            username=self._username,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

    async def resolve(self, token: str) -> User | None:
        return self._tokens.get(token)

    async def logout(self, token: str) -> bool:
        return self._tokens.pop(token, None) is not None


class EmptyResult:
    def all(self) -> list[tuple[object, ...]]:
        return []


class EmptySession:
    async def __aenter__(self) -> EmptySession:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def execute(self, _statement: object) -> EmptyResult:
        return EmptyResult()


class EmptySessionFactory:
    def __call__(self) -> EmptySession:
        return EmptySession()


__all__ = ["PASSWORD", "EmptySessionFactory", "FakeAuthenticator"]
