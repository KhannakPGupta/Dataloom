"""Tests for built-in signup/login, bcrypt hashing, JWT expiry, dev bypass, and user isolation."""

from datetime import timedelta

from fastapi.testclient import TestClient

from app.auth import create_access_token
from app.config import Settings
from app.main import create_app


def _make_client(**overrides) -> tuple[TestClient, Settings]:
    settings = Settings(
        _env_file=None,
        database_url="sqlite:///:memory:",
        jwt_secret_key="unit-test-jwt-secret-key-with-at-least-32-bytes",
        **overrides,
    )
    return TestClient(create_app(settings)), settings


def _signup(client: TestClient, email: str, password: str = "StrongPass123!", name: str | None = None) -> dict:
    payload = {"email": email, "password": password}
    if name:
        payload["display_name"] = name
    resp = client.post("/api/v1/auth/signup", json=payload)
    assert resp.status_code == 201
    return resp.json()


def test_signup_login_and_profile_flow() -> None:
    client, _ = _make_client()

    # Sign up Alice
    signup_data = _signup(client, "alice@example.com", "MySecretPass1!", "Alice")
    assert signup_data["token_type"] == "bearer"
    assert signup_data["user"]["email"] == "alice@example.com"
    assert "password_hash" not in signup_data["user"]

    # Duplicate email returns 409
    dup = client.post(
        "/api/v1/auth/signup",
        json={"email": "ALICE@example.com", "password": "AnotherPassword1!"},
    )
    assert dup.status_code == 409

    # Wrong password rejected with 401
    bad_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "WrongPassword!"},
    )
    assert bad_login.status_code == 401

    # Valid login returns JWT that accesses /api/v1/me
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@example.com", "password": "MySecretPass1!"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me_resp = client.get("/api/v1/me", headers=headers)
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "alice@example.com"
    assert me_resp.json()["profile"]["retention_days"] == 90

    # Update profile
    patch_resp = client.patch(
        "/api/v1/me",
        headers=headers,
        json={"display_name": "Alice Researcher", "retention_days": 30},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["display_name"] == "Alice Researcher"
    assert patch_resp.json()["retention_days"] == 30


def test_unauthenticated_and_expired_tokens_are_rejected() -> None:
    client, settings = _make_client()
    signup_data = _signup(client, "bob@example.com")

    assert client.get("/api/v1/me").status_code == 401

    expired = create_access_token(
        user_id=signup_data["user"]["id"],
        email="bob@example.com",
        display_name="bob",
        settings=settings,
        expires_delta=timedelta(minutes=-5),
    )
    resp = client.get("/api/v1/me", headers={"Authorization": f"Bearer {expired}"})
    assert resp.status_code == 401


def test_dev_auth_bypass_works_only_in_development() -> None:
    dev_client, _ = _make_client(app_env="development", dev_auth_bypass=True)
    resp_dev = dev_client.get("/api/v1/me")
    assert resp_dev.status_code == 200
    assert resp_dev.json()["is_dev_user"] is True

    prod_client, _ = _make_client(app_env="production", dev_auth_bypass=True)
    resp_prod = prod_client.get("/api/v1/me")
    assert resp_prod.status_code == 401


def test_user_ownership_isolation_and_account_deletion() -> None:
    client, _ = _make_client()

    alice = _signup(client, "alice@example.com", name="Alice")
    bob = _signup(client, "bob@example.com", name="Bob")
    alice_headers = {"Authorization": f"Bearer {alice['access_token']}"}
    bob_headers = {"Authorization": f"Bearer {bob['access_token']}"}

    # Alice saves a template
    created = client.post(
        "/api/v1/templates",
        headers=alice_headers,
        json={
            "name": "Product Specs",
            "objective_template": "Find all products and collect names and prices.",
            "schema_def": {"columns": ["Name", "Price", "URL"]},
        },
    )
    assert created.status_code == 201
    template_id = created.json()["id"]

    # Bob saves his own template
    assert (
        client.post(
            "/api/v1/templates",
            headers=bob_headers,
            json={
                "name": "Recipe Hunt",
                "objective_template": "Find all vegetarian recipes on this site.",
            },
        ).status_code
        == 201
    )

    # Bob cannot read, edit, or delete Alice's template
    bob_list = client.get("/api/v1/templates", headers=bob_headers)
    assert [item["name"] for item in bob_list.json()] == ["Recipe Hunt"]
    assert client.get(f"/api/v1/templates/{template_id}", headers=bob_headers).status_code == 404
    assert (
        client.patch(
            f"/api/v1/templates/{template_id}",
            headers=bob_headers,
            json={"name": "Hijacked"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/templates/{template_id}", headers=bob_headers).status_code == 404

    # Alice deletes her account -> her token immediately becomes invalid, Bob stays untouched
    del_resp = client.delete("/api/v1/me", headers=alice_headers)
    assert del_resp.status_code == 200
    assert del_resp.json()["summary"]["users_deleted"] == 1
    assert del_resp.json()["summary"]["templates_deleted"] == 1

    assert client.get("/api/v1/me", headers=alice_headers).status_code == 401
    assert len(client.get("/api/v1/templates", headers=bob_headers).json()) == 1
