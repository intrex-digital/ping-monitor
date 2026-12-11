"""Tests for password hashing and session tokens."""

import re

import pytest

from app.core.security import (
    MIN_PASSWORD_LENGTH,
    dummy_password_hash,
    hash_password,
    hash_session_token,
    new_session_token,
    verify_password,
)

PASSWORD = "correct horse battery staple"


def test_a_password_hash_is_argon2id() -> None:
    assert hash_password(PASSWORD).startswith("$argon2id$")


def test_the_right_password_verifies() -> None:
    assert verify_password(PASSWORD, hash_password(PASSWORD)) is True


def test_a_wrong_password_does_not_verify() -> None:
    assert verify_password("something else entirely", hash_password(PASSWORD)) is False


def test_a_prefix_of_the_password_does_not_verify() -> None:
    assert verify_password(PASSWORD[:-1], hash_password(PASSWORD)) is False


def test_the_same_password_hashes_differently_each_time() -> None:
    # Different salts, which is what stops two accounts with the same password looking the same.
    assert hash_password(PASSWORD) != hash_password(PASSWORD)


def test_a_short_password_is_refused() -> None:
    with pytest.raises(ValueError, match=f"at least {MIN_PASSWORD_LENGTH} characters"):
        hash_password("short")


def test_a_damaged_hash_counts_as_a_failed_check() -> None:
    assert verify_password(PASSWORD, "not a hash at all") is False


def test_a_session_token_is_long_and_url_safe() -> None:
    token = new_session_token()

    assert len(token) >= 40
    assert re.fullmatch(r"[A-Za-z0-9_-]+", token) is not None


def test_session_tokens_do_not_repeat() -> None:
    assert len({new_session_token() for _ in range(100)}) == 100


def test_hashing_a_session_token_is_deterministic() -> None:
    token = new_session_token()

    assert hash_session_token(token) == hash_session_token(token)
    assert len(hash_session_token(token)) == 64


def test_two_session_tokens_hash_differently() -> None:
    assert hash_session_token(new_session_token()) != hash_session_token(new_session_token())


def test_the_dummy_hash_is_built_once() -> None:
    assert dummy_password_hash() is dummy_password_hash()
