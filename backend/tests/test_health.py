"""Tests for the health check route."""

from fastapi.testclient import TestClient

from app.main import create_app
from tests.fakes import PASSWORD, FakeAuthenticator


def make_client() -> TestClient:
    return TestClient(create_app(FakeAuthenticator()))


def test_health_requires_a_session() -> None:
    client = make_client()

    assert client.get("/api/health").status_code == 401


def test_health_reports_ok_when_signed_in() -> None:
    client = make_client()
    client.post("/api/auth/login", json={"password": PASSWORD})

    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_served_under_the_api_prefix() -> None:
    client = make_client()
    client.post("/api/auth/login", json={"password": PASSWORD})

    # Every path outside /api belongs to the web UI, so /health is either a 404 (no built UI)
    # or the dashboard itself, never the API answer.
    response = client.get("/health")
    assert response.status_code == 404 or response.headers["content-type"].startswith("text/html")
