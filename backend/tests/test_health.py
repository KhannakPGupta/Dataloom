"""Tests for the stateless backend root, health check, CORS, rate limit, and optional BYOK."""

from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


def _test_settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


def test_root_endpoint_returns_service_info() -> None:
    client = TestClient(create_app(_test_settings()))

    response = client.get("/")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "Dataloom Backend"
    assert body["health"] == "/health"
    assert body["docs"] == "/docs"


def test_health_endpoint_reports_zero_storage_and_mock_mode() -> None:
    client = TestClient(create_app(_test_settings()))

    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "dataloom-backend"
    assert body["ai_provider"] == "mock"
    assert body["mock_mode"] is True
    assert body["auth_mode"] == "none"
    assert body["storage_mode"] == "ephemeral_memory"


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


def test_cors_allows_chrome_extension_and_custom_key_header() -> None:
    client = TestClient(create_app(_test_settings()))

    ext_origin = "chrome-extension://abcdefghijklmnopabcdefghijklmnop"
    ext_resp = client.options(
        "/api/v1/research/plan",
        headers={
            "Origin": ext_origin,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, X-User-Gemini-Key",
        },
    )
    assert ext_resp.status_code == 200
    assert ext_resp.headers["access-control-allow-origin"] == ext_origin


def test_per_ip_rate_limit_enforced_for_shared_key() -> None:
    client = TestClient(create_app(_test_settings(rate_limit_plans_per_hour=2)))
    payload = {
        "objective": "Find all agricultural hoses on this site",
        "initial_page": {
            "url": "https://example.com/",
            "domain": "example.com",
            "title": "Example",
        },
    }

    assert client.post("/api/v1/research/plan", json=payload).status_code == 201
    assert client.post("/api/v1/research/plan", json=payload).status_code == 201

    blocked = client.post("/api/v1/research/plan", json=payload)
    assert blocked.status_code == 429
    assert "Gemini API key" in blocked.json()["detail"]
    assert "retry-after" in blocked.headers
