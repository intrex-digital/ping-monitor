"""Tests for the authentication endpoints."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.api.deps import SESSION_COOKIE
from app.main import create_app
from app.services.throttle import LoginThrottle, ThrottlePolicy
from tests.fakes import PASSWORD, FakeAuthenticator


def make_client() -> tuple[TestClient, FakeAuthenticator]:
    authenticator = FakeAuthenticator()
    return TestClient(create_app(authenticator)), authenticator


def make_throttled_client(
    *, free_attempts: int = 1, block_after: int = 3
) -> tuple[TestClient, LoginThrottle]:
    """A client whose throttle does not sleep, so the tests stay fast."""
    throttle = LoginThrottle(
        ThrottlePolicy(
            free_attempts=free_attempts,
            block_after=block_after,
            base_delay_seconds=0.0,
            max_delay_seconds=0.0,
            block_for=timedelta(minutes=5),
        )
    )
    return TestClient(create_app(FakeAuthenticator(), throttle)), throttle


def test_signing_in_returns_the_account_and_sets_the_cookie() -> None:
    client, _ = make_client()

    response = client.post("/api/auth/login", json={"password": PASSWORD})

    assert response.status_code == 200
    assert response.json() == {"username": "admin"}

    cookie = response.headers["set-cookie"]
    assert SESSION_COOKIE in cookie
    assert "httponly" in cookie.lower()
    assert "samesite=strict" in cookie.lower()


def test_two_factor_is_requested_only_after_the_username_and_password_match() -> None:
    authenticator = FakeAuthenticator(totp_code="123456")
    client = TestClient(create_app(authenticator))

    first_step = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": PASSWORD},
    )

    assert first_step.status_code == 200
    assert first_step.json() == {"requires_two_factor": True}
    assert SESSION_COOKIE not in first_step.headers.get("set-cookie", "")

    second_step = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": PASSWORD, "totp_code": "123456"},
    )

    assert second_step.status_code == 200
    assert second_step.json() == {"username": "admin"}
    assert SESSION_COOKIE in second_step.headers["set-cookie"]


def test_an_invalid_two_factor_code_does_not_start_a_session() -> None:
    authenticator = FakeAuthenticator(totp_code="123456")
    client = TestClient(create_app(authenticator))

    response = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": PASSWORD, "totp_code": "000000"},
    )

    assert response.status_code == 401
    assert SESSION_COOKIE not in response.headers.get("set-cookie", "")


def test_a_wrong_password_is_refused() -> None:
    client, _ = make_client()

    response = client.post("/api/auth/login", json={"password": "not the password"})

    assert response.status_code == 401
    assert SESSION_COOKIE not in response.headers.get("set-cookie", "")


def test_a_missing_password_is_refused_before_any_check() -> None:
    client, authenticator = make_client()

    response = client.post("/api/auth/login", json={"password": ""})

    assert response.status_code == 422
    assert authenticator.login_attempts == []


def test_the_refusal_does_not_say_whether_an_account_exists() -> None:
    client, _ = make_client()

    first = client.post("/api/auth/login", json={"password": "wrong one"})
    second = client.post("/api/auth/login", json={"password": "wrong again"})

    assert first.status_code == second.status_code == 401
    assert first.json() == second.json()


def test_the_session_endpoint_needs_a_cookie() -> None:
    client, _ = make_client()

    assert client.get("/api/auth/session").status_code == 401


def test_the_session_endpoint_reports_who_is_signed_in() -> None:
    client, _ = make_client()
    client.post("/api/auth/login", json={"password": PASSWORD})

    response = client.get("/api/auth/session")

    assert response.status_code == 200
    assert response.json() == {"username": "admin"}


def test_a_forged_cookie_is_refused() -> None:
    client, _ = make_client()
    client.cookies.set(SESSION_COOKIE, "a-token-that-was-never-issued")

    assert client.get("/api/auth/session").status_code == 401


def test_signing_out_ends_the_session() -> None:
    client, authenticator = make_client()
    client.post("/api/auth/login", json={"password": PASSWORD})

    response = client.post("/api/auth/logout")

    assert response.status_code == 204
    assert client.get("/api/auth/session").status_code == 401
    assert authenticator.login_attempts == [PASSWORD]


def test_signing_out_without_a_session_is_harmless() -> None:
    client, _ = make_client()

    assert client.post("/api/auth/logout").status_code == 204


def test_each_failed_attempt_is_counted() -> None:
    client, throttle = make_throttled_client()

    client.post("/api/auth/login", json={"password": "wrong password"})

    assert len(throttle) == 1


def test_a_client_that_keeps_guessing_is_refused() -> None:
    client, _ = make_throttled_client(free_attempts=1, block_after=3)
    for _ in range(3):
        client.post("/api/auth/login", json={"password": "wrong password"})

    response = client.post("/api/auth/login", json={"password": "wrong password"})

    assert response.status_code == 429
    assert "Try again" in response.json()["detail"]


def test_the_refusal_says_how_long_to_wait() -> None:
    client, _ = make_throttled_client(free_attempts=1, block_after=2)
    for _ in range(2):
        client.post("/api/auth/login", json={"password": "wrong password"})

    response = client.post("/api/auth/login", json={"password": PASSWORD})

    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) >= 1


def test_a_correct_password_clears_the_count() -> None:
    client, throttle = make_throttled_client(free_attempts=1, block_after=3)
    client.post("/api/auth/login", json={"password": "wrong password"})

    client.post("/api/auth/login", json={"password": PASSWORD})

    assert len(throttle) == 0


def test_a_refused_attempt_does_not_start_a_session() -> None:
    client, _ = make_throttled_client(free_attempts=0, block_after=1)
    client.post("/api/auth/login", json={"password": "wrong password"})

    response = client.post("/api/auth/login", json={"password": PASSWORD})

    assert response.status_code == 429
    assert SESSION_COOKIE not in response.headers.get("set-cookie", "")
