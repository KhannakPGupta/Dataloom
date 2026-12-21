"""Automated tests for JWT auth, Supabase verification, dev bypass safety, and user isolation."""

from datetime import datetime, timedelta, timezone

import httpx
import jwt
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app

TEST_JWT_SECRET = "dataloom-unit-test-secret-key-at-least-32-bytes"


def _make_jwt(
    user_id: str,
    email: str,
    *,
    secret: str = TEST_JWT_SECRET,
    expired: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    exp = now - timedelta(minutes=5) if expired else now + timedelta(hours=1)
    return jwt.encode(
        {
            "sub": user_id,
            "email": email,
            "role": "authenticated",
            "aud": "authenticated",
            "exp": exp,
        },
        secret,
        algorithm="HS256",
    )


def test_unauthenticated_request_is_rejected_with_401() -> None:
    settings = Settings(_env_file=None, supabase_jwt_secret=TEST_JWT_SECRET)
    client = TestClient(create_app(settings))

    resp = client.get("/api/v1/me")
    assert resp.status_code == 401


def test_expired_and_tampered_tokens_are_rejected() -> None:
    settings = Settings(_env_file=None, supabase_jwt_secret=TEST_JWT_SECRET)
    client = TestClient(create_app(settings))

    expired_token = _make_jwt("user-a", "a@example.com", expired=True)
    resp_expired = client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {expired_token}"}
    )
    assert resp_expired.status_code == 401

    wrong_secret_token = _make_jwt(
        "user-a", "a@example.com", secret="completely-wrong-secret-key-32-bytes"
    )
    resp_wrong = client.get(
        "/api/v1/me", headers={"Authorization": f"Bearer {wrong_secret_token}"}
    )
    assert resp_wrong.status_code == 401


def test_valid_jwt_authenticates_and_persists_profile_updates() -> None:
    settings = Settings(_env_file=None, supabase_jwt_secret=TEST_JWT_SECRET)
    client = TestClient(create_app(settings))

    token = _make_jwt("user-a", "alice@example.com")
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/v1/me", headers=headers)
    assert me_resp.status_code == 200
    body = me_resp.json()
    assert body["user_id"] == "user-a"
    assert body["email"] == "alice@example.com"
    assert body["is_dev_user"] is False
    assert body["profile"]["retention_days"] == 90

    patch_resp = client.patch(
        "/api/v1/me",
        headers=headers,
        json={"display_name": "Alice Researcher", "retention_days": 30},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["display_name"] == "Alice Researcher"
    assert patch_resp.json()["retention_days"] == 30


def test_dev_auth_bypass_works_only_in_development() -> None:
    dev_settings = Settings(_env_file=None, app_env="development", dev_auth_bypass=True)
    dev_client = TestClient(create_app(dev_settings))

    resp_dev = dev_client.get("/api/v1/me")
    assert resp_dev.status_code == 200
    assert resp_dev.json()["is_dev_user"] is True

    prod_settings = Settings(_env_file=None, app_env="production", dev_auth_bypass=True)
    prod_client = TestClient(create_app(prod_settings))

    resp_prod = prod_client.get("/api/v1/me")
    assert resp_prod.status_code == 401


def test_supabase_auth_api_verification_path() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/v1/user":
            if request.headers.get("authorization") == "Bearer valid-supabase-token":
                return httpx.Response(
                    200,
                    json={
                        "id": "sb-user-123",
                        "email": "sb@example.com",
                        "role": "authenticated",
                    },
                )
            return httpx.Response(401, json={"message": "Invalid JWT"})
        if request.url.path == "/rest/v1/profiles":
            return httpx.Response(
                200,
                json=[
                    {
                        "id": "sb-user-123",
                        "email": "sb@example.com",
                        "display_name": "SB User",
                        "retention_days": 90,
                        "created_at": "2026-01-01T00:00:00Z",
                        "updated_at": "2026-01-01T00:00:00Z",
                    }
                ],
            )
        return httpx.Response(404)

    settings = Settings(
        _env_file=None,
        supabase_url="https://demo.supabase.co",
        supabase_anon_key="demo-anon-key",
    )
    transport = httpx.MockTransport(handler)
    client = TestClient(
        create_app(settings, http_client_factory=lambda: httpx.Client(transport=transport))
    )

    ok_resp = client.get(
        "/api/v1/me", headers={"Authorization": "Bearer valid-supabase-token"}
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["user_id"] == "sb-user-123"
    assert ok_resp.json()["profile"]["display_name"] == "SB User"

    bad_resp = client.get(
        "/api/v1/me", headers={"Authorization": "Bearer bad-token"}
    )
    assert bad_resp.status_code == 401


def test_user_ownership_isolation_and_data_deletion() -> None:
    settings = Settings(_env_file=None, supabase_jwt_secret=TEST_JWT_SECRET)
    client = TestClient(create_app(settings))

    alice_headers = {"Authorization": f"Bearer {_make_jwt('user-alice', 'alice@example.com')}"}
    bob_headers = {"Authorization": f"Bearer {_make_jwt('user-bob', 'bob@example.com')}"}

    # Alice creates a template
    create_resp = client.post(
        "/api/v1/templates",
        headers=alice_headers,
        json={
            "name": "Product Specs",
            "objective_template": "Find all products and collect names and prices.",
            "schema_def": {"columns": ["Name", "Price", "URL"]},
        },
    )
    assert create_resp.status_code == 201
    template_id = create_resp.json()["id"]

    # Bob creates his own template
    bob_create = client.post(
        "/api/v1/templates",
        headers=bob_headers,
        json={
            "name": "Recipe Hunt",
            "objective_template": "Find all vegetarian recipes on this site.",
        },
    )
    assert bob_create.status_code == 201

    # Bob cannot list, read, edit, or delete Alice's template
    bob_list = client.get("/api/v1/templates", headers=bob_headers)
    assert bob_list.status_code == 200
    assert [item["name"] for item in bob_list.json()] == ["Recipe Hunt"]

    assert client.get(f"/api/v1/templates/{template_id}", headers=bob_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/templates/{template_id}",
            headers=bob_headers,
            json={"name": "Hacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/templates/{template_id}", headers=bob_headers).status_code == 404

    # Alice deletes all her own data; Bob's data remains untouched
    del_resp = client.delete("/api/v1/me/data", headers=alice_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["summary"]["templates_deleted"] == 1

    assert client.get("/api/v1/templates", headers=alice_headers).json() == []
    assert len(client.get("/api/v1/templates", headers=bob_headers).json()) == 1
