from fastapi.testclient import TestClient

from app.main import app
from app.core.config import get_settings


def test_auth_full_flow() -> None:
    """Register the first admin → login → call /me → confirm second registration
    creates a non-admin user (since ALLOW_REGISTRATION defaults to true)."""
    with TestClient(app) as client:
        # Register first user → becomes admin.
        resp = client.post(
            "/api/v1/auth/register",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["email"] == "owner@example.com"
        assert body["is_admin"] is True

        # Login
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        assert resp.status_code == 200
        token = resp.json()["access_token"]
        assert token

        # /me
        resp = client.get(
            "/api/v1/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        assert resp.json()["email"] == "owner@example.com"

        # Second registration succeeds but is NOT admin.
        resp = client.post(
            "/api/v1/auth/register",
            json={"email": "second@example.com", "password": "supersecret123"},
        )
        assert resp.status_code == 201, resp.text
        assert resp.json()["is_admin"] is False


def test_registration_blocked_when_disabled(monkeypatch) -> None:
    """When ALLOW_REGISTRATION=false the first user still bootstraps, but a
    second registration is rejected with 403."""
    settings = get_settings()
    monkeypatch.setattr(settings, "allow_registration", False)

    with TestClient(app) as client:
        # First registration always allowed (bootstrap).
        r = client.post(
            "/api/v1/auth/register",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        assert r.status_code == 201
        assert r.json()["is_admin"] is True

        # Subsequent registration blocked.
        r = client.post(
            "/api/v1/auth/register",
            json={"email": "intruder@example.com", "password": "supersecret123"},
        )
        assert r.status_code == 403


def test_login_with_wrong_password() -> None:
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "wrongpassword"},
        )
        assert resp.status_code == 401


def test_me_requires_token() -> None:
    with TestClient(app) as client:
        resp = client.get("/api/v1/auth/me")
        assert resp.status_code == 401
