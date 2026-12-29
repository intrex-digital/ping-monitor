"""Hermetic Phase 11 role, TOTP and directory-validation tests."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import create_app
from app.schemas.phase11 import DirectoryConfigWrite, TotpVerifyWrite, UserWrite
from app.services.phase11 import _verify_totp
from tests.fakes import PASSWORD, FakeAuthenticator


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


def test_user_and_directory_management_reads_require_an_administrator() -> None:
    client = TestClient(create_app(FakeAuthenticator(role="viewer")))
    login = client.post("/api/auth/login", json={"password": PASSWORD})

    assert login.status_code == 200
    for path in ("/api/phase11/users", "/api/phase11/directory"):
        assert client.get(path).status_code == 403
