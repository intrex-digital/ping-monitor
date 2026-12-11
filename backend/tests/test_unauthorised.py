"""Tests that nothing except signing in is reachable without a session.

The list of protected operations comes from the application's own OpenAPI schema, so a route added
later is covered without anyone remembering to add it here.
"""

from fastapi.testclient import TestClient

from app.main import API_PREFIX, create_app
from tests.fakes import PASSWORD, FakeAuthenticator

# Signing in is the way to get a session, and signing out with no session is harmless.
PUBLIC_PATHS = {f"{API_PREFIX}/auth/login", f"{API_PREFIX}/auth/logout"}

HTTP_METHODS = {"get", "post", "patch", "put", "delete"}


def protected_operations() -> list[tuple[str, str]]:
    """Every (method, path) under /api that is not public."""
    paths = create_app(FakeAuthenticator()).openapi()["paths"]

    operations: list[tuple[str, str]] = []
    for path, methods in paths.items():
        if not path.startswith(API_PREFIX) or path in PUBLIC_PATHS:
            continue
        for method in methods:
            if method in HTTP_METHODS:
                operations.append((method.upper(), path))
    return operations


def test_the_application_has_protected_routes() -> None:
    assert protected_operations(), "if this fails, the auth tests are checking nothing"


def test_health_and_the_host_routes_are_protected() -> None:
    paths = {path for _method, path in protected_operations()}

    assert f"{API_PREFIX}/health" in paths
    assert f"{API_PREFIX}/hosts" in paths
    assert f"{API_PREFIX}/auth/session" in paths


def test_every_protected_operation_refuses_a_visitor_without_a_session() -> None:
    client = TestClient(create_app(FakeAuthenticator()))

    for method, path in protected_operations():
        response = client.request(method, path)
        assert response.status_code == 401, f"{method} {path} answered {response.status_code}"


def test_a_refusal_does_not_say_what_the_route_does() -> None:
    client = TestClient(create_app(FakeAuthenticator()))

    response = client.get(f"{API_PREFIX}/health")

    assert response.json() == {"detail": "sign in first"}


def test_every_protected_operation_gets_past_the_session_check_once_signed_in() -> None:
    # A wrong request body or a missing one is a 422, not a 401: what matters here is that the
    # session check let the request through to the route itself.
    client = TestClient(create_app(FakeAuthenticator()))
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})

    for method, path in protected_operations():
        response = client.request(method, path)
        assert response.status_code != 401, f"{method} {path} still refused the session"


def test_a_session_that_was_signed_out_no_longer_works() -> None:
    client = TestClient(create_app(FakeAuthenticator()))
    client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})
    client.post(f"{API_PREFIX}/auth/logout")

    for method, path in protected_operations():
        assert client.request(method, path).status_code == 401, f"{method} {path}"


def test_signing_in_is_the_only_route_that_needs_no_session() -> None:
    client = TestClient(create_app(FakeAuthenticator()))

    response = client.post(f"{API_PREFIX}/auth/login", json={"password": PASSWORD})

    assert response.status_code == 200
    assert f"{API_PREFIX}/auth/login" not in {path for _m, path in protected_operations()}
