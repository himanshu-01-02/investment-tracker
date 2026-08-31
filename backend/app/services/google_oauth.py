"""Google Sign-In ID token verification.

Isolated here so the auth endpoint stays thin and tests can monkeypatch
``verify_google_id_token`` without hitting Google's network endpoints.
"""

from __future__ import annotations

from typing import Any

from app.core.config import get_settings


class GoogleAuthError(Exception):
    """Raised when a Google ID token is missing, invalid, or untrusted."""


def verify_google_id_token(id_token: str) -> dict[str, Any]:
    """Verify a Google ID token and return its claims.

    Validates the signature, expiry, and that the audience matches our
    configured ``GOOGLE_CLIENT_ID``. Raises ``GoogleAuthError`` on any failure.
    """
    settings = get_settings()
    if not settings.google_client_id:
        raise GoogleAuthError("Google sign-in is not configured on this server.")

    # Imported lazily so the dependency is only required when the feature is on.
    from google.auth.transport import requests as google_requests
    from google.oauth2 import id_token as google_id_token

    try:
        claims: dict[str, Any] = google_id_token.verify_oauth2_token(
            id_token,
            google_requests.Request(),
            settings.google_client_id,
        )
    except ValueError as exc:
        raise GoogleAuthError("Invalid Google credential.") from exc

    issuer = claims.get("iss")
    if issuer not in ("accounts.google.com", "https://accounts.google.com"):
        raise GoogleAuthError("Untrusted token issuer.")
    if not claims.get("email"):
        raise GoogleAuthError("Google account has no email.")
    return claims
