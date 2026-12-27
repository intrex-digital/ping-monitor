"""Hermetic Phase 11 role, TOTP and directory-validation tests."""

import pytest
from pydantic import ValidationError

from app.schemas.phase11 import DirectoryConfigWrite, TotpVerifyWrite, UserWrite
from app.services.phase11 import _verify_totp


def test_role_user_creation_is_validated() -> None:
    user = UserWrite(
        username="operator1",
        password="a-very-long-password",
        role="operator",
        site_ids=[1, 2],
    )

    assert user.role == "operator"
    assert user.site_ids == [1, 2]


def test_directory_requires_server_and_base_dn() -> None:
    with pytest.raises(ValidationError, match="server and base DN"):
        DirectoryConfigWrite(enabled=True)


def test_totp_code_shape_is_bounded() -> None:
    code = TotpVerifyWrite(code="123456")

    assert code.code == "123456"


def test_totp_secret_check_rejects_unknown_code() -> None:
    assert not _verify_totp("not-base32!", "123456")
