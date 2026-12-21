"""Tests for the backend root, health check, and configuration fallback behavior."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _test_settings(**overrides) -> Settings:
    return Settings(_env_file=None, database_url="sqlite:///:memory:", **overrides)


def test_root_endpoint_returns_service_info() -> None:
    client = TestClient(create_app(_test_settings()))

    response = client.get("/")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Dataloom Backend"
    assert body["health"] == "/health"
    assert body["docs"] == "/docs"


def test_health_endpoint_defaults_to_mock_mode_and_sqlite() -> None:
    client = TestClient(create_app(_test_settings()))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "dataloom-backend"
    assert body["ai_provider"] == "mock"
    assert body["mock_mode"] is True
    assert body["storage_mode"] == "sqlite"


def test_gemini_without_api_key_falls_back_to_mock_mode() -> None:
    settings = _test_settings(llm_provider="gemini", gemini_api_key="")
    client = TestClient(create_app(settings))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["ai_provider"] == "mock"
    assert body["mock_mode"] is True


def test_gemini_with_api_key_reports_live_mode_without_leaking_key() -> None:
    secret_key = "test-secret-gemini-key-do-not-leak"
    settings = _test_settings(
        llm_provider="gemini",
        gemini_api_key=secret_key,
    )
    client = TestClient(create_app(settings))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["ai_provider"] == "gemini"
    assert body["mock_mode"] is False
    assert secret_key not in response.text


def test_cors_allows_dashboard_and_chrome_extension() -> None:
    client = TestClient(create_app(_test_settings()))

    dashboard_resp = client.options(
        "/health",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert dashboard_resp.status_code == 200
    assert (
        dashboard_resp.headers["access-control-allow-origin"]
        == "http://localhost:5173"
    )

    ext_origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
    ext_resp = client.options(
        "/health",
        headers={
            "Origin": ext_origin,
            "Access-Control-Request-Method": "GET",
        },
    )
    assert ext_resp.status_code == 200
    assert ext_resp.headers["access-control-allow-origin"] == ext_origin
