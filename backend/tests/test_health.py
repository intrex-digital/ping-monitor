"""Tests for the health check route."""

from fastapi.testclient import TestClient

from app.main import create_app


def test_health_reports_ok() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_health_is_served_under_the_api_prefix() -> None:
    with TestClient(create_app()) as client:
        response = client.get("/health")

    assert response.status_code == 404
