"""Tests that nothing except signing in is reachable without a session.

The list of protected routes comes from the application's own OpenAPI schema, so a route added later
is covered without anyone remembering to add it here.
"""

from fastapi.testclient import TestClient

from app.main import API_PREFIX, create_app
from tests.fakes import PASSWORD, FakeAuthenticator

# Signing in is the way to get a session, and signing out with no session is harmless.
PUBLIC_PATHS = {f"{API_PREFIX}/auth/login", f"{API_PREFIX}/auth/logout"}


def protected_paths() -> list[str]:
    paths = create_app(FakeAuthenticator()).openapi()["paths"]
    return [path for path in paths if path.startswith(API_PREFIX) and path not in PUBLIC_PATHS]


def test_the_application_has_protected_routes() -> None:
    assert protected_paths(), "if this fails, the auth tests are checking nothing"


def test_health_and_the_session_check_are_protected() -> None:
    paths = protected_paths()

    assert f"{API_PREFIX}/health" in paths
    assert f"{API_PREFIX}/auth/session" in paths


def test_every_protected_route_refuses_a_visitor_without_a_session() -> None:
    client = TestClient(create_app(FakeAuthenticator()))

    for path in protected_paths():
        response = client.get(path)
        assert response.status_code == 401, f"{path} answered {response.status_code}"


def test_a_refusal_does_not_say_what_the_route_does() -> None:
    client = TestClient(create_app(FakeAuthenticator()))

    response = client.get(f"{API_PREFIX}/health")

    assert response.json() == {"detail": "sign in first"}


def test_every_protected_route_works_once_signed_in() -> None:
    client = TestClient(create_app(FakeAuthenticator()))
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})

    for path in protected_paths():
        response = client.get(path)
        assert response.status_code == 200, f"{path} answered {response.status_code}"


def test_a_session_that_was_signed_out_no_longer_works() -> None:
    client = TestClient(create_app(FakeAuthenticator()))
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})
    client.post(f"{API_PREFIX}/auth/logout")

    for path in protected_paths():
        assert client.get(path).status_code == 401, path


def test_signing_in_is_the_only_route_that_needs_no_session() -> None:
    client = TestClient(create_app(FakeAuthenticator()))

    response = client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})

    assert response.status_code == 200
    assert f"{API_PREFIX}/auth/login" not in protected_paths()
