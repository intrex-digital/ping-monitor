"""Password hashing and session tokens.

Argon2id hashes the password (ADR-009) and the database only ever sees a SHA-256 hash of the session
token, so a copy of the sessions table cannot be used to sign in.
"""

import hashlib
import secrets
from functools import cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

#: A password a person has to think about, rather than something an installer generates.
MIN_PASSWORD_LENGTH = 12

#: 32 bytes of randomness, which token_urlsafe renders as 43 URL-safe characters.
SESSION_TOKEN_BYTES = 32

_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash a password with Argon2id. The result carries its own parameters and salt."""
    if len(password) < MIN_PASSWORD_LENGTH:
        raise ValueError(f"the password must be at least {MIN_PASSWORD_LENGTH} characters")
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Check a password against a stored hash.

    A hash that cannot be read counts as a failed check rather than an error, because the caller is
    deciding whether someone may sign in.
    """
    try:
        return _hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


def new_session_token() -> str:
    """A fresh session token, to go in the cookie."""
    return secrets.token_urlsafe(SESSION_TOKEN_BYTES)


def hash_session_token(token: str) -> str:
    """What the sessions table stores in place of the token."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


@cache
def dummy_password_hash() -> str:
    """A hash to check against when there is no account, so a missing account and a wrong password
    take the same time to answer.
    """
    return _hasher.hash(secrets.token_urlsafe(SESSION_TOKEN_BYTES))


__all__ = [
    "MIN_PASSWORD_LENGTH",
    "SESSION_TOKEN_BYTES",
    "dummy_password_hash",
    "hash_password",
    "hash_session_token",
    "new_session_token",
    "verify_password",
]
