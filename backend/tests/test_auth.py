from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app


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


COOKIE = get_settings().auth_cookie_name


def test_login_sets_refresh_cookie_and_refresh_rotates() -> None:
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        resp = client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        assert resp.status_code == 200
        first_cookie = client.cookies.get(COOKIE)
        assert first_cookie

        # Refresh rotates the token (new value) and returns a new access token.
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 200
        assert resp.json()["access_token"]
        second_cookie = client.cookies.get(COOKIE)
        assert second_cookie and second_cookie != first_cookie

        # Reusing the old (now revoked) refresh token is rejected.
        client.cookies.clear()
        client.cookies.set(COOKIE, first_cookie, path="/api/v1/auth")
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 401


def test_logout_revokes_refresh_token() -> None:
    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        active_cookie = client.cookies.get(COOKIE)
        resp = client.post("/api/v1/auth/logout")
        assert resp.status_code == 204

        # The refresh token is dead after logout.
        client.cookies.clear()
        client.cookies.set(COOKIE, active_cookie, path="/api/v1/auth")
        resp = client.post("/api/v1/auth/refresh")
        assert resp.status_code == 401


def test_login_lockout_after_repeated_failures(monkeypatch) -> None:
    settings = get_settings()
    monkeypatch.setattr(settings, "login_max_failed_attempts", 3)

    with TestClient(app) as client:
        client.post(
            "/api/v1/auth/register",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        for _ in range(3):
            r = client.post(
                "/api/v1/auth/login",
                json={"email": "owner@example.com", "password": "wrongpassword"},
            )
            assert r.status_code == 401

        # Even the correct password is now rejected while locked.
        r = client.post(
            "/api/v1/auth/login",
            json={"email": "owner@example.com", "password": "supersecret123"},
        )
        assert r.status_code == 429


def test_google_login_creates_and_links_user(monkeypatch) -> None:
    from app.api.v1 import auth as auth_module

    def fake_verify(_id_token: str) -> dict:
        return {
            "sub": "google-sub-123",
            "email": "guser@example.com",
            "email_verified": True,
            "iss": "https://accounts.google.com",
        }

    monkeypatch.setattr(auth_module, "verify_google_id_token", fake_verify)

    with TestClient(app) as client:
        # First Google sign-in creates the user (and becomes admin as first user).
        resp = client.post("/api/v1/auth/google", json={"id_token": "dummy"})
        assert resp.status_code == 200, resp.text
        token = resp.json()["access_token"]
        assert token

        me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert me.status_code == 200
        assert me.json()["email"] == "guser@example.com"
        assert me.json()["is_admin"] is True

        # Second sign-in with the same sub logs in the same user (no duplicate).
        resp = client.post("/api/v1/auth/google", json={"id_token": "dummy"})
        assert resp.status_code == 200


def test_google_login_invalid_token(monkeypatch) -> None:
    from app.api.v1 import auth as auth_module
    from app.services.google_oauth import GoogleAuthError

    def fake_verify(_id_token: str) -> dict:
        raise GoogleAuthError("Invalid Google credential.")

    monkeypatch.setattr(auth_module, "verify_google_id_token", fake_verify)

    with TestClient(app) as client:
        resp = client.post("/api/v1/auth/google", json={"id_token": "bad"})
        assert resp.status_code == 401
