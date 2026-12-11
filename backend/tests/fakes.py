"""Test doubles shared by the API tests."""

from datetime import UTC, datetime, timedelta

from app.models import User
from app.services.auth import InvalidCredentialsError, SessionGrant

PASSWORD = "correct horse battery staple"


class FakeAuthenticator:
    """An authenticator that answers from memory, so API tests need no database."""

    def __init__(self, *, username: str = "admin", password: str = PASSWORD) -> None:
        self._username = username
        self._password = password
        self._tokens: dict[str, User] = {}
        self.login_attempts: list[str] = []

    async def login(self, password: str) -> SessionGrant:
        self.login_attempts.append(password)
        if password != self._password:
            raise InvalidCredentialsError("the password is not correct")

        token = f"token-{len(self._tokens) + 1}"
        self._tokens[token] = User(username=self._username)
        return SessionGrant(
            token=token,
            username=self._username,
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )

    async def resolve(self, token: str) -> User | None:
        return self._tokens.get(token)

    async def logout(self, token: str) -> bool:
        return self._tokens.pop(token, None) is not None


__all__ = ["PASSWORD", "FakeAuthenticator"]
