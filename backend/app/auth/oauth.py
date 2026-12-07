from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
from urllib.parse import urlencode

from app.core.config import get_settings

DEFAULT_REDIRECT_URI = "http://localhost:5173/oauth/callback"
ALLOWED_REDIRECT_URIS = frozenset(
    {
        DEFAULT_REDIRECT_URI,
        "http://127.0.0.1:5173/oauth/callback",
    }
)
STATE_TTL_SECONDS = 600
PROVIDERS = ("github", "google")
BACKEND_BASE_URL = "http://localhost:8000"


def allowed_redirect_uris() -> frozenset[str]:
    return ALLOWED_REDIRECT_URIS | {get_settings().frontend_oauth_callback_url}


def resolve_redirect_uri(candidate: str | None) -> str:
    """Return a validated frontend callback URL."""
    redirect_uri = candidate or get_settings().frontend_oauth_callback_url
    if redirect_uri not in allowed_redirect_uris():
        raise ValueError("Invalid redirect_uri")
    return redirect_uri


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


def _signature(body: str) -> str:
    return hmac.new(
        get_settings().secret_key.encode("utf-8"),
        body.encode("ascii"),
        hashlib.sha256,
    ).hexdigest()


def create_state(provider: str, redirect_uri: str) -> str:
    """Create a short-lived HMAC-signed state carrying the validated redirect URI."""
    payload = {"p": provider, "r": redirect_uri, "t": int(time.time())}
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    return f"{body}.{_signature(body)}"


def verify_state(state: str | None, provider: str) -> str | None:
    """Return the redirect URI from a valid state, or None."""
    if not state or "." not in state:
        return None
    body, supplied = state.split(".", 1)
    if not hmac.compare_digest(supplied, _signature(body)):
        return None
    try:
        payload = json.loads(_b64decode(body).decode("utf-8"))
        if payload.get("p") != provider:
            return None
        if abs(time.time() - int(payload["t"])) > STATE_TTL_SECONDS:
            return None
        return resolve_redirect_uri(str(payload["r"]))
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def provider_credentials(provider: str) -> tuple[str, str]:
    settings = get_settings()
    if provider == "github":
        return settings.github_client_id, settings.github_client_secret
    if provider == "google":
        return settings.google_client_id, settings.google_client_secret
    raise ValueError("Unsupported OAuth provider")


def callback_url(provider: str) -> str:
    return f"{BACKEND_BASE_URL}/api/auth/oauth/{provider}/callback"


def authorization_url(provider: str, client_id: str, state: str) -> str:
    params: dict[str, str] = {
        "client_id": client_id,
        "redirect_uri": callback_url(provider),
        "state": state,
    }
    if provider == "github":
        params["scope"] = "read:user user:email"
        return f"https://github.com/login/oauth/authorize?{urlencode(params)}"
    params.update(
        {
            "response_type": "code",
            "scope": "openid email profile",
        }
    )
    return f"https://accounts.google.com/o/oauth2/v2/auth?{urlencode(params)}"
