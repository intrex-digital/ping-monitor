"""Tests for the audit log.

SECURITY.md asks for logins, failed logins and password changes to be recorded with a time and a
source address. The record goes to the `pulsemonitor.audit` logger, so these tests read it there.
"""

import logging

import pytest
from fastapi.testclient import TestClient

from app.core.audit import audit
from app.main import create_app
from tests.fakes import PASSWORD, FakeAuthenticator


def make_client() -> TestClient:
    return TestClient(create_app(FakeAuthenticator()))


def test_a_successful_login_is_recorded(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="pulsemonitor.audit")
    client = make_client()

    client.post("/api/auth/login", json={"password": PASSWORD})

    assert "event=login.succeeded" in caplog.text
    assert "client=testclient" in caplog.text


def test_a_failed_login_is_recorded_without_the_password(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="pulsemonitor.audit")
    client = make_client()

    client.post("/api/auth/login", json={"password": "not-the-password"})

    assert "event=login.failed" in caplog.text
    assert "not-the-password" not in caplog.text


def test_a_logout_is_recorded(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="pulsemonitor.audit")
    client = make_client()
    client.post("/api/auth/login", json={"password": PASSWORD})

    client.post("/api/auth/logout")

    assert "event=logout" in caplog.text


def test_an_audit_record_cannot_forge_a_new_line(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="pulsemonitor.audit")

    audit("host.created", client="1.2.3.4", name="evil\ninjected")

    assert "injected" in caplog.text
    assert "\ninjected" not in caplog.text
