"""Tests for the HTTP guard: Host, Origin, security headers and the operational probe."""

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.http_guard import (
    host_is_allowed,
    origin_is_same_site,
    split_host_header,
)
from app.main import create_app
from tests.fakes import PASSWORD, FakeAuthenticator


def make_app() -> FastAPI:
    return create_app(FakeAuthenticator())


def test_the_default_host_header_is_accepted() -> None:
    client = TestClient(make_app())

    response = client.get("/api/auth/session")

    # 401 is the session check; anything else would be the guard refusing the test client itself.
    assert response.status_code == 401


def test_a_foreign_host_header_is_refused() -> None:
    client = TestClient(make_app())

    response = client.get("/api/auth/session", headers={"host": "evil.example"})

    assert response.status_code == 400
    assert "Host" in response.json()["detail"]


def test_a_loopback_alias_is_accepted() -> None:
    client = TestClient(make_app())

    assert client.get("/api/auth/session", headers={"host": "localhost"}).status_code == 401


def test_a_preserved_origin_header_matching_the_host_is_allowed() -> None:
    client = TestClient(make_app())

    response = client.post(
        "/api/auth/login",
        json={"password": PASSWORD},
        headers={"origin": "http://testserver"},
    )

    assert response.status_code == 200


def test_a_cross_origin_state_change_is_refused() -> None:
    client = TestClient(make_app())

    response = client.post(
        "/api/auth/login",
        json={"password": PASSWORD},
        headers={"origin": "http://evil.example"},
    )

    assert response.status_code == 403


def test_a_cross_origin_read_is_allowed() -> None:
    # Reads are not state-changing, and the cookie is SameSite=Strict, so a browser will not
    # attach it.
    client = TestClient(make_app())

    response = client.get("/api/auth/session", headers={"origin": "http://evil.example"})

    assert response.status_code == 401


def test_every_response_carries_the_security_headers() -> None:
    client = TestClient(make_app())

    response = client.get("/api/auth/session")

    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
    assert response.headers["referrer-policy"] == "no-referrer"


def test_the_api_documentation_is_off_by_default() -> None:
    client = TestClient(make_app())

    assert client.get("/api/openapi.json").status_code in (401, 404)


def test_host_header_parsing_handles_ports_and_ipv6() -> None:
    assert split_host_header("example.lan:59698") == ("example.lan", 59698)
    assert split_host_header("[::1]:59698") == ("::1", 59698)
    assert split_host_header(None) == ("", None)


def test_only_this_machines_names_and_addresses_are_allowed() -> None:
    assert host_is_allowed("127.0.0.1:59698", port=59698)
    assert host_is_allowed("192.168.1.20:59698", port=59698)
    assert host_is_allowed("localhost", port=59698)
    assert not host_is_allowed("evil.example", port=59698)
    assert not host_is_allowed("127.0.0.1:9999", port=59698)
    assert not host_is_allowed(None, port=59698)


def test_origin_matching_accepts_loopback_aliases() -> None:
    assert origin_is_same_site("http://localhost:59698", "127.0.0.1:59698")
    assert origin_is_same_site("https://localhost:59698", "127.0.0.1:59698")
    assert origin_is_same_site(None, "127.0.0.1:59698")
    assert not origin_is_same_site("http://evil.example", "127.0.0.1:59698")


def test_the_probe_is_available_to_this_machine() -> None:
    with TestClient(make_app()) as client:
        response = client.get("/healthz")

    assert response.status_code in (200, 503)
    body = response.json()
    assert set(body) == {"status", "database", "engine"}


def test_the_probe_is_hidden_from_another_machine() -> None:
    with TestClient(make_app(), client=("10.20.30.40", 5555)) as client:
        response = client.get("/healthz")

    assert response.status_code == 404


def test_an_unknown_api_path_answers_json_not_the_ui() -> None:
    client = TestClient(make_app())

    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].startswith("application/json")
